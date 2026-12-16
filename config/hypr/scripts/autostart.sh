#!/usr/bin/env bash
# ==============================================================================
# Script: autostart.sh
# Descripción: Inicialización segura de servicios y demonios en el arranque
#              de Hyprland (Gentoo / Illogical Impulse).
# ==============================================================================

set -euo pipefail

# Asegurar que las señales (SIGTERM, SIGHUP, etc.) no estén bloqueadas
# Hyprland usa signalfd en su hilo principal, lo que bloquea SIGTERM en procesos hijos.
if [ -z "${_SIG_UNMASKED:-}" ]; then
    export _SIG_UNMASKED=1
    exec python3 -c "import os, signal, sys; signal.pthread_sigmask(signal.SIG_SETMASK, []); os.execvp(sys.argv[1], sys.argv[1:])" "$0" "$@"
fi

# Asegurar entorno y PATH
export PATH="/usr/local/bin:/usr/bin:/bin:$HOME/.local/bin:$PATH"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"

# Evitar ejecuciones simultáneas de autostart.sh
LOCK_FILE="${XDG_RUNTIME_DIR:-/tmp}/hypr-autostart-script.pid"
if [ -f "$LOCK_FILE" ]; then
    OLD_PID="$(cat "$LOCK_FILE" 2>/dev/null || true)"
    if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null && [ "$OLD_PID" != "$$" ]; then
        exit 0
    fi
fi
echo "$$" > "$LOCK_FILE"
trap 'rm -f "$LOCK_FILE"' EXIT INT TERM

# 1. Esperar activamente a que el socket de Wayland esté completamente disponible
COUNT=0
TIMEOUT=100
until [ -n "${WAYLAND_DISPLAY:-}" ] && [ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]; do
    for sock in "$XDG_RUNTIME_DIR"/wayland-[0-9]*; do
        if [ -S "$sock" ]; then
            export WAYLAND_DISPLAY="$(basename "$sock")"
            break
        fi
    done

    if [ -n "${WAYLAND_DISPLAY:-}" ] && [ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]; then
        break
    fi

    sleep 0.1
    COUNT=$((COUNT + 1))
    if [ "$COUNT" -ge "$TIMEOUT" ]; then
        break
    fi
done

export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-1}"
export DISPLAY="${DISPLAY:-:0}"
export XDG_CURRENT_DESKTOP="Hyprland"
export XDG_SESSION_TYPE="wayland"
export XDG_SESSION_DESKTOP="Hyprland"

export QML_IMPORT_PATH="${XDG_DATA_HOME:-$HOME/.local/share}/bwm/qml${QML_IMPORT_PATH:+:$QML_IMPORT_PATH}"

# Actualizar entorno en systemd y dbus (también defaults/menús de KDE y LC_* de plasma-localerc).
if command -v dbus-update-activation-environment >/dev/null 2>&1; then
    dbus-update-activation-environment --systemd WAYLAND_DISPLAY DISPLAY XDG_CURRENT_DESKTOP XDG_SESSION_TYPE XDG_SESSION_DESKTOP QT_QPA_PLATFORMTHEME QT_PLUGIN_PATH QT_QPA_GENERIC_PLUGINS GTK_USE_PORTAL XDG_CONFIG_DIRS XDG_MENU_PREFIX OMARCHY_PATH QML_IMPORT_PATH LC_NUMERIC LC_TIME LC_MONETARY LC_MEASUREMENT LC_COLLATE LC_ADDRESS LC_NAME LC_PAPER LC_TELEPHONE 2>/dev/null || true
fi

# The portal profile affects only xdg-desktop-portal, with preferences from the skin manifest.
python3 "$HOME/.config/hypr/scripts/bwm_portals.py" "$(python3 "$HOME/.config/hypr/scripts/bwm-theme-manager.py" get)" >/dev/null 2>&1 &

# T4: once per Hyprland login, only Breeze. The original KSplash closes when the
# native host is ready (or after a bounded fallback deadline), before normal use.
python3 "$HOME/.config/hypr/skins/plasma/scripts/session-ui.py" splash-start >/dev/null 2>&1 &

