#pragma once
#include <cstdint>
// BWM: _NET_WM_MOVERESIZE move/resize is a client request, never a guessed titlebar rectangle.
// EWMH allows button == 0 when unspecified (Chromium/Electron X11 DoWMMoveResize sends 0 for mouse drags);
// physical BTN_LEFT (leftHeld) is still required by the compositor.
namespace BwmCsd {
constexpr bool validMoveResizeButton(uint32_t button) {
    return button == 0 || button == 1;
}
constexpr bool acceptMoveRequest(uint32_t direction, uint32_t button, bool leftHeld,
                                 bool mapped, bool floating, bool fullscreen, bool underPointer) {
    return direction == 8 && validMoveResizeButton(button) && leftHeld && mapped && floating && !fullscreen && underPointer;
}
constexpr bool acceptResizeRequest(uint32_t direction, uint32_t button, bool leftHeld,
                                   bool mapped, bool floating, bool fullscreen, bool underPointer) {
    return direction <= 7 && validMoveResizeButton(button) && leftHeld && mapped && floating && !fullscreen && underPointer;
}
}
