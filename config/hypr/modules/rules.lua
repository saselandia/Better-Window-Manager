-----------------------
----- PERMISSIONS -----
-----------------------

-- See https://wiki.hypr.land/Configuring/Advanced-and-Cool/Permissions/
-- Please note permission changes here require a Hyprland restart and are not applied on-the-fly
-- for security reasons

-- hl.config({
--   ecosystem = {
--     enforce_permissions = true,
--   },
-- })

-- hl.permission("/usr/(bin|local/bin)/grim", "screencopy", "allow")
-- hl.permission("/usr/(lib|libexec|lib64)/xdg-desktop-portal-hyprland", "screencopy", "allow")
-- hl.permission("/usr/(bin|local/bin)/hyprpm", "plugin", "allow")

--------------------------------
---- WINDOWS AND WORKSPACES ----
--------------------------------

-- See https://wiki.hypr.land/Configuring/Basics/Window-Rules/
-- and https://wiki.hypr.land/Configuring/Basics/Workspace-Rules/

-- El almacén de minimizadas es compartido y puede pertenecer a otra pantalla.
-- Su traslado oculto no debe animar geometría hacia ese monitor. Al restaurar,
-- esta regla deja de coincidir; no impone una propiedad temporal a la ventana.
hl.window_rule({
    name = "bwm-minimized-storage-no-animation",
    match = { workspace = "special:minimized" },
    no_anim = true,
})

-- El compositor controla el maximizado, no el estado guardado por las apps.
-- Afecta también a sus botones CSD; usar el atajo de BWM para maximizar.
-- No suprime fullscreen (juegos/vídeo), ni los dispatchers manuales de Hyprland.
hl.window_rule({
    name  = "suppress-maximize-events",
    match = { class = ".*" },
    suppress_event = "maximize",
})

hl.window_rule({
    -- Fix some dragging issues with XWayland
    name  = "fix-xwayland-drags",
    match = {
        class      = "^$",
        title      = "^$",
        xwayland   = true,
        float      = true,
        fullscreen = false,
        pin        = false,
    },

    no_focus = true,
})

-- Layer rules also return a handle.
-- local overlayLayerRule = hl.layer_rule({
--     name  = "no-anim-overlay",
--     match = { namespace = "^my-overlay$" },
--     no_anim = true,
-- })
-- overlayLayerRule:set_enabled(false)

-- Dock de end-4 (default (end-4)/Breeze): sube desde abajo y con desenfoque, como en
-- dots-hyprland (hypr/hyprland/rules.lua: quickshell:.* y quickshell:dock)
hl.layer_rule({
    name         = "bwm-ii-dock",
    match        = { namespace = "^quickshell:dock$" },
    blur         = true,
    blur_popups  = true,
    ignore_alpha = 0.79,
    animation    = "slide bottom",
})

-- Selector de fondos de end-4: baja desde arriba, como en dots-hyprland
hl.layer_rule({
    name      = "bwm-ii-wallpaper-selector",
    match     = { namespace = "^quickshell:wallpaperSelector$" },
    animation = "slide top",
})

-- Selector de skins de end-4 (Alt+T): misma entrada desde arriba que Alt+W
hl.layer_rule({
    name      = "bwm-ii-skin-selector",
    match     = { namespace = "^quickshell:skinSelector$" },
    animation = "slide top",
})

-- BWMenu y su consola de rescate viven fuera de la barra de cualquier skin.
hl.window_rule({
    name   = "bwm-recovery-menu",
    match  = { class = "^org\\.bwm\\.menu(\\.console)?$" },
    float  = true,
    size   = "1100 760",
    center = true,
})

-- Hyprland-run windowrule
hl.window_rule({
    name  = "move-hyprland-run",
    match = { class = "hyprland-run" },

    move  = "20 monitor_h-120",
    float = true,
})

-- Nautilus file chooser dialog windowrule
hl.window_rule({
    name   = "nautilus-file-chooser",
    match  = {
        class = "org.gnome.Nautilus",
        title = "^(Open|Save|Select|Abrir|Guardar).*",
    },
    float  = true,
    size   = "1100 700",
    center = true,
})

--------------------------------
---- PERSISTENT DYNAMIC RULES --
--------------------------------

-- Reglas persistentes de ventanas (alternadas con ALT + Q)
pcall(require, "modules.persistent_rules")


-- Juegos (Steam/Proton, Wine, gamescope), en todos los estilos. El monitor lo decide
-- window-guard.py/xwayland-primary.py (principal de XWayland = monitor del workspace 1): sin él
-- Wine toma el primer monitor y el juego sale diminuto o fuera de pantalla. Aquí no se fija un
-- monitor por descripción: era el de un equipo concreto (un HP que ya no existe) y no servía.
-- De Omarchy (misc.focus_on_activate, apps/steam.lua): el juego toma el foco y sube al frente
-- cuando Wine activa su ventana (con focus_on_activate global en false se ignoraba y quedaba
-- debajo de otras), y la pantalla no se apaga mientras está a pantalla completa.
-- Las ventanas sin bordes del tamaño del monitor las pone a pantalla completa window-guard.py.
hl.window_rule({
    name              = "games-main-monitor",
    match             = {
        class = "^(steam_app_[0-9]+|gamescope|.*\\.exe|.*\\.EXE)$",
    },
    focus_on_activate = true,
    idle_inhibit      = "fullscreen",
})

-- Steam (Big Picture) tampoco deja que se apague la pantalla a pantalla completa
hl.window_rule({
    name         = "steam-idle-inhibit",
    match        = { class = "^steam$" },
    idle_inhibit = "fullscreen",
})

--------------------------------
---- ELECTRON / BROWSER RULES --
--------------------------------

-- Evitar que Electron / Chromium / Vesktop / Discord congelen WebRTC, decodificadores de video o caigan a 2 FPS al minimizar/perder foco
hl.window_rule({
    name = "electron-render-unfocused",
    match = {
        class = "^(vesktop|dev\\.vencord\\.Vesktop|discord|armcord|webcord|google-chrome.*|chromium.*|brave-browser|zen.*|firefox.*|code|Code|code-oss|vscodium|cursor|antigravity|antigravity-ide|obsidian|spotify|claude|claude-desktop|com.anthropic.Claude|codex|codex-desktop|chatgpt|ChatGPT)$",
    },
    render_unfocused = true,
})

-- Terminal flotante de los plugins de Omarchy (omarchy-shims/omarchy-launch-floating-terminal-
-- with-presentation), como su etiqueta "floating-window": flota centrada
hl.window_rule({
    name   = "omarchy-floating-terminal",
    match  = { class = "^org\\.omarchy\\.terminal$" },
    float  = true,
    size   = "875 600",
    center = true,
})

-- Omacalc conserva su tamaño nativo (incluida la escala de texto) en todas las skins.
hl.window_rule({
    name   = "omacalc",
    match  = { class = "^omacalc$" },
    float  = true,
    center = true,
})

-- Omarchy About: Fastfetch with its upstream ASCII layout, fitted by the launcher.
hl.window_rule({
    name   = "omarchy-about",
    match  = { class = "^org\\.omarchy\\.about$" },
    float  = true,
    fullscreen = false,
    size   = "1100 740",
    center = true,
})

-- Salvapantallas de terminal de Retro (skins/retro/scripts/launch-screensaver.sh), como el de Omarchy:
-- pantalla completa, sin barra de título y en su workspace especial si se reabre
hl.window_rule({
    name       = "bwm-screensaver",
    match      = { class = "^org\\.bwm\\.screensaver$" },
    fullscreen = true,
    float      = true,
    animation  = "slide",
})