# 2. Agente de autenticación Polkit (Gentoo en /usr/libexec o PATH). En Retro no: allí es el de
#    Omarchy dentro de Quickshell (modules/ii/omarchyPolkit) y polkit sólo admite un agente.
python3 "$HOME/.config/hypr/scripts/bwm_polkit.py" "$(python3 "$HOME/.config/hypr/scripts/bwm-theme-manager.py" get)" || echo "BWM: no se pudo iniciar el agente polkit" >&2

# 3. Demonio de wallpapers (swww)
# swww cambió de nombre a awww (mismo uso y opciones): vale cualquiera de los dos
WALL_BIN="$(command -v swww || command -v awww || echo swww)"
WALL_DAEMON="$(basename "$WALL_BIN")-daemon"
if ! pidof "$WALL_DAEMON" >/dev/null 2>&1; then
    "$WALL_DAEMON" >/dev/null 2>&1 &
fi

# 4. Restaurar el wallpaper guardado
(
    COUNT=0
    TIMEOUT=40
    until "$WALL_BIN" query >/dev/null 2>&1 || [ "$COUNT" -ge "$TIMEOUT" ]; do
        sleep 0.1
        COUNT=$((COUNT + 1))
    done

    WALLPAPER=""
    if [ -f "$HOME/.cache/current_wallpaper" ] && [ -s "$HOME/.cache/current_wallpaper" ]; then
        WALLPAPER="$(cat "$HOME/.cache/current_wallpaper")"
    fi

    if [ -z "$WALLPAPER" ] || [ ! -f "$WALLPAPER" ]; then
        if [ -f "$HOME/.config/illogical-impulse/config.json" ] && command -v jq >/dev/null 2>&1; then
            WALLPAPER="$(jq -r '.background.wallpaperPath // empty' "$HOME/.config/illogical-impulse/config.json" 2>/dev/null || true)"
        fi
    fi

    if [ -z "$WALLPAPER" ] || [ ! -f "$WALLPAPER" ]; then
        WALLPAPER="$(find "$HOME/Pictures" -maxdepth 2 -type f \( -iname "*.jpg" -o -iname "*.jpeg" -o -iname "*.png" -o -iname "*.webp" \) 2>/dev/null | head -n 1 || true)"
    fi

    if [ -z "$WALLPAPER" ] || [ ! -f "$WALLPAPER" ]; then
        if [ -f "/usr/share/hypr/wall0.png" ]; then
            WALLPAPER="/usr/share/hypr/wall0.png"
        fi
    fi

    if [ -n "$WALLPAPER" ] && [ -f "$WALLPAPER" ]; then
        echo "$WALLPAPER" > "$HOME/.cache/current_wallpaper"
        # swww-daemon responde antes de tener todos los monitores (más aún al entrar desde
        # SDDM, con la GPU recién liberada por el saludo): reintentar hasta que todos
        # muestren la imagen, o quedan en negro.
        # Un fondo de vídeo: swww muestra su primer fotograma y el vídeo lo reproduce el motor de
        # la skin (bwm-video-wallpaper sync: OWE en Retro, mpvpaper en las demás)
        STILL="$("$HOME/.config/hypr/scripts/bwm-video-wallpaper" still "$WALLPAPER" 2>/dev/null || echo "$WALLPAPER")"
        for _ in $(seq 1 30); do
            "$WALL_BIN" img "$STILL" --transition-type none 2>/dev/null || true
            sleep 0.5
            if "$WALL_BIN" query 2>/dev/null | grep -q . && ! "$WALL_BIN" query 2>/dev/null | grep -q "currently displaying: color"; then
                break
            fi
        done
        "$HOME/.config/hypr/scripts/bwm-video-wallpaper" sync >/dev/null 2>&1 || true
        # Intro del fondo al iniciar sesión, una vez por sesión (Retro, como omarchy-theme-bg-boot-intro)
        setsid -f "$HOME/.config/hypr/scripts/bwm-video-wallpaper" boot-intro >/dev/null 2>&1
    fi
) &

# Llavero (Secret Service) para todas las skins antes de abrir apps: sin él, Claude
# Desktop y otras apps Electron no conservan su sesión (bwm-secrets.py).
python3 "$HOME/.config/hypr/scripts/bwm-secrets.py" setup >/dev/null 2>&1 || true

