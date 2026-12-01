-- Puente F2: opciones de kwinrc, convertidas por kde-config-bridge.py.
-- Se carga después de la configuración común y antes de ~/.config/bwm/user/hyprland.lua.
local state = (os.getenv("XDG_STATE_HOME") or (os.getenv("HOME") .. "/.local/state")) .. "/bwm/plasma/kwin.lua"
local ok, settings = pcall(dofile, state)
local k = ok and type(settings) == "table" and settings or {}
local follows = k.focus ~= nil and k.focus ~= "ClickToFocus"
local native_snap = not (hl.plugin and hl.plugin.breezebars and hl.plugin.breezebars.snap_config)
local native_blur = false
-- Preserve real client frame/shadow pixels in floating CSD windows. Old plugins retain
-- their previous fallback until the next session; user Lua still loads after this.
if hl.plugin and hl.plugin.breezebars and hl.plugin.breezebars.client_frames then
    hl.plugin.breezebars.client_frames({ enabled = true })
end
if hl.plugin and hl.plugin.breezebars and hl.plugin.breezebars.blur_config then
    local configured, available = pcall(hl.plugin.breezebars.blur_config, {
        enabled = k.blur ~= false, strength = k.blurStrength or 15,
        saturation = k.blurSaturation or 150, noise = k.blurNoise or 5,
    })
    native_blur = configured and available == true
end

-- KWinBlur.cpp handles requested native surfaces with KWin's region-local capture,
-- QSize pyramid rounding, sampling kernels, saturation and additive noise.
-- The settings below also retain the previous Hyprland approximation for old
-- plugin builds and render targets that the native path cannot handle.
-- KWin's blur effect (plugins/blur, 6.7.5): only surfaces that ask for it are blurred
-- (ext_background_effect_v1; Hyprland does the same for layers). Both are dual Kawase with the
-- different sampling offsets and capture bounds. Keep KWin's iteration count:
-- adding three passes matched a tiny checkerboard but pulled distant wallpaper
-- colours into panels/popups (37/255 error versus 2/255 with four passes in the
-- distant-colour fixture). This bounds the kernel; it does not reproduce KWin's
-- per-region capture or its shader exactly (docs/BREEZE_THEME_COMPATIBILITY.md).
-- KWin 6.7.5 has no separate background-contrast effect: its blur only applies a saturation
-- matrix (kwinrc [Effect-blur] Saturation, default 150 %) with contrast 1 and no brightness.
-- Contrast and brightness stay neutral here as well: boosting them made the blurred area lighter
-- than the unblurred pixels around a Plasma style's mask, which showed its stepped edge. Hyprland
-- has no linear saturation; its vibrancy is fitted to KWin's matrix (0.24 per extra 100 %,
-- darkness 1: mean 3.1/255 at 150 % over wallpaper colours, BWM_CONTEXT §412).
local kwin_blur = { { 1, 1.5 }, { 1, 2 }, { 2, 2.5 }, { 2, 3 }, { 3, 2.6 }, { 3, 3.2 }, { 3, 3.8 },
    { 3, 4.4 }, { 3, 5 }, { 4, 23 / 6 }, { 4, 14 / 3 }, { 4, 5.5 }, { 4, 19 / 3 }, { 4, 43 / 6 }, { 4, 8 } }
