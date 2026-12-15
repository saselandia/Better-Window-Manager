#!/usr/bin/env bash
# ==============================================================================
# Script: set-wallpaper.sh
# Descripción: Cambia el wallpaper con swww usando animación 'grow',
#              extrae la paleta Material You con Matugen y recarga Hyprland.
# ==============================================================================

set -euo pipefail

# Validar argumento de imagen
if [ $# -lt 1 ] || [ -z "$1" ]; then
    echo "Error: Debe especificar la ruta a una imagen de fondo." >&2
    echo "Uso: $0 /ruta/al/wallpaper.jpg" >&2
    exit 1
fi

RETRO_REQ_FILE="$HOME/.local/state/bwm/omarchy/theme.req"
retro_req_stale() {
    [[ -n "${BWM_RETRO_REQ:-}" && -f "$RETRO_REQ_FILE" && "$(cat "$RETRO_REQ_FILE" 2>/dev/null)" != "${BWM_RETRO_REQ}" ]]
}

if retro_req_stale; then
    exit 0
fi

WALLPAPER="$(realpath "$1")"

if [ ! -f "$WALLPAPER" ]; then
    echo "Error: El archivo '$WALLPAPER' no existe o no es accesible." >&2
    exit 1
fi

# Breeze nativo: la misma entrada que los selectores y la IPC, sobre Plasma.
CURRENT_THEME="${BWM_TARGET_SKIN:-$(python3 "$HOME/.config/hypr/scripts/bwm-theme-manager.py" get 2>/dev/null || echo default)}"
if [[ "$CURRENT_THEME" == "plasma" ]]; then
    if [[ -n "${BWM_WALLPAPER_SCREEN:-}" ]]; then
        if python3 "$HOME/.config/hypr/skins/plasma/scripts/wallpaper-sync.py" route "$WALLPAPER" --screen "$BWM_WALLPAPER_SCREEN"; then
            exit 0
        fi
    elif python3 "$HOME/.config/hypr/skins/plasma/scripts/wallpaper-sync.py" route "$WALLPAPER"; then
        exit 0
    fi
fi

# Fondos de vídeo (Omarchy 4.5): swww, las paletas y el bloqueo usan su primer fotograma; el vídeo
# lo reproduce el motor de cada skin (bwm-video-wallpaper: OWE en Retro, mpvpaper en las demás)
VIDEO_WALLPAPER="$HOME/.config/hypr/scripts/bwm-video-wallpaper"
STILL="$WALLPAPER"
IS_VIDEO=0
if "$VIDEO_WALLPAPER" is-video "$WALLPAPER"; then
    IS_VIDEO=1
    STILL="$("$VIDEO_WALLPAPER" poster "$WALLPAPER")" || {
        echo "Error: no se pudo sacar el primer fotograma de '$WALLPAPER' (¿falta ffmpeg?)." >&2
        exit 1
    }
fi

# 1–2. Cambiar fondo (la animación es la de cada skin)
# swww cambió de nombre a awww (mismo uso y opciones): vale cualquiera de los dos
WALL_BIN="$(command -v swww || command -v awww || echo swww)"
WALL_DAEMON="$(basename "$WALL_BIN")-daemon"

echo "Aplicando wallpaper: $WALLPAPER"
# default (end-4) y Retro pintan el fondo en el shell, como sus originales (end-4: Background.qml;
# Omarchy: su plugin background con su transición): swww sólo queda debajo, sin animación.
# Nunca bloquear la transición de OmarchyBackground ni la paleta de default esperando a swww
# (un WebP 8K de Omarchy tarda ~1.1 s en swww img para una capa tapada por Quickshell).
if [[ "$CURRENT_THEME" != "plasma" ]]; then
    setsid -f bash -c '
        REQ="$4"
        # El trabajo sigue después de que vuelva el control: si ya se cambió a otra skin
        # (p. ej. Breeze, con su propio fondo nativo), no arranca swww encima de ella.
        skin_changed() {
            [[ -n "$5" ]] && ! grep -q "name = \"$5\"" "$HOME/.config/hypr/modules/theme.lua" 2>/dev/null
        }
        skin_changed && exit 0
        STATE_DIR="$HOME/.local/state/bwm/omarchy"
        REQ_FILE="$STATE_DIR/theme.req"
        mkdir -p "$STATE_DIR"
        if [[ -n "$REQ" && -f "$REQ_FILE" && "$(cat "$REQ_FILE" 2>/dev/null)" != "$REQ" ]]; then
            exit 0
        fi
        exec 9>"$STATE_DIR/swww.lock"
        flock -x 9
        if [[ -n "$REQ" && -f "$REQ_FILE" && "$(cat "$REQ_FILE" 2>/dev/null)" != "$REQ" ]]; then
            exit 0
        fi
        skin_changed && exit 0
        if ! pgrep -x "$1" >/dev/null 2>&1; then
            "$1" >/dev/null 2>&1 &
            for _ in $(seq 1 100); do
                "$2" query >/dev/null 2>&1 && break
                sleep 0.02
            done
        fi
        if [[ -n "$REQ" && -f "$REQ_FILE" && "$(cat "$REQ_FILE" 2>/dev/null)" != "$REQ" ]]; then
            exit 0
        fi
        skin_changed && exit 0
        "$2" img "$3" --transition-type none >/dev/null 2>&1 || true
    ' _ "$WALL_DAEMON" "$WALL_BIN" "$STILL" "${BWM_RETRO_REQ:-}" "$CURRENT_THEME" >/dev/null 2>&1
else
    if ! pgrep -x "$WALL_DAEMON" > /dev/null 2>&1; then
        echo "Iniciando $WALL_DAEMON..."
        setsid -f "$WALL_DAEMON" >/dev/null 2>&1
        TIMEOUT=100
        COUNT=0
        until "$WALL_BIN" query > /dev/null 2>&1 || [ "$COUNT" -ge "$TIMEOUT" ]; do
            sleep 0.02
            COUNT=$((COUNT + 1))
        done
    fi
    if [[ "${BWM_SKIN_SWITCH:-0}" == "1" ]]; then
        "$WALL_BIN" img "$STILL" --transition-type none
    else
        WALL_FPS="$(hyprctl monitors -j 2>/dev/null | python3 -c 'import json,sys; ms=json.load(sys.stdin); hz=max((float(m.get("refreshRate") or 0) for m in ms if not m.get("disabled")), default=60.0); print(max(30, min(240, int(round(hz)))))' 2>/dev/null || echo 60)"
        "$WALL_BIN" img "$STILL" \
            --transition-type grow --transition-pos center --transition-step 90 \
            --transition-duration 0.9 --transition-fps "${WALL_FPS:-60}"
    fi
fi

# Retro: el fondo de Omarchy sigue ~/.local/state/omarchy/current/background y se le pide la
# transición por IPC, como omarchy-theme-bg-set
if [[ "$CURRENT_THEME" == "retro" && "${BWM_RETRO_BG_SENT:-0}" != "1" ]]; then
    if retro_req_stale; then
        exit 0
    fi
    OMARCHY_BG_LINK="$HOME/.local/state/omarchy/current/background"
    mkdir -p "$(dirname "$OMARCHY_BG_LINK")"
    PREVIOUS_BG="$(readlink -f "$OMARCHY_BG_LINK" 2>/dev/null || true)"
    # Con OWE el enlace apunta al vídeo (owed lo reproduce y el fondo del shell se suspende);
    # sin OWE, a su primer fotograma
    SHELL_BG="$STILL"
    if [[ "$IS_VIDEO" == "1" && -x "${XDG_DATA_HOME:-$HOME/.local/share}/bwm/owe/bin/owed" ]]; then
        SHELL_BG="$WALLPAPER"
    fi
    # Sin el plugin WebP de Qt (dev-qt/qtimageformats) el shell no abre los .webp de los temas:
    # se le da una copia JPG en caché
    QT_WEBP=0
    for qt_plugins in /usr/lib64/qt6/plugins /usr/lib/qt6/plugins /usr/lib/x86_64-linux-gnu/qt6/plugins; do
        [[ -e "$qt_plugins/imageformats/libqwebp.so" ]] && QT_WEBP=1
    done
    if [[ "${SHELL_BG,,}" == *.webp && "$QT_WEBP" == "0" ]] && command -v magick >/dev/null 2>&1; then
        WEBP_CACHE="$HOME/.cache/bwm/omarchy-background"
        mkdir -p "$WEBP_CACHE"
        WEBP_SRC="$SHELL_BG"
        SHELL_BG="$WEBP_CACHE/$(printf '%s' "$WEBP_SRC" | md5sum | cut -d' ' -f1).jpg"
        if [[ ! -s "$SHELL_BG" || "$WEBP_SRC" -nt "$SHELL_BG" ]]; then
            magick "$WEBP_SRC" -quality 92 "$SHELL_BG.tmp.jpg" && mv "$SHELL_BG.tmp.jpg" "$SHELL_BG" || SHELL_BG="$WEBP_SRC"
        fi
    fi
    if retro_req_stale; then
        exit 0
    fi
    ln -sfn "$SHELL_BG" "$OMARCHY_BG_LINK"
    # Intro del fondo (Omarchy 4.5), si tiene y están activadas: sustituye a la transición. Corre
    # aparte para que los colores de las apps cambien mientras se ve, como en Omarchy
    INTRO=""
    if [[ "${BWM_SKIN_SWITCH:-0}" != "1" && "$IS_VIDEO" == "0" && -x "${XDG_DATA_HOME:-$HOME/.local/share}/bwm/owe/bin/owed" ]]; then
        INTRO="$("$VIDEO_WALLPAPER" intro-for "$WALLPAPER" 2>/dev/null || true)"
    fi
    if [[ "${BWM_SKIN_SWITCH:-0}" == "1" ]]; then
        quickshell -c ii ipc call background setInstant "$SHELL_BG" >/dev/null 2>&1 || true
    elif [[ -n "$INTRO" ]]; then
        setsid -f "$VIDEO_WALLPAPER" intro "$INTRO" "$SHELL_BG" >/dev/null 2>&1
    else
        quickshell -c ii ipc call background transition "$PREVIOUS_BG" "$SHELL_BG" >/dev/null 2>&1 || true
    fi
fi

if retro_req_stale; then
    exit 0
fi

# Motor de vídeo de la skin activa, o ninguno con una imagen
if [[ "$IS_VIDEO" == "1" ]]; then
    "$VIDEO_WALLPAPER" play "$WALLPAPER" || true
elif [[ -z "${INTRO:-}" ]] && pgrep -x 'mpvpaper|owed|owe-video' >/dev/null 2>&1; then
    "$VIDEO_WALLPAPER" stop || true
fi

# Publicación común con el camino Plasma → BWM (sin recolorear).
if retro_req_stale; then
    exit 0
fi
python3 "$HOME/.config/hypr/scripts/bwm_wallpaper.py" "$WALLPAPER" "$STILL" "$CURRENT_THEME"

# 3. Generar la paleta de colores según el estilo (o el motor declarado en skin.json)
SKIN_PALETTE="$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import bwm_skins; print(bwm_skins.skin(sys.argv[2]).get("palette", ""))' "$HOME/.config/hypr/scripts" "$CURRENT_THEME" 2>/dev/null || true)"
if [[ "$CURRENT_THEME" == "plasma" || "$SKIN_PALETTE" == "breeze" ]]; then
    echo "Estilo Plasm activo: los colores son los del esquema de Plasma (sin Matugen); el fondo no los cambia."
    python3 /home/sasel/.config/hypr/scripts/bwm-theme-manager.py apply-plasma-colors 2>/dev/null || true
elif [[ "$CURRENT_THEME" == "retro" || "$SKIN_PALETTE" == "omarchy" ]]; then
    if [[ "${BWM_SKIP_RETRO_PALETTE:-0}" == "1" ]]; then
        if retro_req_stale; then
            exit 0
        fi
        # apply_retro_static_theme aplica la paleta y recarga Hyprland/Quickshell en su mismo proceso.
        python3 ~/.config/hypr/scripts/bwm_firefox.py update >/dev/null 2>&1 &
        ~/.config/hypr/scripts/sync-nautilus.sh >/dev/null 2>&1 &
        exit 0
    fi
    # Sin matugen: bwm_omarchy.py genera desde el fondo una paleta estilo Omarchy y rellena
    # con ella todas las plantillas de apps (más la capa TUI y el tema Spicetify de Retro)
    echo "Sincronizando paleta Omarchy del wallpaper para todas las apps..."
    python3 /home/sasel/.config/hypr/scripts/bwm-theme-manager.py apply-wallpaper-colors "$WALLPAPER" 2>/dev/null || true
else
    echo "Extrayendo colores del wallpaper..."
    bash "$HOME/.config/quickshell/ii/scripts/colors/switchwall.sh" --colors-only --image "$STILL"
    # default (end-4) already published the shell palette and queued its app hooks.
    if [[ "${BWM_SKIN_SWITCH:-0}" != "1" ]]; then
        python3 "$HOME/.config/hypr/scripts/bwm_boot.py" render >/dev/null 2>&1 &
    fi
    exit 0
fi

# El gestor hace una sola recarga después de generar la paleta y ajustar las ventanas.
# Sus hooks heredan esta política aunque terminen en segundo plano.
if [[ "${BWM_SKIN_SWITCH:-0}" == "1" ]]; then
    exit 0
fi

# 3.1 Forzar recarga de colores en Quickshell (barra y widgets)
quickshell -c ii ipc call theme reload 2>/dev/null || true
quickshell -c ii ipc call retro reload 2>/dev/null || true

# 4. Actualizar colores en Firefox en caliente sin reiniciar
python3 ~/.config/hypr/scripts/bwm_firefox.py update 2>/dev/null || true

# 5. Sincronizar Nautilus / GNOME en caliente
~/.config/hypr/scripts/sync-nautilus.sh 2>/dev/null || true

# 6. Tema de arranque / inicio de sesión con los colores nuevos (lo instala el servicio
#    root de install-boot-theme.sh --auto, si está activado)
python3 ~/.config/hypr/scripts/bwm_boot.py render >/dev/null 2>&1 &

# 7. Recargar Hyprland para aplicar la nueva paleta en caliente
echo "Recargando configuración de Hyprland..."
hyprctl reload

echo "¡Fondo y tema Material You actualizados con éxito!"
