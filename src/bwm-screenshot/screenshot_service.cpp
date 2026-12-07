// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#include "screenshot_service.h"
#include "interactive_picker.h"

#include <QDBusConnection>
#include <QDBusConnectionInterface>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QRunnable>
#include <QStandardPaths>
#include <QThreadPool>
#include <QTimer>

#include <cerrno>
#include <cstring>
#include <fcntl.h>
#include <memory>
#include <poll.h>
#include <sys/stat.h>
#include <unistd.h>

namespace BwmScreenshot {

namespace {

constexpr const char *kServiceName = "org.kde.KWin.ScreenShot2";
constexpr const char *kObjectPath = "/org/kde/KWin/ScreenShot2";
constexpr const char *kErrNotAuthorized = "org.kde.KWin.ScreenShot2.Error.NoAuthorized";
constexpr const char *kErrCancelled = "org.kde.KWin.ScreenShot2.Error.Cancelled";
constexpr const char *kErrInvalidWindow = "org.kde.KWin.ScreenShot2.Error.InvalidWindow";
constexpr const char *kErrNoActiveWindow = "org.kde.KWin.ScreenShot2.Error.NoActiveWindow";
constexpr const char *kErrInvalidArea = "org.kde.KWin.ScreenShot2.Error.InvalidArea";
constexpr const char *kErrInvalidScreen = "org.kde.KWin.ScreenShot2.Error.InvalidScreen";
constexpr const char *kErrFileDescriptor = "org.kde.KWin.ScreenShot2.Error.FileDescriptor";
constexpr const char *kErrFailed = "org.kde.KWin.ScreenShot2.Error.Failed";

// Non-blocking pipe writer running in QThreadPool, matching KWin's ScreenShotWriter2.
class PipeWriter : public QRunnable {
public:
    PipeWriter(int fd, QImage image)
        : m_fd(fd)
        , m_image(std::move(image))
    {
        setAutoDelete(true);
    }

    ~PipeWriter() override
    {
        if (m_fd >= 0)
            ::close(m_fd);
    }

