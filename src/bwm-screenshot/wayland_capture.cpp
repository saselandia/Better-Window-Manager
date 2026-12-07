// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#include "wayland_capture.h"
#include "capture_math.h"

#include "bwm-ss-copy-client.h"
#include "bwm-ss-foreign-client.h"
#include "bwm-ss-mapping-client.h"
#include "bwm-ss-source-client.h"

#include <QGuiApplication>
#include <QTimer>
#include <QtGui/qguiapplication_platform.h>
#include <wayland-client.h>

#include <algorithm>
#include <sys/mman.h>
#include <unistd.h>

namespace BwmScreenshot {

namespace {

constexpr qint64 kMaxSingleBufferBytes = 128ll * 1024 * 1024; // 8K RGBA8

class CaptureJob : public QObject {
public:
    wl_display *display = nullptr;
    wl_shm *shm = nullptr;
    ext_image_capture_source_v1 *source = nullptr;
    ext_image_copy_capture_session_v1 *session = nullptr;
    ext_image_copy_capture_frame_v1 *frame = nullptr;
    wl_buffer *buffer = nullptr;
    void *pixels = MAP_FAILED;
    qint64 bytes = 0;

    uint32_t width = 0;
    uint32_t height = 0;
    uint32_t shmFormat = 0;
    uint32_t transform = 0;

    uint32_t pendingWidth = 0;
    uint32_t pendingHeight = 0;
    uint32_t pendingFormat = 0;
    bool constraintsOpen = false;
    bool hasFormat = false;
    bool finished = false;

    QTimer timeout;
    WaylandCapture::CaptureCallback callback;

    CaptureJob(wl_display *disp,
               wl_shm *shmGlobal,
               ext_image_copy_capture_manager_v1 *copyMgr,
               ext_image_capture_source_v1 *src,
               bool includeCursor,
               WaylandCapture::CaptureCallback cb,
               QObject *parent)
        : QObject(parent)
        , display(disp)
        , shm(shmGlobal)
        , source(src)
        , callback(std::move(cb))
    {
        timeout.setSingleShot(true);
        timeout.setInterval(4000);
        connect(&timeout, &QTimer::timeout, this, [this] {
            finish({}, QStringLiteral("Wayland image copy capture timed out"));
        });

        const uint32_t opts = includeCursor ? EXT_IMAGE_COPY_CAPTURE_MANAGER_V1_OPTIONS_PAINT_CURSORS : 0;
        session = ext_image_copy_capture_manager_v1_create_session(copyMgr, source, opts);
        if (!session) {
            finish({}, QStringLiteral("Failed to create Wayland capture session"));
            return;
        }
        static const ext_image_copy_capture_session_v1_listener kSessionListener = {
            [](void *p, ext_image_copy_capture_session_v1 *, uint32_t w, uint32_t h) {
                auto *j = static_cast<CaptureJob *>(p);
                j->beginConstraints();
                j->pendingWidth = w;
                j->pendingHeight = h;
            },
            [](void *p, ext_image_copy_capture_session_v1 *, uint32_t fmt) {
                auto *j = static_cast<CaptureJob *>(p);
                j->beginConstraints();
                const auto qfmt = pixelFormatFromShmOrDrm(fmt);
                if (qfmt != QImage::Format_Invalid) {
                    // Prefer ARGB8888 / XRGB8888 over 10-bit or byte-swapped formats.
                    const bool better = !j->hasFormat ||
                        qfmt == QImage::Format_ARGB32_Premultiplied ||
                        (qfmt == QImage::Format_RGB32 && pixelFormatFromShmOrDrm(j->pendingFormat) != QImage::Format_ARGB32_Premultiplied);
                    if (better) {
                        j->pendingFormat = fmt;
                        j->hasFormat = true;
                    }
                }
            },
            [](void *p, ext_image_copy_capture_session_v1 *, wl_array *) {
                static_cast<CaptureJob *>(p)->beginConstraints();
            },
            [](void *p, ext_image_copy_capture_session_v1 *, uint32_t, wl_array *) {
                static_cast<CaptureJob *>(p)->beginConstraints();
            },
            [](void *p, ext_image_copy_capture_session_v1 *) {
                static_cast<CaptureJob *>(p)->onConstraintsDone();
            },
            [](void *p, ext_image_copy_capture_session_v1 *) {
                static_cast<CaptureJob *>(p)->finish({}, QStringLiteral("Wayland capture session stopped"));
            },
        };
        ext_image_copy_capture_session_v1_add_listener(session, &kSessionListener, this);
        timeout.start();
        wl_display_flush(display);
    }