# Registrar BWMenu también en instalaciones existentes, antes de cargar los lanzadores.
bash "$HOME/.config/hypr/scripts/install-bwmenu-launcher.sh" \
    || echo "BWM: no se pudo registrar BWMenu en el lanzador de aplicaciones" >&2

# 5. Barra y entorno de escritorio Quickshell (End_4 / Illogical Impulse)
if command -v quickshell >/dev/null 2>&1; then
    # Same environment and ii-instance guard as recovery/maintenance. A qs settings
    # window is not evidence that the desktop shell is already running.
    python3 "$HOME/.config/hypr/scripts/bwm_session.py" ensure-shell >/dev/null 2>&1
fi

# 5.0 Bienvenida de BWM (skins y requisitos): en cada inicio de sesión hasta que se desactive
#     desde la propia ventana o con `bwm startup off`
(
    sleep 4
    "$HOME/.config/hypr/scripts/bwm" welcome --startup >/dev/null 2>&1
) &

# 5.1 Gestor de tareas de Retro (btop): existe sólo en Retro, también si se arranca ya en Retro
python3 -c "import sys; sys.path.insert(0, '$HOME/.config/hypr/scripts'); import bwm_omarchy as b; b.apply_task_manager('$(python3 "$HOME/.config/hypr/scripts/bwm-theme-manager.py" get 2>/dev/null)' == 'retro')" 2>/dev/null &

# Monitor del sistema original de KDE: entrada y atajo nativos visibles sólo en Breeze.
python3 "$HOME/.config/hypr/skins/plasma/scripts/system-monitor.py" sync 2>/dev/null

# 6. Centro de notificaciones (swaync), sólo en las skins con "notifications": "swaync" (default).
#    En Retro y Breeze el demonio está dentro de Quickshell (avisos de Omarchy / de Plasma) y sólo
#    uno puede tener org.freedesktop.Notifications. bwm-theme-manager.py lo cierra/arranca al cambiar.
if [[ "$(python3 -c "import sys; sys.path.insert(0, '$HOME/.config/hypr/scripts'); import bwm_skins; print(bwm_skins.notifications('$(python3 "$HOME/.config/hypr/scripts/bwm-theme-manager.py" get 2>/dev/null)'))" 2>/dev/null)" == "swaync" ]] && ! pidof swaync >/dev/null 2>&1; then
    if command -v swaync >/dev/null 2>&1; then
        swaync >/dev/null 2>&1 &
    fi
elif [[ "$(python3 "$HOME/.config/hypr/scripts/bwm-theme-manager.py" get 2>/dev/null)" == "retro" ]]; then
    python3 "$HOME/.config/hypr/skins/retro/scripts/omarchy-notifications.py" start >/dev/null 2>&1 &
fi

# 7. Demonio de portapapeles (cliphist con wl-paste)
if ! pgrep -f '^wl-paste --type text' >/dev/null 2>&1; then
    wl-paste --type text --watch cliphist store >/dev/null 2>&1 &
fi
if ! pgrep -f '^wl-paste --type image' >/dev/null 2>&1; then
    wl-paste --type image --watch cliphist store >/dev/null 2>&1 &
fi

# 8. Aplicaciones de inicio automático del usuario (XDG Autostart / Quickshell Autostart)
if [ -f "$HOME/.config/hypr/scripts/autostart-manager.py" ]; then
    (
        sleep 2
        python3 "$HOME/.config/hypr/scripts/autostart-manager.py" run-all
    ) &
fi

