// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include "hyprland_state.h"
#include "wayland_capture.h"

#include <QDBusContext>
#include <QDBusMessage>
#include <QDBusUnixFileDescriptor>
#include <QObject>
#include <QVariantMap>
#include <optional>

namespace BwmScreenshot {

class ScreenShotService : public QObject, protected QDBusContext {
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.kde.KWin.ScreenShot2")
    Q_PROPERTY(uint Version READ version)

public:
    explicit ScreenShotService(WaylandCapture *capture, QObject *parent = nullptr);
    ~ScreenShotService() override;

    bool registerOnSessionBus();
    uint version() const { return 5; }
    quint64 completedCount() const { return m_completed; }
    QString lastError() const { return m_lastError; }

public Q_SLOTS:
    QVariantMap CaptureWindow(const QString &handle, const QVariantMap &options, const QDBusUnixFileDescriptor &pipe);
    QVariantMap CaptureActiveWindow(const QVariantMap &options, const QDBusUnixFileDescriptor &pipe);
    QVariantMap CaptureArea(int x, int y, uint width, uint height, const QVariantMap &options, const QDBusUnixFileDescriptor &pipe);
    QVariantMap CaptureScreen(const QString &name, const QVariantMap &options, const QDBusUnixFileDescriptor &pipe);
    QVariantMap CaptureActiveScreen(const QVariantMap &options, const QDBusUnixFileDescriptor &pipe);
    QVariantMap CaptureInteractive(uint kind, const QVariantMap &options, const QDBusUnixFileDescriptor &pipe);
    QVariantMap CaptureWorkspace(const QVariantMap &options, const QDBusUnixFileDescriptor &pipe);

private:
    struct CaptureOptions {
        bool includeCursor = false;
        bool includeDecoration = false;
        bool includeShadow = true;
        bool nativeResolution = false;
        bool hideCallerWindows = true;
    };

    static CaptureOptions parseOptions(const QVariantMap &options);
    std::optional<qint64> callerPid() const;
    bool authorizeCaller(std::optional<qint64> pid) const;
    int duplicatePipe(const QDBusUnixFileDescriptor &pipe) const;

    void sendSuccess(const QDBusMessage &replyMsg, int fd, const QImage &image, const QVariantMap &extraAttrs);
    void sendError(const QDBusMessage &replyMsg, int fd, const QString &name, const QString &text);

    void runOutputCapture(const MonitorInfo &monitor,
                          const CaptureOptions &opts,
                          std::optional<qint64> hidePid,
                          const QDBusMessage &replyMsg,
                          int fd);
    void runMultiOutputCapture(const QRect &logicalArea,
                               const QList<MonitorInfo> &monitors,
                               const CaptureOptions &opts,
                               std::optional<qint64> hidePid,
                               const QDBusMessage &replyMsg,
                               int fd,
                               const QVariantMap &extraAttrs = {});
    void runWindowCapture(const WindowInfo &window,
                          const CaptureOptions &opts,
                          const QDBusMessage &replyMsg,
                          int fd);

    WaylandCapture *m_capture = nullptr;
    HyprlandState m_hypr;
    bool m_registered = false;
    quint64 m_completed = 0;
    QString m_lastError;
};

} // namespace BwmScreenshot