    ~CaptureJob() override
    {
        cleanup();
    }

    void beginConstraints()
    {
        if (!constraintsOpen) {
            constraintsOpen = true;
            hasFormat = false;
            pendingWidth = width;
            pendingHeight = height;
        }
    }

    void releaseBuffer()
    {
        if (frame) {
            ext_image_copy_capture_frame_v1_destroy(frame);
            frame = nullptr;
        }
        if (buffer) {
            wl_buffer_destroy(buffer);
            buffer = nullptr;
        }
        if (pixels != MAP_FAILED) {
            munmap(pixels, size_t(bytes));
            pixels = MAP_FAILED;
            bytes = 0;
        }
    }

    void cleanup()
    {
        timeout.stop();
        releaseBuffer();
        if (session) {
            ext_image_copy_capture_session_v1_destroy(session);
            session = nullptr;
        }
        if (source) {
            ext_image_capture_source_v1_destroy(source);
            source = nullptr;
        }
    }

    void finish(const QImage &img, const QString &err)
    {
        if (finished)
            return;
        finished = true;
        cleanup();
        auto cb = std::move(callback);
        deleteLater();
        if (cb)
            cb(img, err);
    }

    void onConstraintsDone()
    {
        if (finished)
            return;
        constraintsOpen = false;
        releaseBuffer();
        if (!hasFormat || pendingWidth == 0 || pendingHeight == 0 || pendingWidth > 16384 || pendingHeight > 16384) {
            finish({}, QStringLiteral("No supported SHM format or invalid capture buffer size"));
            return;
        }
        const qint64 sz = qint64(pendingWidth) * qint64(pendingHeight) * 4;
        if (sz <= 0 || sz > kMaxSingleBufferBytes) {
            finish({}, QStringLiteral("Capture buffer exceeds maximum size"));
            return;
        }
        width = pendingWidth;
        height = pendingHeight;
        shmFormat = pendingFormat;

        const int fd = memfd_create("bwm-screenshot-shm", MFD_CLOEXEC);
        if (fd < 0) {
            finish({}, QStringLiteral("memfd_create failed"));
            return;
        }
        if (ftruncate(fd, sz) != 0) {
            close(fd);
            finish({}, QStringLiteral("ftruncate failed"));
            return;
        }
        pixels = mmap(nullptr, size_t(sz), PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
        if (pixels == MAP_FAILED) {
            close(fd);
            finish({}, QStringLiteral("mmap failed"));
            return;
        }
        bytes = sz;
        wl_shm_pool *pool = wl_shm_create_pool(shm, fd, int(sz));
        close(fd);
        buffer = wl_shm_pool_create_buffer(pool, 0, int(width), int(height), int(width * 4), shmFormat);
        wl_shm_pool_destroy(pool);
        static const wl_buffer_listener kBufListener = {[](void *, wl_buffer *) {}};
        wl_buffer_add_listener(buffer, &kBufListener, this);

        requestFrame();
    }

    void requestFrame()
    {
        if (finished || frame || !buffer)
            return;
        transform = 0;
        frame = ext_image_copy_capture_session_v1_create_frame(session);
        static const ext_image_copy_capture_frame_v1_listener kFrameListener = {
            [](void *p, ext_image_copy_capture_frame_v1 *, uint32_t t) {
                static_cast<CaptureJob *>(p)->transform = t;
            },
            [](void *, ext_image_copy_capture_frame_v1 *, int32_t, int32_t, int32_t, int32_t) {},
            [](void *, ext_image_copy_capture_frame_v1 *, uint32_t, uint32_t, uint32_t) {},
            [](void *p, ext_image_copy_capture_frame_v1 *) {
                auto *j = static_cast<CaptureJob *>(p);
                const QImage::Format qfmt = pixelFormatFromShmOrDrm(j->shmFormat);
                QImage view(static_cast<const uchar *>(j->pixels), int(j->width), int(j->height), int(j->width * 4), qfmt);
                QImage out = applyWaylandTransform(view.copy(), j->transform);
                if (out.isNull()) {
                    j->finish({}, QStringLiteral("Failed to convert or transform captured frame"));
                    return;
                }
                j->finish(out, {});
            },
            [](void *p, ext_image_copy_capture_frame_v1 *, uint32_t reason) {
                auto *j = static_cast<CaptureJob *>(p);
                if (reason == EXT_IMAGE_COPY_CAPTURE_FRAME_V1_FAILURE_REASON_BUFFER_CONSTRAINTS) {
                    ext_image_copy_capture_frame_v1_destroy(j->frame);
                    j->frame = nullptr;
                } else {
                    j->finish({}, QStringLiteral("Wayland capture frame failed (reason %1)").arg(reason));
                }
            },
        };
        ext_image_copy_capture_frame_v1_add_listener(frame, &kFrameListener, this);
        ext_image_copy_capture_frame_v1_attach_buffer(frame, buffer);
        ext_image_copy_capture_frame_v1_damage_buffer(frame, 0, 0, int(width), int(height));
        ext_image_copy_capture_frame_v1_capture(frame);
        wl_display_flush(display);
    }
};

} // namespace

WaylandCapture::OutputEntry::~OutputEntry()
{
    if (output)
        wl_output_destroy(output);
}

WaylandCapture::ToplevelEntry::~ToplevelEntry()
{
    if (mapping)
        hyprland_toplevel_window_mapping_handle_v1_destroy(mapping);
    if (handle)
        ext_foreign_toplevel_handle_v1_destroy(handle);
}

WaylandCapture::WaylandCapture(QObject *parent)
    : QObject(parent)
{
    auto *native = qGuiApp ? qGuiApp->nativeInterface<QNativeInterface::QWaylandApplication>() : nullptr;
    m_display = native ? native->display() : nullptr;
    if (!m_display)
        return;

    m_registry = wl_display_get_registry(m_display);
    static const wl_registry_listener kRegListener = {onGlobal, onGlobalRemove};
    wl_registry_add_listener(m_registry, &kRegListener, this);
    wl_display_roundtrip(m_display);
    wl_display_roundtrip(m_display);
}

WaylandCapture::~WaylandCapture()
{
    m_toplevels.clear();
    m_outputs.clear();
    if (m_copyMgr)
        ext_image_copy_capture_manager_v1_destroy(m_copyMgr);
    if (m_toplevelSourceMgr)
        ext_foreign_toplevel_image_capture_source_manager_v1_destroy(m_toplevelSourceMgr);
    if (m_outputSourceMgr)
        ext_output_image_capture_source_manager_v1_destroy(m_outputSourceMgr);
    if (m_mappingMgr)
        hyprland_toplevel_mapping_manager_v1_destroy(m_mappingMgr);
    if (m_toplevelList)
        ext_foreign_toplevel_list_v1_destroy(m_toplevelList);
    if (m_shm)
        wl_shm_destroy(m_shm);
    if (m_registry)
        wl_registry_destroy(m_registry);
}

bool WaylandCapture::outputCaptureReady() const
{
    return m_display && m_shm && m_outputSourceMgr && m_copyMgr;
}

bool WaylandCapture::toplevelCaptureReady() const
{
    return m_display && m_shm && m_toplevelList && m_mappingMgr && m_toplevelSourceMgr && m_copyMgr;
}

QStringList WaylandCapture::knownOutputs() const
{
    QStringList out;
    for (const auto &e : m_outputs) {
        if (!e->name.isEmpty())
            out.append(e->name);
    }
    return out;
}

int WaylandCapture::knownToplevelCount() const
{
    int n = 0;
    for (const auto &e : m_toplevels) {
        if (!e->closed && e->address != 0)
            ++n;
    }
    return n;
}

void WaylandCapture::mapToplevel(ToplevelEntry *entry)
{
    if (!m_mappingMgr || !entry || entry->mapping || entry->closed || !entry->handle)
        return;
    entry->mapping = hyprland_toplevel_mapping_manager_v1_get_window_for_toplevel(m_mappingMgr, entry->handle);
    static const hyprland_toplevel_window_mapping_handle_v1_listener kMapListener = {
        [](void *p, hyprland_toplevel_window_mapping_handle_v1 *, uint32_t hi, uint32_t lo) {
            static_cast<ToplevelEntry *>(p)->address = (quint64(hi) << 32) | lo;
        },
        [](void *p, hyprland_toplevel_window_mapping_handle_v1 *) {
            static_cast<ToplevelEntry *>(p)->closed = true;
        },
    };
    hyprland_toplevel_window_mapping_handle_v1_add_listener(entry->mapping, &kMapListener, entry);
}

void WaylandCapture::onGlobal(void *data, wl_registry *reg, uint32_t name, const char *iface, uint32_t version)
{
    auto *self = static_cast<WaylandCapture *>(data);
    const QByteArray type(iface);
    if (type == "wl_shm" && !self->m_shm) {
        self->m_shm = static_cast<wl_shm *>(wl_registry_bind(reg, name, &wl_shm_interface, 1));
    } else if (type == "wl_output") {
        const uint32_t bindVer = std::min<uint32_t>(version, 4);
        auto entry = std::make_unique<OutputEntry>();
        entry->owner = self;
        entry->globalName = name;
        entry->output = static_cast<wl_output *>(wl_registry_bind(reg, name, &wl_output_interface, bindVer));
        static const wl_output_listener kOutListener = {
            [](void *, wl_output *, int32_t, int32_t, int32_t, int32_t, int32_t, const char *, const char *, int32_t) {},
            [](void *, wl_output *, uint32_t, int32_t, int32_t, int32_t) {},
            [](void *, wl_output *) {},
            [](void *, wl_output *, int32_t) {},
            [](void *p, wl_output *, const char *outName) {
                if (outName)
                    static_cast<OutputEntry *>(p)->name = QString::fromUtf8(outName);
            },
            [](void *, wl_output *, const char *) {},
        };
        wl_output_add_listener(entry->output, &kOutListener, entry.get());
        self->m_outputs.push_back(std::move(entry));
    } else if (type == "ext_foreign_toplevel_list_v1" && !self->m_toplevelList) {
        self->m_toplevelList = static_cast<ext_foreign_toplevel_list_v1 *>(
            wl_registry_bind(reg, name, &ext_foreign_toplevel_list_v1_interface, 1));
        static const ext_foreign_toplevel_list_v1_listener kListListener = {
            [](void *p, ext_foreign_toplevel_list_v1 *, ext_foreign_toplevel_handle_v1 *handle) {
                auto *s = static_cast<WaylandCapture *>(p);
                // Prune closed entries opportunistically
                std::erase_if(s->m_toplevels, [](const auto &e) { return e->closed; });
                auto entry = std::make_unique<ToplevelEntry>();
                entry->owner = s;
                entry->handle = handle;
                auto *raw = entry.get();
                s->m_toplevels.push_back(std::move(entry));
                static const ext_foreign_toplevel_handle_v1_listener kHandleListener = {
                    [](void *ep, ext_foreign_toplevel_handle_v1 *) {
                        static_cast<ToplevelEntry *>(ep)->closed = true;
                    },
                    [](void *, ext_foreign_toplevel_handle_v1 *) {},
                    [](void *, ext_foreign_toplevel_handle_v1 *, const char *) {},
                    [](void *, ext_foreign_toplevel_handle_v1 *, const char *) {},
                    [](void *, ext_foreign_toplevel_handle_v1 *, const char *) {},
                };
                ext_foreign_toplevel_handle_v1_add_listener(handle, &kHandleListener, raw);
                s->mapToplevel(raw);
            },
            [](void *, ext_foreign_toplevel_list_v1 *) {},
        };
        ext_foreign_toplevel_list_v1_add_listener(self->m_toplevelList, &kListListener, self);
    } else if (type == "hyprland_toplevel_mapping_manager_v1" && !self->m_mappingMgr) {
        self->m_mappingMgr = static_cast<hyprland_toplevel_mapping_manager_v1 *>(
            wl_registry_bind(reg, name, &hyprland_toplevel_mapping_manager_v1_interface, 1));
        for (const auto &entry : self->m_toplevels)
            self->mapToplevel(entry.get());
    } else if (type == "ext_output_image_capture_source_manager_v1" && !self->m_outputSourceMgr) {
        self->m_outputSourceMgr = static_cast<ext_output_image_capture_source_manager_v1 *>(
            wl_registry_bind(reg, name, &ext_output_image_capture_source_manager_v1_interface, 1));
    } else if (type == "ext_foreign_toplevel_image_capture_source_manager_v1" && !self->m_toplevelSourceMgr) {
        self->m_toplevelSourceMgr = static_cast<ext_foreign_toplevel_image_capture_source_manager_v1 *>(
            wl_registry_bind(reg, name, &ext_foreign_toplevel_image_capture_source_manager_v1_interface, 1));
    } else if (type == "ext_image_copy_capture_manager_v1" && !self->m_copyMgr) {
        self->m_copyMgr = static_cast<ext_image_copy_capture_manager_v1 *>(
            wl_registry_bind(reg, name, &ext_image_copy_capture_manager_v1_interface, 1));
    }
}

void WaylandCapture::onGlobalRemove(void *data, wl_registry *, uint32_t name)
{
    auto *self = static_cast<WaylandCapture *>(data);
    std::erase_if(self->m_outputs, [name](const auto &e) { return e->globalName == name; });
}

void WaylandCapture::startCapture(ext_image_capture_source_v1 *source, bool includeCursor, CaptureCallback cb)
{
    if (!source || !m_display || !m_shm || !m_copyMgr) {
        if (source)
            ext_image_capture_source_v1_destroy(source);
        if (cb)
            cb({}, QStringLiteral("Wayland capture interface unavailable"));
        return;
    }
    new CaptureJob(m_display, m_shm, m_copyMgr, source, includeCursor, std::move(cb), this);
}

void WaylandCapture::captureOutput(const QString &outputName, bool includeCursor, CaptureCallback cb)
{
    if (!outputCaptureReady()) {
        cb({}, QStringLiteral("Output image capture protocol unavailable"));
        return;
    }
    wl_output *target = nullptr;
    for (const auto &e : m_outputs) {
        if (e->name == outputName) {
            target = e->output;
            break;
        }
    }
    if (!target) {
        cb({}, QStringLiteral("Wayland output not found: %1").arg(outputName));
        return;
    }
    auto *src = ext_output_image_capture_source_manager_v1_create_source(m_outputSourceMgr, target);
    startCapture(src, includeCursor, std::move(cb));
}

void WaylandCapture::captureToplevel(quint64 windowAddress, bool includeCursor, CaptureCallback cb)
{
    if (!toplevelCaptureReady()) {
        cb({}, QStringLiteral("Toplevel image capture protocol unavailable"));
        return;
    }
    ext_foreign_toplevel_handle_v1 *target = nullptr;
    for (const auto &e : m_toplevels) {
        if (!e->closed && e->address == windowAddress) {
            target = e->handle;
            break;
        }
    }
    if (!target) {
        cb({}, QStringLiteral("Wayland toplevel not found for window address 0x%1").arg(windowAddress, 0, 16));
        return;
    }
    auto *src = ext_foreign_toplevel_image_capture_source_manager_v1_create_source(m_toplevelSourceMgr, target);
    startCapture(src, includeCursor, std::move(cb));
}

} // namespace BwmScreenshot
