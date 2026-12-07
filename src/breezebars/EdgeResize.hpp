#pragma once
// Universal resize band (§457). Pure geometry, no Hyprland types: tested by
// tests/breezebars_wire_test.cpp.
//
// KWin resizes a window from its decoration input region (frame + resizeOnlyBorders). That
// leaves windows without a usable band: client-side decorations with a few pixels of handles
// (or none), X11 windows that draw their own frame, KDE decorations with no borders before the
// decoration reports its resize-only borders. BWM adds one band of `band` logical pixels around
// the *visible* frame of every resizable floating window. The decoration's sections keep priority;
// inside the band BWM also takes the client's transparent margin (Electron frame:false resize
// border, GTK shadow), which clients handle unreliably (§459). Client popups keep their clicks.
// Corners take `corner` pixels along each edge, as KDecoration's sections (2 x largeSpacing).

#include <cstdint>

namespace BwmEdge {

    constexpr uint8_t TOP = 1, BOTTOM = 2, LEFT = 4, RIGHT = 8; // Layout::eRectCorner bits

    struct SRect {
        double x = 0, y = 0, w = 0, h = 0;
    };
    struct SBand {
        double left = 0, top = 0, right = 0, bottom = 0; // 0: that edge cannot be resized
    };

    // Edges to resize for a point near `frame`: 0 if the point is inside the frame, outside the band
    // or only on a disabled side.
    inline uint8_t section(const SRect& frame, const SBand& band, double corner, double px, double py) {
        if (frame.w <= 0 || frame.h <= 0)
            return 0;
        const double x0 = frame.x, y0 = frame.y, x1 = frame.x + frame.w, y1 = frame.y + frame.h;
        if (px < x0 - band.left || px >= x1 + band.right || py < y0 - band.top || py >= y1 + band.bottom)
            return 0;
        const bool left = px < x0, right = px >= x1, top = py < y0, bottom = py >= y1;
        if (!left && !right && !top && !bottom)
            return 0; // inside the window: the client's own content
        uint8_t edges = 0;
        if (left || right) {
            edges |= left ? LEFT : RIGHT;
            if (top || py < y0 + corner)
                edges |= TOP;
            else if (bottom || py >= y1 - corner)
                edges |= BOTTOM;
        } else {
            edges |= top ? TOP : BOTTOM;
            if (px < x0 + corner)
                edges |= LEFT;
            else if (px >= x1 - corner)
                edges |= RIGHT;
        }
        // A side that cannot be resized (maximized axis, fixed size) drops out of the corner too
        if (band.left <= 0)
            edges &= ~LEFT;
        if (band.right <= 0)
            edges &= ~RIGHT;
        if (band.top <= 0)
            edges &= ~TOP;
        if (band.bottom <= 0)
            edges &= ~BOTTOM;
        return edges;
    }

    inline const char* cursor(uint8_t edges) {
        switch (edges) {
            case LEFT: return "left_side";
            case RIGHT: return "right_side";
            case TOP: return "top_side";
            case BOTTOM: return "bottom_side";
            case TOP | LEFT: return "top_left_corner";
            case TOP | RIGHT: return "top_right_corner";
            case BOTTOM | LEFT: return "bottom_left_corner";
            case BOTTOM | RIGHT: return "bottom_right_corner";
            default: return nullptr;
        }
    }
}
