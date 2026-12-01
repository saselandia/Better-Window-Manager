// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
// Synthetic Wayland CSD client modeling a frameless app with a 10px transparent
// resize border (e.g. Electron/Chromium WaylandWindowDecorations):
//   buffer:   420x300
//   geometry: (10, 10, 400, 280)
//   input:    (0, 0, 420, 300)  (covers full buffer; no non-interactive shadow halo)
//   opaque:   (10, 10, 400, 280) (covers all 4 corners squarely)
// Modes: "single" (opaque rect painted in root surface) or "subsurface" (transparent
// root 420x300 + opaque 400x280 subsurface at (10, 10), like Chromium Viz).
#include <wayland-client.h>
#include "xdg-shell-client-protocol.h"
#include "xdg-decoration-unstable-v1-client-protocol.h"
#include <sys/mman.h>
#include <unistd.h>
#include <csignal>
#include <cstdlib>
#include <cstring>
#include <vector>

namespace {
volatile sig_atomic_t stop = 0;
wl_compositor* compositor = nullptr;
wl_subcompositor* subcompositor = nullptr;
wl_shm* shm = nullptr;
xdg_wm_base* wm_base = nullptr;
zxdg_decoration_manager_v1* deco_mgr = nullptr;
bool configured = false;

wl_buffer* make_buffer(int w, int h, bool fill_all, int gx, int gy, int gw, int gh, uint32_t argb) {
    const size_t bytes = size_t(w) * h * 4;
    std::vector<uint32_t> px(size_t(w) * h, 0);
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            if (fill_all || (x >= gx && x < gx + gw && y >= gy && y < gy + gh))
                px[size_t(y) * w + x] = argb;
        }
    }
    const int fd = memfd_create("bwm-resize-inset", MFD_CLOEXEC);
    if (fd < 0 || write(fd, px.data(), bytes) != ssize_t(bytes))
        std::abort();
    wl_shm_pool* pool = wl_shm_create_pool(shm, fd, int(bytes));
    wl_buffer* buf = wl_shm_pool_create_buffer(pool, 0, w, h, w * 4, WL_SHM_FORMAT_ARGB8888);
    wl_shm_pool_destroy(pool);
    close(fd);
    return buf;
}
}

