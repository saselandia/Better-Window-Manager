-- BWM F10 / R6: traditional defaults and decoration states belong only to Breeze.
-- The validated R6 breezebars plugin (blur_on_request) renders KDE decoration shadows and sets
-- no_blur at the lowest priority on windows that do not ask for blur; an older loaded plugin
-- keeps both vetoes until the next session.
local float_all = { name = "breeze-float-all", match = { class = ".*" },
    float = true, border_size = 0 }
if not (hl.plugin and hl.plugin.breezebars and hl.plugin.breezebars.blur_on_request) then
    float_all.no_shadow = true
    float_all.no_blur = true
end
hl.window_rule(float_all)
for _, state in ipairs({ { "fullscreen", { fullscreen = true } },
                         { "maximized", { tag = "bwm-maximized" } },
                         { "snapped", { tag = "snapped" } } }) do
    hl.window_rule({ name = "breeze-" .. state[1] .. "-square", match = state[2], rounding = 0 })
end
-- KWin blurs the shape of each Plasma frame (the KSvg mask). The shell asks for the frame minus
-- its shadow (BackgroundEffect); ignore_alpha drops the blur where the frame is transparent, so
-- the rounded corners keep their shape. Popups of the panel (tray, tooltips) are dialogs too.
hl.layer_rule({ name = "breeze-blur-frames",
    match = { namespace = "^(quickshell:(plasmaPanel|plasmaKickoff|plasmaNotifications|altTab|plasmaMenu)|bwm-plasma-osd|krunner)$" },
    ignore_alpha = 0.01, blur_popups = true })
-- Static helper layers (desktop click catcher and snap outline, which animates its own rect):
-- never apply KWin popup fade-in/out (600 ms OutQuart) when showing/hiding them.
-- The native Plasma desktop owns the wallpaper. A swww/awww/mpvpaper/OWE layer started late by
-- another skin's background job (or its restore) shares the background level: keep it beneath the
-- desktop (a higher order is drawn further back) instead of covering it with another wallpaper.
hl.layer_rule({ name = "breeze-wallpaper-engines-below",
    match = { namespace = "^(swww-daemon.*|awww-daemon.*|mpvpaper|owe.*)$" },
    order = 10 })
hl.layer_rule({ name = "breeze-static-layers",
    match = { namespace = "^(quickshell:(plasmaDesktop|plasmaOutline)|bwm-screenshot-picker|spectacle)$" },
    no_anim = true })
-- Panel popups (Kickoff launcher, applets, tooltips) open and dismiss immediately instead
-- of inheriting Hyprland's 150 ms linear fade-in and 600 ms fadeLayersOut linger.
hl.layer_rule({ name = "breeze-instant-popups",
    match = { namespace = "^bwm-r4-popup$" },
    no_anim = true })
-- Spectacle's rectangular-region CaptureWindow (xdg_tag "region-editor") sends set_fullscreen
-- before the initial configure, then QtWayland reacts to Hyprland's non-fullscreen initial
-- configure(0,0) by calling unset_fullscreen() once mapped. That drops the overlay out of
-- fullscreen, centering it 23 px above the panel so the screenshot bar and real panel stack.
-- Keep region-editor windows locked to fullscreen (2 2) with no open/close popin animation;
-- normal Spectacle viewer/config windows have an empty xdg_tag and remain untouched.
hl.window_rule({
    name = "breeze-spectacle-region-editor",
    match = { class = "^org\\.kde\\.spectacle$", xdg_tag = "region-editor" },
    fullscreen_state = "2 2",
    suppress_event = "fullscreen",
    no_anim = true,
})
hl.window_rule({ name = "breeze-no-capture", match = { tag = "bwm-no-capture" }, no_screen_share = true })
-- Native no-border also removes compositor borders/shadows; CSD negotiation stays automatic.
hl.window_rule({ name = "breeze-no-border", match = { tag = "bwm-no-border" },
    decorate = false, border_size = 0, no_shadow = true })

-- Sin barra de título; el campo sólo existe con el plugin breezebars cargado (Breeze)
if hl.plugin and hl.plugin.breezebars then
    hl.window_rule({
        name  = "bwm-screensaver-nobar",
        match = { class = "^org\\.bwm\\.screensaver$" },
        ["breezebars:no_bar"] = true,
    })
end
