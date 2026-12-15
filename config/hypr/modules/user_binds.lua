-- =============================================================================
-- ATAJOS DE TECLADO CONFIGURADOS (HYPRLAND LUA)
-- Archivo gestionado automáticamente por keybinds-manager.py
-- =============================================================================

local terminal    = "kitty"
local fileManager = "/home/sasel/.config/hypr/scripts/bwm-file-manager"
local menu        = "quickshell -c ii ipc call search toggle || rofi -show drun"

local ok_theme, active_theme = pcall(require, "modules.theme")
local is_plasma = ok_theme and (active_theme.name == "plasma" or (active_theme.name and string.find(active_theme.name, "plasma") ~= nil))
local fullscreen_mode = is_plasma and 1 or 0
local active_skin = ok_theme and active_theme.name or ""

local function close_window_target()
    if is_plasma then
        local c = hl.get_cursor_pos()
        local m = hl.get_monitor_at_cursor()
        local ws = m and (hl.get_active_special_workspace(m) or m.active_workspace)
        local best, best_priority = nil, -1
        if c and m then
            -- get_windows is bottom-to-top stacking order, not focus history.
            for _, w in ipairs(hl.get_windows()) do
                if w.mapped and not w.hidden and (w.pinned or (ws and w.workspace and w.workspace.id == ws.id)) then
                    local b = (hl.plugin and hl.plugin.breezebars and hl.plugin.breezebars.decoration and hl.plugin.breezebars.decoration(w.address, w.pid)) or nil
                    local ext = (b and b.visible and b.borders) or {}
                    if c.x >= w.at.x - (ext.left or 0) and c.x <= w.at.x + w.size.x + (ext.right or 0) and c.y >= w.at.y - (ext.top or 0) and c.y <= w.at.y + w.size.y + (ext.bottom or 0) then
                        local priority = w.pinned and 2 or (w.floating and 1 or 0)
                        if priority >= best_priority then best, best_priority = w, priority end
                    end
                end
            end
        end
        if best then return hl.dsp.window.close({ window = best }) end
    end
    return hl.dsp.window.close()
end