local blur_step = kwin_blur[math.max(1, math.min(15, math.floor(k.blurStrength or 15)))]
hl.config({
    input = { follow_mouse = follows and 1 or 2 },
    decoration = { blur = {
        enabled = k.blur ~= false,
        passes = blur_step[1],
        size = math.floor(blur_step[2] + 0.5),
        noise = 0, contrast = 1, brightness = 1,
        vibrancy = math.max(0, 0.24 * ((k.blurSaturation or 150) / 100 - 1)), vibrancy_darkness = 1,
        -- The KWin renderer needs the background behind each requesting surface,
        -- not Hyprland's shared precomputed full-monitor blur. Older plugins keep
        -- the existing approximation until the next login adopts the new ABI.
        new_optimizations = not native_blur, ignore_opacity = true, xray = false, popups = false,
    } },
    general = { snap = {
        enabled = native_snap and ((k.borderSnap or 10) > 0 or (k.windowSnap or 10) > 0),
        monitor_gap = k.borderSnap or 10,
        window_gap = k.windowSnap or 10,
    } },
})
-- F10: KWin magnets use the complete KDE frame. Disable the competing native magnet above.
if not native_snap then
    hl.plugin.breezebars.snap_config({ border = k.borderSnap or 10, window = k.windowSnap or 10,
        center = k.centerSnap or 0, overlapOnly = k.snapOnlyOverlapping or false,
        quickTile = k.quickTile ~= false, maximize = k.edgeMaximize ~= false, cornerRatio = k.cornerRatio or 0.25 })
    local tiles = io.open((os.getenv("XDG_STATE_HOME") or os.getenv("HOME") .. "/.local/state") .. "/bwm/plasma/kwintiles.lua", "r")
    if tiles then
        tiles:close()
        dofile((os.getenv("XDG_STATE_HOME") or os.getenv("HOME") .. "/.local/state") .. "/bwm/plasma/kwintiles.lua")
    end
end
-- R7: Las animaciones y AnimationDurationFactor viven únicamente en skins/plasma/hypr/animations.lua.

-- El plugin actual sólo admite un banco de botones y los glifos I/A/X. El estado conserva ambos
-- bancos completos para F6a/F6b; no se finge que menú, ayuda o enrollar ya están portados.
if hl.plugin and hl.plugin.breezebars then
    -- Minimizar y maximizar: kwin-window.py (F8), con la semántica de KWin; el plugin añade la dirección
    local kw = "python3 " .. os.getenv("HOME") .. "/.config/hypr/skins/plasma/scripts/kwin-window.py "
    local actions = {
        Maximize = kw .. "maximize --mode toggle",
        ["Maximize (vertical only)"] = kw .. "maximize --mode vertical",
        ["Maximize (horizontal only)"] = kw .. "maximize --mode horizontal",
        Minimize = kw .. "minimize",
        Close = 'hyprctl dispatch "hl.dsp.window.close()"',
        Nothing = "",
    }
    local left, right = k.buttonsLeft or "M", k.buttonsRight or "IAX"
    local on_left = right == "" and left ~= ""
    local buttons = on_left and left or right
    hl.config({ plugin = { breezebars = {
        bar_buttons_alignment = on_left and "left" or "right",
        on_double_click = actions[k.doubleClick or "Maximize"] or "",
    } } })
    -- Rueda sobre la barra (kwinrc [MouseBindings] CommandTitlebarWheel); la interpreta el plugin.
    -- Sólo con un breezebars que la conozca (F6b): una opción desconocida daría error de configuración.
    if hl.plugin.breezebars.add_button and k.wheel then
        pcall(hl.config, { plugin = { breezebars = { on_wheel = k.wheel } } })
    end
    if hl.plugin.breezebars.add_button then
        local definitions = {
            X = { "close", actions.Close, "0xffda4453" },
            A = { "maximize", actions.Maximize, "0xfffcfcfc" },
            I = { "minimize", actions.Minimize, "0xfffcfcfc" },
        }
        -- En el banco derecho, add_button cuenta desde el extremo derecho hacia dentro.
        local first, last, step = #buttons, 1, -1
        if on_left then first, last, step = 1, #buttons, 1 end
        for i = first, last, step do
            local def = definitions[buttons:sub(i, i)]
            if def then
                hl.plugin.breezebars.add_button({
                    bg_color = def[3], fg_color = "0xfffcfcfc", size = 20,
                    icon = "breeze:" .. def[1], action = def[2],
                })
            end
        end
    end
end
return k