int main(int argc, char** argv) {
    const bool use_sub = argc > 1 && std::strcmp(argv[1], "subsurface") == 0;
    std::signal(SIGTERM, [](int) { stop = 1; });
    std::signal(SIGINT, [](int) { stop = 1; });

    wl_display* display = wl_display_connect(nullptr);
    if (!display) return 2;
    wl_registry* registry = wl_display_get_registry(display);
    static const wl_registry_listener reg_listener{
        [](void*, wl_registry* r, uint32_t id, const char* iface, uint32_t) {
            if (!std::strcmp(iface, "wl_compositor"))
                compositor = static_cast<wl_compositor*>(wl_registry_bind(r, id, &wl_compositor_interface, 4));
            else if (!std::strcmp(iface, "wl_subcompositor"))
                subcompositor = static_cast<wl_subcompositor*>(wl_registry_bind(r, id, &wl_subcompositor_interface, 1));
            else if (!std::strcmp(iface, "wl_shm"))
                shm = static_cast<wl_shm*>(wl_registry_bind(r, id, &wl_shm_interface, 1));
            else if (!std::strcmp(iface, "xdg_wm_base"))
                wm_base = static_cast<xdg_wm_base*>(wl_registry_bind(r, id, &xdg_wm_base_interface, 2));
            else if (!std::strcmp(iface, "zxdg_decoration_manager_v1"))
                deco_mgr = static_cast<zxdg_decoration_manager_v1*>(wl_registry_bind(r, id, &zxdg_decoration_manager_v1_interface, 1));
        },
        [](void*, wl_registry*, uint32_t) {}
    };
    wl_registry_add_listener(registry, &reg_listener, nullptr);
    wl_display_roundtrip(display);
    if (!compositor || !shm || !wm_base || (use_sub && !subcompositor)) return 3;

    static const xdg_wm_base_listener wm_listener{
        [](void*, xdg_wm_base* base, uint32_t serial) { xdg_wm_base_pong(base, serial); }
    };
    xdg_wm_base_add_listener(wm_base, &wm_listener, nullptr);

    constexpr int W = 400, H = 280, INSET = 10;
    constexpr int BW = W + 2 * INSET, BH = H + 2 * INSET;
    constexpr uint32_t BLUE = 0xff2a6f97; // RGB (42, 111, 151)

    wl_surface* root = wl_compositor_create_surface(compositor);
    xdg_surface* xdg_surf = xdg_wm_base_get_xdg_surface(wm_base, root);
    xdg_toplevel* top = xdg_surface_get_toplevel(xdg_surf);
    xdg_toplevel_set_app_id(top, "bwm-resize-inset");
    xdg_toplevel_set_title(top, use_sub ? "Resize Inset Subsurface" : "Resize Inset Single");

    zxdg_toplevel_decoration_v1* deco = nullptr;
    if (deco_mgr) {
        deco = zxdg_decoration_manager_v1_get_toplevel_decoration(deco_mgr, top);
        zxdg_toplevel_decoration_v1_set_mode(deco, ZXDG_TOPLEVEL_DECORATION_V1_MODE_CLIENT_SIDE);
    }

    static const xdg_surface_listener surf_listener{
        [](void*, xdg_surface* s, uint32_t serial) {
            xdg_surface_ack_configure(s, serial);
            configured = true;
        }
    };
    static const xdg_toplevel_listener top_listener{
        [](void*, xdg_toplevel*, int32_t, int32_t, wl_array*) {},
        [](void*, xdg_toplevel*) { stop = 1; }
    };
    xdg_surface_add_listener(xdg_surf, &surf_listener, nullptr);
    xdg_toplevel_add_listener(top, &top_listener, nullptr);
    wl_surface_commit(root);

    while (!configured && !stop && wl_display_dispatch(display) >= 0) {}
    if (stop) return 0;

    wl_buffer* root_buf = make_buffer(BW, BH, false, INSET, INSET, W, H, use_sub ? 0x00000000 : BLUE);
    xdg_surface_set_window_geometry(xdg_surf, INSET, INSET, W, H);
    wl_region* input = wl_compositor_create_region(compositor);
    wl_region_add(input, 0, 0, BW, BH);
    wl_surface_set_input_region(root, input);
    wl_region_destroy(input);

    wl_surface* child = nullptr;
    wl_subsurface* sub = nullptr;
    wl_buffer* child_buf = nullptr;
    if (use_sub) {
        child = wl_compositor_create_surface(compositor);
        sub = wl_subcompositor_get_subsurface(subcompositor, child, root);
        wl_subsurface_set_position(sub, INSET, INSET);
        wl_subsurface_set_desync(sub);
        wl_region* c_opaque = wl_compositor_create_region(compositor);
        wl_region_add(c_opaque, 0, 0, W, H);
        wl_surface_set_opaque_region(child, c_opaque);
        wl_region_destroy(c_opaque);
        child_buf = make_buffer(W, H, true, 0, 0, W, H, BLUE);
        wl_surface_attach(child, child_buf, 0, 0);
        wl_surface_damage(child, 0, 0, W, H);
        wl_surface_commit(child);
    } else {
        wl_region* opaque = wl_compositor_create_region(compositor);
        wl_region_add(opaque, INSET, INSET, W, H);
        wl_surface_set_opaque_region(root, opaque);
        wl_region_destroy(opaque);
    }

    wl_surface_attach(root, root_buf, 0, 0);
    wl_surface_damage(root, 0, 0, BW, BH);
    wl_surface_commit(root);
    wl_display_flush(display);

    while (!stop && wl_display_dispatch(display) >= 0) {}

    if (child_buf) wl_buffer_destroy(child_buf);
    if (sub) wl_subsurface_destroy(sub);
    if (child) wl_surface_destroy(child);
    if (root_buf) wl_buffer_destroy(root_buf);
    if (deco) zxdg_toplevel_decoration_v1_destroy(deco);
    xdg_toplevel_destroy(top);
    xdg_surface_destroy(xdg_surf);
    wl_surface_destroy(root);
    wl_display_disconnect(display);
    return 0;
}