    void run() override
    {
        if (m_fd < 0 || m_image.isNull())
            return;
        const int flags = fcntl(m_fd, F_GETFL, 0);
        if (flags != -1 && !(flags & O_NONBLOCK))
            fcntl(m_fd, F_SETFL, flags | O_NONBLOCK);

        const uchar *data = m_image.constBits();
        qint64 remaining = m_image.sizeInBytes();
        qint64 offset = 0;

        pollfd pfd{};
        pfd.fd = m_fd;
        pfd.events = POLLOUT;

        while (remaining > 0) {
            const int ready = poll(&pfd, 1, 60000);
            if (ready < 0) {
                if (errno == EINTR)
                    continue;
                return;
            }
            if (ready == 0 || !(pfd.revents & POLLOUT))
                return;
            const ssize_t n = ::write(m_fd, data + offset, size_t(remaining));
            if (n < 0) {
                if (errno == EINTR || errno == EAGAIN || errno == EWOULDBLOCK)
                    continue;
                return;
            }
            if (n == 0)
                return;
            offset += n;
            remaining -= n;
        }
    }

private:
    int m_fd = -1;
    QImage m_image;
};

bool desktopAuthorizesScreenShot2(const QString &execBaseName)
{
    static const QStringList knownBinaries = {
        QStringLiteral("spectacle"),
        QStringLiteral("xdg-desktop-portal-kde"),
    };
    if (knownBinaries.contains(execBaseName))
        return true;

    const QStringList appDirs = QStandardPaths::standardLocations(QStandardPaths::ApplicationsLocation);
    for (const QString &dirPath : appDirs) {
        QDir dir(dirPath);
        const QStringList files = dir.entryList({QStringLiteral("*.desktop")}, QDir::Files);
        for (const QString &fileName : files) {
            QFile f(dir.filePath(fileName));
            if (!f.open(QIODevice::ReadOnly | QIODevice::Text))
                continue;
            const QByteArray raw = f.readAll();
            if (!raw.contains("org.kde.KWin.ScreenShot2"))
                continue;
            const QByteArray needle = execBaseName.toUtf8();
            if (raw.contains(needle))
                return true;
        }
    }
    return false;
}

} // namespace

ScreenShotService::ScreenShotService(WaylandCapture *capture, QObject *parent)
    : QObject(parent)
    , m_capture(capture)
{
}

ScreenShotService::~ScreenShotService()
{
    if (m_registered) {
        auto bus = QDBusConnection::sessionBus();
        bus.unregisterObject(QString::fromLatin1(kObjectPath));
        bus.unregisterService(QString::fromLatin1(kServiceName));
    }
}

bool ScreenShotService::registerOnSessionBus()
{
    auto bus = QDBusConnection::sessionBus();
    if (!bus.isConnected()) {
        m_lastError = QStringLiteral("Session D-Bus is not connected");
        return false;
    }
    if (!bus.registerObject(QString::fromLatin1(kObjectPath), this,
                            QDBusConnection::ExportAllSlots | QDBusConnection::ExportAllProperties)) {
        m_lastError = QStringLiteral("Cannot register /org/kde/KWin/ScreenShot2 on session D-Bus");
        return false;
    }
    if (!bus.registerService(QString::fromLatin1(kServiceName))) {
        bus.unregisterObject(QString::fromLatin1(kObjectPath));
        m_lastError = QStringLiteral("org.kde.KWin.ScreenShot2 already owned on session D-Bus");
        return false;
    }
    m_registered = true;
    return true;
}

ScreenShotService::CaptureOptions ScreenShotService::parseOptions(const QVariantMap &options)
{
    CaptureOptions out;
    out.includeCursor = options.value(QStringLiteral("include-cursor"), false).toBool();
    out.includeDecoration = options.value(QStringLiteral("include-decoration"), false).toBool();
    out.includeShadow = options.value(QStringLiteral("include-shadow"), true).toBool();
    out.nativeResolution = options.value(QStringLiteral("native-resolution"), false).toBool();
    out.hideCallerWindows = options.value(QStringLiteral("hide-caller-windows"), true).toBool();
    return out;
}

std::optional<qint64> ScreenShotService::callerPid() const
{
    if (!calledFromDBus())
        return std::nullopt;
    const QDBusReply<uint> reply = connection().interface()->servicePid(message().service());
    return reply.isValid() ? std::optional<qint64>(reply.value()) : std::nullopt;
}

bool ScreenShotService::authorizeCaller(std::optional<qint64> pid) const
{
    if (qEnvironmentVariableIntValue("BWM_SCREENSHOT_NO_PERMISSION_CHECKS") == 1 ||
        qEnvironmentVariableIntValue("KWIN_SCREENSHOT_NO_PERMISSION_CHECKS") == 1)
        return true;
    if (!pid.has_value() || *pid <= 0)
        return false;

    const QString procDir = QStringLiteral("/proc/%1").arg(*pid);
    struct stat st{};
    if (::stat(procDir.toUtf8().constData(), &st) != 0 || st.st_uid != ::getuid())
        return false;

    const QString exe = QFileInfo(procDir + QStringLiteral("/exe")).symLinkTarget();
    const QString base = QFileInfo(exe).fileName();
    return !base.isEmpty() && desktopAuthorizesScreenShot2(base);
}

int ScreenShotService::duplicatePipe(const QDBusUnixFileDescriptor &pipe) const
{
    if (!pipe.isValid())
        return -1;
    return fcntl(pipe.fileDescriptor(), F_DUPFD_CLOEXEC, 0);
}

void ScreenShotService::sendSuccess(const QDBusMessage &replyMsg,
                                    int fd,
                                    const QImage &image,
                                    const QVariantMap &extraAttrs)
{
    if (image.isNull() || image.width() <= 0 || image.height() <= 0) {
        sendError(replyMsg, fd, QString::fromLatin1(kErrFailed), QStringLiteral("Empty screenshot image"));
        return;
    }
    QImage converted = image.format() == QImage::Format_ARGB32_Premultiplied
        ? image
        : image.convertToFormat(QImage::Format_ARGB32_Premultiplied);
    if (converted.devicePixelRatio() <= 0.0)
        converted.setDevicePixelRatio(1.0);

    QVariantMap results = extraAttrs;
    results.insert(QStringLiteral("type"), QStringLiteral("raw"));
    results.insert(QStringLiteral("format"), quint32(converted.format()));
    results.insert(QStringLiteral("width"), quint32(converted.width()));
    results.insert(QStringLiteral("height"), quint32(converted.height()));
    results.insert(QStringLiteral("stride"), quint32(converted.bytesPerLine()));
    results.insert(QStringLiteral("scale"), double(converted.devicePixelRatio()));

    ++m_completed;
    QDBusConnection::sessionBus().send(replyMsg.createReply(results));
    QThreadPool::globalInstance()->start(new PipeWriter(fd, std::move(converted)));
}

void ScreenShotService::sendError(const QDBusMessage &replyMsg, int fd, const QString &name, const QString &text)
{
    if (fd >= 0)
        ::close(fd);
    m_lastError = text;
    QDBusConnection::sessionBus().send(replyMsg.createErrorReply(name, text));
}

void ScreenShotService::runOutputCapture(const MonitorInfo &monitor,
                                         const CaptureOptions &opts,
                                         std::optional<qint64> hidePid,
                                         const QDBusMessage &replyMsg,
                                         int fd)
{
    const QStringList hidden = hidePid ? m_hypr.hideCallerWindows(*hidePid) : QStringList{};
    auto perform = [this, monitor, opts, hidden, replyMsg, fd]() {
        m_capture->captureOutput(monitor.name, opts.includeCursor,
            [this, monitor, opts, hidden, replyMsg, fd](const QImage &raw, const QString &err) {
                if (!hidden.isEmpty())
                    m_hypr.restoreCallerWindows(hidden);
                if (!err.isEmpty() || raw.isNull()) {
                    sendError(replyMsg, fd, QString::fromLatin1(kErrFailed),
                              err.isEmpty() ? QStringLiteral("Output capture failed") : err);
                    return;
                }
                const QImage finalImg = scaleSingleMonitor(monitor, raw, opts.nativeResolution);
                QVariantMap attrs;
                attrs.insert(QStringLiteral("screen"), monitor.name);
                sendSuccess(replyMsg, fd, finalImg, attrs);
            });
    };
    if (hidden.isEmpty())
        perform();
    else
        QTimer::singleShot(45, this, perform);
}

void ScreenShotService::runMultiOutputCapture(const QRect &logicalArea,
                                              const QList<MonitorInfo> &monitors,
                                              const CaptureOptions &opts,
                                              std::optional<qint64> hidePid,
                                              const QDBusMessage &replyMsg,
                                              int fd,
                                              const QVariantMap &extraAttrs)
{
    QList<MonitorInfo> needed;
    for (const auto &m : monitors) {
        if (!m.disabled && m.logicalRect().intersects(logicalArea))
            needed.append(m);
    }
    if (needed.isEmpty()) {
        sendError(replyMsg, fd, QString::fromLatin1(kErrInvalidArea), QStringLiteral("Area intersects no active monitor"));
        return;
    }

    const QStringList hidden = hidePid ? m_hypr.hideCallerWindows(*hidePid) : QStringList{};
    auto perform = [this, logicalArea, monitors, needed, opts, hidden, replyMsg, fd, extraAttrs]() {
        struct Batch {
            int remaining = 0;
            QHash<QString, QImage> images;
            QString firstError;
            bool finished = false;
        };
        auto batch = std::make_shared<Batch>();
        batch->remaining = needed.size();

        for (const auto &mon : needed) {
            m_capture->captureOutput(mon.name, opts.includeCursor,
                [this, batch, mon, logicalArea, monitors, opts, hidden, replyMsg, fd, extraAttrs](const QImage &raw, const QString &err) {
                    if (batch->finished)
                        return;
                    if (!err.isEmpty() || raw.isNull()) {
                        if (batch->firstError.isEmpty())
                            batch->firstError = err.isEmpty() ? QStringLiteral("Output capture failed") : err;
                    } else {
                        batch->images.insert(mon.name, raw);
                    }
                    if (--batch->remaining > 0)
                        return;
                    batch->finished = true;
                    if (!hidden.isEmpty())
                        m_hypr.restoreCallerWindows(hidden);
                    if (batch->images.isEmpty()) {
                        sendError(replyMsg, fd, QString::fromLatin1(kErrFailed), batch->firstError);
                        return;
                    }
                    const QImage composed = composeArea(logicalArea, monitors, batch->images, opts.nativeResolution);
                    sendSuccess(replyMsg, fd, composed, extraAttrs);
                });
        }
    };
    if (hidden.isEmpty())
        perform();
    else
        QTimer::singleShot(45, this, perform);
}

void ScreenShotService::runWindowCapture(const WindowInfo &window,
                                         const CaptureOptions &opts,
                                         const QDBusMessage &replyMsg,
                                         int fd)
{
    QVariantMap attrs;
    const QString winId = !window.stableId.isEmpty() ? window.stableId : window.address;
    attrs.insert(QStringLiteral("windowId"), winId);

    const auto monitors = m_hypr.queryMonitors();
    double winScale = 1.0;
    for (const auto &m : monitors) {
        if (m.id == window.monitorId && m.scale > 0.0) {
            winScale = m.scale;
            break;
        }
    }

    // SSD windows with include-decoration need compositor pixels (breezebars titlebar + optional Breeze shadow).
    const bool needCompositorFrame = opts.includeDecoration && window.hasServerBar;
    if (!needCompositorFrame && window.addressNum != 0 && m_capture->toplevelCaptureReady()) {
        m_capture->captureToplevel(window.addressNum, opts.includeCursor,
            [this, window, opts, winScale, monitors, replyMsg, fd, attrs](const QImage &raw, const QString &err) {
                if (err.isEmpty() && !raw.isNull()) {
                    QImage img = cropClientShadowIfNeeded(window, raw, opts.includeShadow);
                    if (opts.nativeResolution) {
                        img.setDevicePixelRatio(winScale);
                    } else if (winScale > 1.001) {
                        const QSize logicalSz(qMax(1, qRound(img.width() / winScale)),
                                              qMax(1, qRound(img.height() / winScale)));
                        img = img.scaled(logicalSz, Qt::IgnoreAspectRatio, Qt::SmoothTransformation);
                        img.setDevicePixelRatio(1.0);
                    } else {
                        img.setDevicePixelRatio(1.0);
                    }
                    sendSuccess(replyMsg, fd, img, attrs);
                    return;
                }
                // Fallback to compositor area crop if toplevel capture is unavailable (e.g., XWayland edge case).
                const QRect rect = computeWindowCaptureRect(window, opts.includeDecoration, opts.includeShadow);
                runMultiOutputCapture(rect, monitors, opts, std::nullopt, replyMsg, fd, attrs);
            });
        return;
    }

    const QRect rect = computeWindowCaptureRect(window, opts.includeDecoration, opts.includeShadow);
    runMultiOutputCapture(rect, monitors, opts, std::nullopt, replyMsg, fd, attrs);
}

QVariantMap ScreenShotService::CaptureWindow(const QString &handle,
                                             const QVariantMap &options,
                                             const QDBusUnixFileDescriptor &pipe)
{
    const auto pid = callerPid();
    if (!authorizeCaller(pid)) {
        sendErrorReply(QString::fromLatin1(kErrNotAuthorized), QStringLiteral("Not authorized to take screenshots"));
        return {};
    }
    const auto windows = m_hypr.queryWindows();
    std::optional<WindowInfo> target;
    for (const auto &w : windows) {
        if (w.address.compare(handle, Qt::CaseInsensitive) == 0 ||
            (!w.stableId.isEmpty() && w.stableId == handle)) {
            target = w;
            break;
        }
    }
    if (!target) {
        sendErrorReply(QString::fromLatin1(kErrInvalidWindow), QStringLiteral("Invalid window requested"));
        return {};
    }
    const int fd = duplicatePipe(pipe);
    if (fd < 0) {
        sendErrorReply(QString::fromLatin1(kErrFileDescriptor), QStringLiteral("Invalid file descriptor"));
        return {};
    }
    setDelayedReply(true);
    runWindowCapture(*target, parseOptions(options), message(), fd);
    return {};
}

QVariantMap ScreenShotService::CaptureActiveWindow(const QVariantMap &options,
                                                   const QDBusUnixFileDescriptor &pipe)
{
    const auto pid = callerPid();
    if (!authorizeCaller(pid)) {
        sendErrorReply(QString::fromLatin1(kErrNotAuthorized), QStringLiteral("Not authorized to take screenshots"));
        return {};
    }
    const auto active = m_hypr.queryActiveWindow();
    if (!active) {
        sendErrorReply(QString::fromLatin1(kErrNoActiveWindow), QStringLiteral("No active window"));
        return {};
    }
    const int fd = duplicatePipe(pipe);
    if (fd < 0) {
        sendErrorReply(QString::fromLatin1(kErrFileDescriptor), QStringLiteral("Invalid file descriptor"));
        return {};
    }
    setDelayedReply(true);
    runWindowCapture(*active, parseOptions(options), message(), fd);
    return {};
}

QVariantMap ScreenShotService::CaptureArea(int x,
                                           int y,
                                           uint width,
                                           uint height,
                                           const QVariantMap &options,
                                           const QDBusUnixFileDescriptor &pipe)
{
    const auto pid = callerPid();
    if (!authorizeCaller(pid)) {
        sendErrorReply(QString::fromLatin1(kErrNotAuthorized), QStringLiteral("Not authorized to take screenshots"));
        return {};
    }
    if (width == 0 || height == 0 || width > 32768 || height > 32768) {
        sendErrorReply(QString::fromLatin1(kErrInvalidArea), QStringLiteral("Invalid area requested"));
        return {};
    }
    const int fd = duplicatePipe(pipe);
    if (fd < 0) {
        sendErrorReply(QString::fromLatin1(kErrFileDescriptor), QStringLiteral("Invalid file descriptor"));
        return {};
    }
    const auto opts = parseOptions(options);
    const auto monitors = m_hypr.queryMonitors();
    setDelayedReply(true);
    runMultiOutputCapture(QRect(x, y, int(width), int(height)),
                          monitors,
                          opts,
                          opts.hideCallerWindows ? pid : std::nullopt,
                          message(),
                          fd);
    return {};
}

QVariantMap ScreenShotService::CaptureScreen(const QString &name,
                                             const QVariantMap &options,
                                             const QDBusUnixFileDescriptor &pipe)
{
    const auto pid = callerPid();
    if (!authorizeCaller(pid)) {
        sendErrorReply(QString::fromLatin1(kErrNotAuthorized), QStringLiteral("Not authorized to take screenshots"));
        return {};
    }
    const auto monitors = m_hypr.queryMonitors();
    std::optional<MonitorInfo> target;
    for (const auto &m : monitors) {
        if (!m.disabled && m.name == name) {
            target = m;
            break;
        }
    }
    if (!target) {
        sendErrorReply(QString::fromLatin1(kErrInvalidScreen), QStringLiteral("Invalid screen requested"));
        return {};
    }
    const int fd = duplicatePipe(pipe);
    if (fd < 0) {
        sendErrorReply(QString::fromLatin1(kErrFileDescriptor), QStringLiteral("Invalid file descriptor"));
        return {};
    }
    const auto opts = parseOptions(options);
    setDelayedReply(true);
    runOutputCapture(*target, opts, opts.hideCallerWindows ? pid : std::nullopt, message(), fd);
    return {};
}

QVariantMap ScreenShotService::CaptureActiveScreen(const QVariantMap &options,
                                                   const QDBusUnixFileDescriptor &pipe)
{
    const auto pid = callerPid();
    if (!authorizeCaller(pid)) {
        sendErrorReply(QString::fromLatin1(kErrNotAuthorized), QStringLiteral("Not authorized to take screenshots"));
        return {};
    }
    const auto monitors = m_hypr.queryMonitors();
    const auto cursor = m_hypr.queryCursorPos();
    const MonitorInfo *target = cursor ? findMonitorAtPoint(monitors, *cursor) : nullptr;
    if (!target) {
        for (const auto &m : monitors) {
            if (!m.disabled && m.focused) {
                target = &m;
                break;
            }
        }
    }
    if (!target && !monitors.isEmpty())
        target = &monitors.first();
    if (!target) {
        sendErrorReply(QString::fromLatin1(kErrInvalidScreen), QStringLiteral("No active screen"));
        return {};
    }
    const int fd = duplicatePipe(pipe);
    if (fd < 0) {
        sendErrorReply(QString::fromLatin1(kErrFileDescriptor), QStringLiteral("Invalid file descriptor"));
        return {};
    }
    const auto opts = parseOptions(options);
    setDelayedReply(true);
    runOutputCapture(*target, opts, opts.hideCallerWindows ? pid : std::nullopt, message(), fd);
    return {};
}

QVariantMap ScreenShotService::CaptureInteractive(uint kind,
                                                  const QVariantMap &options,
                                                  const QDBusUnixFileDescriptor &pipe)
{
    const auto pid = callerPid();
    const int fd = duplicatePipe(pipe);
    if (fd < 0) {
        sendErrorReply(QString::fromLatin1(kErrFileDescriptor), QStringLiteral("Invalid file descriptor"));
        return {};
    }
    const auto opts = parseOptions(options);
    const QDBusMessage replyMsg = message();
    const auto monitors = m_hypr.queryMonitors();
    const auto windows = m_hypr.queryWindows();
    setDelayedReply(true);

    auto *picker = new InteractivePicker(
        kind == 0 ? InteractivePicker::Kind::Window : InteractivePicker::Kind::Screen,
        monitors,
        windows,
        [this, opts, pid, monitors, replyMsg, fd](const InteractivePicker::Result &res) {
            if (res.cancelled) {
                sendError(replyMsg, fd, QString::fromLatin1(kErrCancelled), QStringLiteral("Screenshot got cancelled"));
                return;
            }
            if (res.window.has_value()) {
                runWindowCapture(*res.window, opts, replyMsg, fd);
                return;
            }
            for (const auto &m : monitors) {
                if (!m.disabled && m.name == res.screenName) {
                    runOutputCapture(m, opts, opts.hideCallerWindows ? pid : std::nullopt, replyMsg, fd);
                    return;
                }
            }
            sendError(replyMsg, fd, QString::fromLatin1(kErrInvalidScreen), QStringLiteral("Invalid screen selected"));
        },
        this);
    picker->start();
    return {};
}

QVariantMap ScreenShotService::CaptureWorkspace(const QVariantMap &options,
                                                const QDBusUnixFileDescriptor &pipe)
{
    const auto pid = callerPid();
    if (!authorizeCaller(pid)) {
        sendErrorReply(QString::fromLatin1(kErrNotAuthorized), QStringLiteral("Not authorized to take screenshots"));
        return {};
    }
    const auto monitors = m_hypr.queryMonitors();
    const QRect bounds = workspaceLogicalBounds(monitors);
    if (bounds.isEmpty()) {
        sendErrorReply(QString::fromLatin1(kErrInvalidScreen), QStringLiteral("No active monitors"));
        return {};
    }
    const int fd = duplicatePipe(pipe);
    if (fd < 0) {
        sendErrorReply(QString::fromLatin1(kErrFileDescriptor), QStringLiteral("Invalid file descriptor"));
        return {};
    }
    const auto opts = parseOptions(options);
    setDelayedReply(true);
    runMultiOutputCapture(bounds, monitors, opts, opts.hideCallerWindows ? pid : std::nullopt, message(), fd);
    return {};
}

} // namespace BwmScreenshot
