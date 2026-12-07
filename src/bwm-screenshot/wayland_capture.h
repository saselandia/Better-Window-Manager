// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include <QHash>
#include <QImage>
#include <QObject>
#include <QString>
#include <functional>
#include <memory>
#include <vector>

struct wl_display;
struct wl_registry;
struct wl_shm;
struct wl_output;
struct ext_foreign_toplevel_list_v1;
struct ext_foreign_toplevel_handle_v1;
struct hyprland_toplevel_mapping_manager_v1;
struct hyprland_toplevel_window_mapping_handle_v1;
struct ext_output_image_capture_source_manager_v1;
struct ext_foreign_toplevel_image_capture_source_manager_v1;
struct ext_image_copy_capture_manager_v1;
struct ext_image_capture_source_v1;

namespace BwmScreenshot {

class WaylandCapture : public QObject {
    Q_OBJECT
public:
    using CaptureCallback = std::function<void(const QImage &image, const QString &error)>;

    explicit WaylandCapture(QObject *parent = nullptr);
    ~WaylandCapture() override;

    bool outputCaptureReady() const;
    bool toplevelCaptureReady() const;
    QStringList knownOutputs() const;
    int knownToplevelCount() const;

    void captureOutput(const QString &outputName, bool includeCursor, CaptureCallback cb);
    void captureToplevel(quint64 windowAddress, bool includeCursor, CaptureCallback cb);

private:
    struct OutputEntry {
        WaylandCapture *owner = nullptr;
        quint32 globalName = 0;
        wl_output *output = nullptr;
        QString name;
        ~OutputEntry();
    };
    struct ToplevelEntry {
        WaylandCapture *owner = nullptr;
        ext_foreign_toplevel_handle_v1 *handle = nullptr;
        hyprland_toplevel_window_mapping_handle_v1 *mapping = nullptr;
        quint64 address = 0;
        bool closed = false;
        ~ToplevelEntry();
    };

    void startCapture(ext_image_capture_source_v1 *source, bool includeCursor, CaptureCallback cb);
    void mapToplevel(ToplevelEntry *entry);

    static void onGlobal(void *data, wl_registry *reg, uint32_t name, const char *iface, uint32_t version);
    static void onGlobalRemove(void *data, wl_registry *reg, uint32_t name);

    wl_display *m_display = nullptr;
    wl_registry *m_registry = nullptr;
    wl_shm *m_shm = nullptr;
    ext_foreign_toplevel_list_v1 *m_toplevelList = nullptr;
    hyprland_toplevel_mapping_manager_v1 *m_mappingMgr = nullptr;
    ext_output_image_capture_source_manager_v1 *m_outputSourceMgr = nullptr;
    ext_foreign_toplevel_image_capture_source_manager_v1 *m_toplevelSourceMgr = nullptr;
    ext_image_copy_capture_manager_v1 *m_copyMgr = nullptr;

    std::vector<std::unique_ptr<OutputEntry>> m_outputs;
    std::vector<std::unique_ptr<ToplevelEntry>> m_toplevels;
};

} // namespace BwmScreenshot