# 9. Preparar Breeze una sola vez al arrancar, aunque la skin inicial sea Retro/default.
# Nunca ejecutar este bloque desde un cambio de skin: plugin load/unload en caliente no es seguro.
(
    sleep 1
    breeze_startup=false
    if [ -f "$HOME/.config/hypr/modules/theme.lua" ] && grep -q 'name = "plasma"' "$HOME/.config/hypr/modules/theme.lua" 2>/dev/null; then
        breeze_startup=true
        # Compile the original KDE files before the plugin's initial configuration reload.
        python3 "$HOME/.config/hypr/skins/plasma/scripts/kde-config-bridge.py" enter
    fi
    # appearance.lua enables bars only in Breeze. Preloading here permits later skin
    # changes without loading a plugin into an already-running desktop transition.
    if [ -f "$HOME/.config/hypr/plugins/breezebars.so" ]; then
        if ! hyprctl plugin list 2>/dev/null | grep -q "Plugin breezebars"; then
            if ! hyprctl plugin load "$HOME/.config/hypr/plugins/breezebars.so"; then
                printf '%s\n' '[BWM] No se pudo cargar breezebars al arrancar; comprueba la versión del plugin. No se reintentará en caliente.' >&2
            fi
        fi
    fi
    # R4 §255: native Plasma desktop provider, only if opted in (native-desktops.py enable).
    # Loaded once here at Hyprland start, never on a skin change; protected against
    # crash loops by its own startup guard. Runs in background (stability window).
    python3 "$HOME/.config/hypr/skins/plasma/scripts/native-desktops.py" startup >/dev/null 2>&1 &
    if "$breeze_startup"; then
        # F10: the plugin reloads configuration once at initialization, using those files.
        # Subsequent changes are debounced by the single F2 bridge.
        python3 "$HOME/.config/hypr/skins/plasma/scripts/kde-config-bridge.py" start
        python3 "$HOME/.config/hypr/skins/plasma/scripts/decorator.py" start
        # T5: atajos globales de KDE (org.kde.kglobalaccel) antes del host, que registra los de sus widgets
        python3 "$HOME/.config/hypr/skins/plasma/scripts/kde-shortcuts.py" start
        python3 "$HOME/.config/hypr/skins/plasma/scripts/kde-screenshot.py" start
        python3 "$HOME/.config/hypr/skins/plasma/scripts/plasma-host.py" start
    fi
) &

# 9b. Vigilante de ventanas: monitor principal de XWayland = el del workspace 1, ventanas fuera
#     de pantalla de vuelta a su monitor y juegos sin bordes del tamaño del monitor a pantalla completa
if ! pgrep -f 'window-guard.py watch' >/dev/null 2>&1; then
    mkdir -p "$HOME/.local/state/bwm"
    python3 "$HOME/.config/hypr/scripts/window-guard.py" watch >>"$HOME/.local/state/bwm/window-guard.log" 2>&1 &
fi

# 9c. Luz nocturna: vuelve a aplicar el estado guardado (hyprsunset o shader, nightlight.py)
python3 "$HOME/.config/hypr/scripts/nightlight.py" --apply >/dev/null 2>&1 &

# 9d. Gestor de archivos de la skin (Dolphin / Nautilus en Retro, si el modo es por skin)
#     y sincronización común de favoritos entre ambos (unión inicial sin borrados + vigilante)
python3 "$HOME/.config/hypr/scripts/bwm-user-dirs.py" >/dev/null 2>&1 || true
python3 "$HOME/.config/hypr/scripts/default-apps.py" apply-skin >/dev/null 2>&1 || true
python3 "$HOME/.config/hypr/scripts/bwm-bookmarks-sync.py" start >/dev/null 2>&1 || true

# 10. Asegurar que las pantallas abran en Workspace 1 (Principal 1080p) y Workspace 10 (Secundario 4K)
(
    sleep 3.5
    # Pantalla secundaria 4K -> Workspace 10
    hyprctl dispatch 'hl.dsp.focus({ monitor = "desc:LG Electronics LG ULTRAFINE 405NTVS2J655" })' 2>/dev/null || hyprctl dispatch 'hl.dsp.focus({ monitor = "DP-1" })' 2>/dev/null || true
    hyprctl dispatch 'hl.dsp.focus({ workspace = 10 })' 2>/dev/null || true

    # Pantalla principal 1080p -> Workspace 1 y enfocar
    hyprctl dispatch 'hl.dsp.focus({ monitor = "desc:HP Inc. HP X24ih 1CR1420TD4" })' 2>/dev/null || hyprctl dispatch 'hl.dsp.focus({ monitor = "DP-2" })' 2>/dev/null || true
    hyprctl dispatch 'hl.dsp.focus({ workspace = 1 })' 2>/dev/null || true
) &


# The Breeze bridge/decorator start in block 9, after loading its plugin (F10).