-- [General]
hl.bind("ALT + A", hl.dsp.exec_cmd("quickshell -c ii ipc call cheatsheet toggle"), { description = "General: Guía de atajos (Cheatsheet)" })
-- [Lanzadores]
hl.bind("CTRL + RETURN", hl.dsp.exec_cmd("kitty"), { description = "Lanzadores: Abrir terminal (Kitty)" })
hl.bind("SUPER + SUPER_L", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/app-launcher.sh"), { description = "Lanzadores: Menú de aplicaciones / Búsqueda", release = true })
hl.bind("ALT + E", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/bwm-file-manager"), { description = "Lanzadores: Explorador de archivos (Alt+E)" })
hl.bind("ALT + W", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/wallpaper-picker.sh"), { description = "Lanzadores: Selector de fondos de pantalla" })
-- [Ventanas]
hl.bind("ALT + X", (is_plasma and function() return hl.dispatch(close_window_target()) end or hl.dsp.window.close()), { description = "Ventanas: Cerrar ventana activa" })
hl.bind("ALT + Q", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/toggle-float-persistent.py"), { description = "Ventanas: Recordar regla flotante persistente" })
hl.bind("ALT + J", hl.dsp.layout("togglesplit"), { description = "Ventanas: Alternar división horizontal/vertical (Split)" })
if active_skin ~= "plasma" then hl.bind("ALT + RETURN", hl.dsp.window.fullscreen({ mode = fullscreen_mode, action = "toggle" }), { description = "Ventanas: Alternar pantalla completa" }) end
hl.bind("SUPER + RETURN", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/toggle-single-window-aspect.sh"), { description = "Ventanas: Alternar proporción cuadrada para ventana única (Omarchy)" })
hl.bind("ALT + TAB", hl.dsp.exec_cmd("quickshell -c ii ipc call altTab next"), { description = "Ventanas: Selector visual de ventanas (Alt+Tab)", repeating = true })
-- [Navegación]
hl.bind("ALT + left", hl.dsp.focus({ direction = "left" }), { description = "Navegación: Mover foco a la izquierda" })
hl.bind("ALT + right", hl.dsp.focus({ direction = "right" }), { description = "Navegación: Mover foco a la derecha" })
hl.bind("ALT + up", hl.dsp.focus({ direction = "up" }), { description = "Navegación: Mover foco hacia arriba" })
hl.bind("ALT + down", hl.dsp.focus({ direction = "down" }), { description = "Navegación: Mover foco hacia abajo" })
hl.bind((is_plasma and "SUPER + left" or "CTRL + left"), hl.dsp.window.move({ direction = "left" }), { description = "Navegación: Mover ventana a la izquierda", repeating = true })
hl.bind((is_plasma and "SUPER + right" or "CTRL + right"), hl.dsp.window.move({ direction = "right" }), { description = "Navegación: Mover ventana a la derecha", repeating = true })
hl.bind((is_plasma and "SUPER + up" or "CTRL + up"), hl.dsp.window.move({ direction = "up" }), { description = "Navegación: Mover ventana hacia arriba", repeating = true })
hl.bind((is_plasma and "SUPER + down" or "CTRL + down"), hl.dsp.window.move({ direction = "down" }), { description = "Navegación: Mover ventana hacia abajo", repeating = true })
-- [Espacios de trabajo]
hl.bind("ALT + S", hl.dsp.workspace.toggle_special("magic"), { description = "Espacios de trabajo: Mostrar / Ocultar espacio especial (Magic)" })
hl.bind("ALT + SHIFT + S", hl.dsp.window.move({ workspace = "special:magic" }), { description = "Espacios de trabajo: Enviar ventana al espacio especial (Magic)" })
-- [Sistema]
hl.bind("SUPER + A", hl.dsp.exec_cmd("quickshell -c ii ipc call sidebarRight toggle"), { description = "Sistema: Panel lateral / Ajustes rápidos" })
hl.bind("SUPER + I", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/open-settings.sh"), { description = "Sistema: Configuración del sistema (Settings)" })
hl.bind("SUPER + ALT + A", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/open-autostart.sh"), { description = "Sistema: Gestor de inicio automático (Autostart)" })
hl.bind("SUPER + L", hl.dsp.exec_cmd("quickshell -c ii ipc call lock activate"), { description = "Sistema: Bloquear pantalla" })
if active_skin ~= "plasma" then hl.bind("Print", hl.dsp.exec_cmd("quickshell -c ii ipc call region screenshot"), { description = "Sistema: Captura de pantalla por región (Print)" }) end
if active_skin ~= "plasma" then hl.bind("SUPER + SHIFT + S", hl.dsp.exec_cmd("quickshell -c ii ipc call region screenshot"), { description = "Sistema: Captura de pantalla alternativa (Super+Shift+S)" }) end
hl.bind("ALT + M", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/bwm-power logout"), { description = "Sistema: Menú de apagado / Salir de sesión" })
-- [Multimedia]
hl.bind("XF86AudioRaiseVolume", hl.dsp.exec_cmd("wpctl set-volume -l 1 @DEFAULT_AUDIO_SINK@ 5%+"), { description = "Multimedia: Subir volumen", locked = true, repeating = true })
hl.bind("XF86AudioLowerVolume", hl.dsp.exec_cmd("wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-"), { description = "Multimedia: Bajar volumen", locked = true, repeating = true })
hl.bind("XF86AudioMute", hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle"), { description = "Multimedia: Silenciar audio", locked = true })
hl.bind("XF86AudioMicMute", hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle"), { description = "Multimedia: Silenciar micrófono", locked = true })
hl.bind("XF86MonBrightnessUp", hl.dsp.exec_cmd("quickshell -c ii ipc call brightness increment"), { description = "Multimedia: Subir brillo de pantalla", locked = true, repeating = true })
hl.bind("XF86MonBrightnessDown", hl.dsp.exec_cmd("quickshell -c ii ipc call brightness decrement"), { description = "Multimedia: Bajar brillo de pantalla", locked = true, repeating = true })
hl.bind("XF86AudioPlay", hl.dsp.exec_cmd("playerctl play-pause"), { description = "Multimedia: Reproducir / Pausar", locked = true })
hl.bind("XF86AudioNext", hl.dsp.exec_cmd("playerctl next"), { description = "Multimedia: Pista siguiente", locked = true })
hl.bind("XF86AudioPrev", hl.dsp.exec_cmd("playerctl previous"), { description = "Multimedia: Pista anterior", locked = true })
hl.bind("XF86AudioStop", hl.dsp.exec_cmd("playerctl stop"), { description = "Multimedia: Detener reproducción", locked = true })
-- [Espacios de trabajo]
hl.bind("ALT + 1", hl.dsp.focus({ workspace = 1 }), { description = "Espacios de trabajo: Cambiar al espacio de trabajo 1" })
hl.bind("ALT + SHIFT + 1", hl.dsp.window.move({ workspace = 1 }), { description = "Espacios de trabajo: Mover ventana al espacio de trabajo 1" })
hl.bind("ALT + 2", hl.dsp.focus({ workspace = 2 }), { description = "Espacios de trabajo: Cambiar al espacio de trabajo 2" })
hl.bind("ALT + SHIFT + 2", hl.dsp.window.move({ workspace = 2 }), { description = "Espacios de trabajo: Mover ventana al espacio de trabajo 2" })
hl.bind("ALT + 3", hl.dsp.focus({ workspace = 3 }), { description = "Espacios de trabajo: Cambiar al espacio de trabajo 3" })
hl.bind("ALT + SHIFT + 3", hl.dsp.window.move({ workspace = 3 }), { description = "Espacios de trabajo: Mover ventana al espacio de trabajo 3" })
hl.bind("ALT + 4", hl.dsp.focus({ workspace = 4 }), { description = "Espacios de trabajo: Cambiar al espacio de trabajo 4" })
hl.bind("ALT + SHIFT + 4", hl.dsp.window.move({ workspace = 4 }), { description = "Espacios de trabajo: Mover ventana al espacio de trabajo 4" })
hl.bind("ALT + 5", hl.dsp.focus({ workspace = 5 }), { description = "Espacios de trabajo: Cambiar al espacio de trabajo 5" })
hl.bind("ALT + SHIFT + 5", hl.dsp.window.move({ workspace = 5 }), { description = "Espacios de trabajo: Mover ventana al espacio de trabajo 5" })
hl.bind("ALT + 6", hl.dsp.focus({ workspace = 6 }), { description = "Espacios de trabajo: Cambiar al espacio de trabajo 6" })
hl.bind("ALT + SHIFT + 6", hl.dsp.window.move({ workspace = 6 }), { description = "Espacios de trabajo: Mover ventana al espacio de trabajo 6" })
hl.bind("ALT + 7", hl.dsp.focus({ workspace = 7 }), { description = "Espacios de trabajo: Cambiar al espacio de trabajo 7" })
hl.bind("ALT + SHIFT + 7", hl.dsp.window.move({ workspace = 7 }), { description = "Espacios de trabajo: Mover ventana al espacio de trabajo 7" })
hl.bind("ALT + 8", hl.dsp.focus({ workspace = 8 }), { description = "Espacios de trabajo: Cambiar al espacio de trabajo 8" })
hl.bind("ALT + SHIFT + 8", hl.dsp.window.move({ workspace = 8 }), { description = "Espacios de trabajo: Mover ventana al espacio de trabajo 8" })
hl.bind("ALT + 9", hl.dsp.focus({ workspace = 9 }), { description = "Espacios de trabajo: Cambiar al espacio de trabajo 9" })
hl.bind("ALT + SHIFT + 9", hl.dsp.window.move({ workspace = 9 }), { description = "Espacios de trabajo: Mover ventana al espacio de trabajo 9" })
hl.bind("ALT + 0", hl.dsp.focus({ workspace = 10 }), { description = "Espacios de trabajo: Cambiar al espacio de trabajo 10" })
hl.bind("ALT + SHIFT + 0", hl.dsp.window.move({ workspace = 10 }), { description = "Espacios de trabajo: Mover ventana al espacio de trabajo 10" })
-- [Lanzadores]
hl.bind("ALT + T", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/theme-picker.sh"), { description = "Lanzadores: Selector de estilos (BWM)" })
if active_skin == "retro" then hl.bind("ALT + R", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/omarchy-shims/omarchy-theme-switcher"), { description = "Lanzadores: Galería 3D de temas Retro (Omarchy)" }) end
if active_skin == "plasma" then hl.bind("ALT + R", hl.dsp.exec_cmd("/usr/bin/qs -c ii ipc call plasmaGlobalThemePicker toggle"), { description = "Lanzadores: Selector de tema global de KDE Plasma (Plasm)" }) end
-- [Ventanas]
hl.bind((is_plasma and "CTRL + left" or "SUPER + left"), hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/quick-tile.py left"), { description = "Ventanas: Ajustar ventana a la izquierda (Quick Tile Left)" })
hl.bind((is_plasma and "CTRL + right" or "SUPER + right"), hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/quick-tile.py right"), { description = "Ventanas: Ajustar ventana a la derecha (Quick Tile Right)" })
hl.bind((is_plasma and "CTRL + up" or "SUPER + up"), hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/quick-tile.py top"), { description = "Ventanas: Maximizar ventana (Quick Tile Top)" })
hl.bind((is_plasma and "CTRL + down" or "SUPER + down"), hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/quick-tile.py bottom"), { description = "Ventanas: Restaurar / Ajustar abajo (Quick Tile Bottom)" })
hl.bind((is_plasma and "CTRL + ALT + left" or "SUPER + ALT + left"), hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/quick-tile.py top-left"), { description = "Ventanas: Ajustar esquina superior izquierda (Quick Tile)" })
hl.bind((is_plasma and "CTRL + ALT + right" or "SUPER + ALT + right"), hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/quick-tile.py top-right"), { description = "Ventanas: Ajustar esquina superior derecha (Quick Tile)" })
hl.bind((is_plasma and "CTRL + ALT + down" or "SUPER + ALT + down"), hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/quick-tile.py bottom-right"), { description = "Ventanas: Ajustar esquina inferior derecha (Quick Tile)" })
hl.bind((is_plasma and "CTRL + ALT + up" or "SUPER + ALT + up"), hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/quick-tile.py bottom-left"), { description = "Ventanas: Ajustar esquina inferior izquierda (Quick Tile)" })
-- [Lanzadores]
hl.bind("SUPER + V", hl.dsp.exec_cmd("omarchy-shell clipboard toggle"), { description = "Lanzadores: Historial del portapapeles" })
if active_skin ~= "plasma" then hl.bind("SUPER + period", hl.dsp.exec_cmd("omarchy-shell emojis toggle"), { description = "Lanzadores: Selector de emojis" }) end
hl.bind("SUPER + SPACE", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/app-launcher.sh apps"), { description = "Lanzadores: Aplicaciones (cuadrícula Apps de Omarchy en Retro)" })
-- [Ventanas]
hl.bind("SUPER + M", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/omarchy-shims/omarchy-hyprland-window-minimize"), { description = "Ventanas: Minimizar al dock (Omarchy, en workspaces sin mosaico)" })
-- [Lanzadores]
if active_skin == "default" or active_skin == "retro" then hl.bind("ALT + SPACE", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/app-launcher.sh apps"), { description = "Lanzadores: Aplicaciones (Apps de Omarchy en Retro)" }) end
-- [General]
if active_skin == "default" then hl.bind("SUPER + G", hl.dsp.exec_cmd("quickshell -c ii ipc call overlay toggle"), { description = "General: Overlay de widgets (end-4)" }) end
if active_skin == "default" then hl.bind("CTRL + SUPER + T", hl.dsp.exec_cmd("quickshell -c ii ipc call wallpaperSelector toggle"), { description = "General: Cambiar fondo (end-4)" }) end
if active_skin == "default" then hl.bind("CTRL + SUPER + ALT + T", hl.dsp.exec_cmd("quickshell -c ii ipc call wallpaperSelector random"), { description = "General: Fondo aleatorio de la carpeta (end-4)" }) end
-- [Lanzadores]
if active_skin == "plasma" then hl.bind("ALT + F1", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/app-launcher.sh"), { description = "Lanzadores: Lanzador de aplicaciones (Kickoff de Plasm)" }) end
-- [Ventanas]
if active_skin == "plasma" then hl.bind("ALT + RETURN", hl.dsp.exec_cmd("python3 /home/sasel/.config/hypr/skins/plasma/scripts/kwin-window.py alt-enter"), { description = "Ventanas: Maximizar o restaurar (KDE; en juegos, pantalla completa)" }) end
if active_skin == "plasma" then hl.bind("SUPER + Prior", hl.dsp.exec_cmd("python3 /home/sasel/.config/hypr/skins/plasma/scripts/kwin-window.py maximize --mode full"), { description = "Ventanas: Maximizar ventana (KDE: Meta+RePág)" }) end
if active_skin == "plasma" then hl.bind("SUPER + Next", hl.dsp.exec_cmd("python3 /home/sasel/.config/hypr/skins/plasma/scripts/kwin-window.py minimize"), { description = "Ventanas: Minimizar ventana (KDE: Meta+AvPág)" }) end
if active_skin == "plasma" then hl.bind("SUPER + D", hl.dsp.exec_cmd("python3 /home/sasel/.config/hypr/skins/plasma/scripts/kwin-window.py show-desktop"), { description = "Ventanas: Echar un vistazo al escritorio (KDE: Meta+D)" }) end
if active_skin == "plasma" then hl.bind("ALT + F4", hl.dsp.window.close(), { description = "Ventanas: Cerrar ventana (KDE: Alt+F4)" }) end
if active_skin == "plasma" then hl.bind("ALT + F3", hl.dsp.exec_cmd("python3 /home/sasel/.config/hypr/skins/plasma/scripts/kwin-window.py menu"), { description = "Ventanas: Menú de la ventana (KDE: Alt+F3)" }) end
if active_skin == "plasma" then hl.bind("SUPER + T", hl.dsp.exec_cmd("/home/sasel/.config/hypr/skins/plasma/scripts/kwin-tiles.py open"), { description = "Ventanas: Editor de mosaico (Plasm)" }) end
-- [Lanzadores]
if active_skin == "plasma" then hl.bind("ALT + SPACE", hl.dsp.exec_cmd("/home/sasel/.config/hypr/skins/plasma/scripts/krunner.sh"), { description = "Lanzadores: KRunner (Plasm)" }) end
if active_skin == "plasma" then hl.bind("SUPER + period", hl.dsp.exec_cmd("/home/sasel/.config/hypr/skins/plasma/scripts/desktop-actions.py emoji"), { description = "Lanzadores: Selector de emojis de Plasma" }) end
-- [Accesibilidad]
if active_skin == "plasma" then hl.bind("SUPER + equal", hl.dsp.exec_cmd("/home/sasel/.config/hypr/skins/plasma/scripts/desktop-actions.py zoom in"), { description = "Accesibilidad: Ampliar pantalla" }) end
if active_skin == "plasma" then hl.bind("SUPER + minus", hl.dsp.exec_cmd("/home/sasel/.config/hypr/skins/plasma/scripts/desktop-actions.py zoom out"), { description = "Accesibilidad: Reducir ampliación de pantalla" }) end
if active_skin == "plasma" then hl.bind("SUPER + 0", hl.dsp.exec_cmd("/home/sasel/.config/hypr/skins/plasma/scripts/desktop-actions.py zoom reset"), { description = "Accesibilidad: Restablecer ampliación de pantalla" }) end
if active_skin == "plasma" then hl.bind("SUPER + plus", hl.dsp.exec_cmd("/home/sasel/.config/hypr/skins/plasma/scripts/desktop-actions.py zoom in"), { description = "Accesibilidad: Ampliar pantalla" }) end
if active_skin == "plasma" then hl.bind("SUPER + SHIFT + equal", hl.dsp.exec_cmd("/home/sasel/.config/hypr/skins/plasma/scripts/desktop-actions.py zoom in"), { description = "Accesibilidad: Ampliar pantalla" }) end
if active_skin == "plasma" then hl.bind("SUPER + SHIFT + 0", hl.dsp.exec_cmd("/home/sasel/.config/hypr/skins/plasma/scripts/desktop-actions.py zoom in"), { description = "Accesibilidad: Ampliar pantalla" }) end
if active_skin == "plasma" then hl.bind("SUPER + KP_Add", hl.dsp.exec_cmd("/home/sasel/.config/hypr/skins/plasma/scripts/desktop-actions.py zoom in"), { description = "Accesibilidad: Ampliar pantalla" }) end
if active_skin == "plasma" then hl.bind("SUPER + KP_Subtract", hl.dsp.exec_cmd("/home/sasel/.config/hypr/skins/plasma/scripts/desktop-actions.py zoom out"), { description = "Accesibilidad: Reducir ampliación de pantalla" }) end
-- [Ventanas]
if active_skin == "plasma" then hl.bind("SUPER + W", hl.dsp.exec_cmd("/home/sasel/.config/hypr/skins/plasma/scripts/desktop-actions.py overview"), { description = "Ventanas: Vista general de Plasma (Plasm)" }) end
if active_skin == "plasma" then hl.bind("SUPER + G", hl.dsp.exec_cmd("/home/sasel/.config/hypr/skins/plasma/scripts/desktop-actions.py grid"), { description = "Ventanas: Rejilla de escritorios de Plasma (Plasm)" }) end
if active_skin == "plasma" then hl.bind("CTRL + F9", hl.dsp.exec_cmd("/home/sasel/.config/hypr/skins/plasma/scripts/desktop-actions.py windowview"), { description = "Ventanas: Ventanas expuestas del escritorio actual (Plasm)" }) end
if active_skin == "plasma" then hl.bind("CTRL + F10", hl.dsp.exec_cmd("/home/sasel/.config/hypr/skins/plasma/scripts/desktop-actions.py windowview-all"), { description = "Ventanas: Ventanas expuestas de todos los escritorios (Plasm)" }) end

-- BWMenu: Ctrl + Super (Win) + Alt al soltar en cualquier orden, independiente de Quickshell
hl.bind("CTRL + SUPER + ALT + Control_L", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/bwm menu --open"), { release = true, description = "General: BWMenu (Ctrl+Super+Alt)" })
hl.bind("CTRL + SUPER + ALT + Control_R", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/bwm menu --open"), { release = true, description = "General: BWMenu (Ctrl+Super+Alt)" })
hl.bind("CTRL + SUPER + ALT + Super_L", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/bwm menu --open"), { release = true, description = "General: BWMenu (Ctrl+Super+Alt)" })
hl.bind("CTRL + SUPER + ALT + Super_R", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/bwm menu --open"), { release = true, description = "General: BWMenu (Ctrl+Super+Alt)" })
hl.bind("CTRL + SUPER + ALT + Alt_L", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/bwm menu --open"), { release = true, description = "General: BWMenu (Ctrl+Super+Alt)" })
hl.bind("CTRL + SUPER + ALT + Alt_R", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/bwm menu --open"), { release = true, description = "General: BWMenu (Ctrl+Super+Alt)" })

-- Helper binds: allow Super+Alt for corner snaps in Plasma as well
if is_plasma then
    hl.bind("SUPER + ALT + left", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/quick-tile.py top-left"), { description = "Ventanas: Ajustar esquina superior izquierda (Quick Tile)" })
    hl.bind("SUPER + ALT + right", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/quick-tile.py top-right"), { description = "Ventanas: Ajustar esquina superior derecha (Quick Tile)" })
    hl.bind("SUPER + ALT + down", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/quick-tile.py bottom-right"), { description = "Ventanas: Ajustar esquina inferior derecha (Quick Tile)" })
    hl.bind("SUPER + ALT + up", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/quick-tile.py bottom-left"), { description = "Ventanas: Ajustar esquina inferior izquierda (Quick Tile)" })
end

-- Alt+Tab Helper Releases
hl.bind("ALT + SHIFT + TAB", hl.dsp.exec_cmd("quickshell -c ii ipc call altTab prev"), { repeating = true })
hl.bind("Alt_L", hl.dsp.exec_cmd("quickshell -c ii ipc call altTab release"), { release = true })
hl.bind("Alt_R", hl.dsp.exec_cmd("quickshell -c ii ipc call altTab release"), { release = true })
hl.bind("ALT + Alt_L", hl.dsp.exec_cmd("quickshell -c ii ipc call altTab release"), { release = true })
hl.bind("ALT + Alt_R", hl.dsp.exec_cmd("quickshell -c ii ipc call altTab release"), { release = true })
hl.bind("ALT + Escape", hl.dsp.exec_cmd("quickshell -c ii ipc call altTab cancel"))
hl.bind("ALT + grave", hl.dsp.exec_cmd("quickshell -c ii ipc call altTab nextApp"), { description = "Ventanas: Alternar entre ventanas de la misma aplicación (Alt+`)", repeating = true })
hl.bind("ALT + SHIFT + grave", hl.dsp.exec_cmd("quickshell -c ii ipc call altTab prevApp"), { repeating = true })

-- Alt+Tab active submap: omits ALT+mouse binds so clicks/wheel reach the switcher while holding Alt
hl.define_submap("bwm-alttab", function()
    local function release_alttab()
        hl.dispatch(hl.dsp.submap("reset"))
        hl.dispatch(hl.dsp.exec_cmd("quickshell -c ii ipc call altTab release"))
    end
    hl.bind("ALT + TAB", hl.dsp.exec_cmd("quickshell -c ii ipc call altTab next"), { repeating = true })
    hl.bind("ALT + SHIFT + TAB", hl.dsp.exec_cmd("quickshell -c ii ipc call altTab prev"), { repeating = true })
    hl.bind("ALT + grave", hl.dsp.exec_cmd("quickshell -c ii ipc call altTab nextApp"), { repeating = true })
    hl.bind("ALT + SHIFT + grave", hl.dsp.exec_cmd("quickshell -c ii ipc call altTab prevApp"), { repeating = true })
    hl.bind("ALT + Escape", function()
        hl.dispatch(hl.dsp.submap("reset"))
        hl.dispatch(hl.dsp.exec_cmd("quickshell -c ii ipc call altTab cancel"))
    end)
    hl.bind("Alt_L", release_alttab, { release = true })
    hl.bind("Alt_R", release_alttab, { release = true })
    hl.bind("ALT + Alt_L", release_alttab, { release = true })
    hl.bind("ALT + Alt_R", release_alttab, { release = true })
end)

hl.bind("SUPER + BACKSPACE", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/window-transparency.sh toggle-window"), { description = "Ventanas: Alternar transparencia de la ventana activa (Omarchy)" })

-- Mouse Window Gestures
hl.bind("ALT + mouse:272", hl.dsp.window.drag(), { mouse = true, description = "Ventanas: Arrastrar ventana flotante" })
hl.bind("ALT + mouse:273", hl.dsp.window.resize(), { mouse = true, description = "Ventanas: Redimensionar ventana flotante" })
hl.bind("ALT + mouse_down", hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/cycle-workspace.py next"), { description = "Espacios de trabajo: Espacio de trabajo siguiente" })
hl.bind("ALT + mouse_up",   hl.dsp.exec_cmd("/home/sasel/.config/hypr/scripts/cycle-workspace.py prev"), { description = "Espacios de trabajo: Espacio de trabajo anterior" })

return {}
