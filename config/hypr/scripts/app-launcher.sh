#!/usr/bin/env bash
# ==============================================================================
# Script: app-launcher.sh
# Descripción: Lanza el menú de aplicaciones según el estilo activo:
#              - Plasma (KDE): Kickoff nativo (bwm-plasma-host), con respaldo.
#              - Retro (Omarchy): Menú y cuadrícula Apps de Omarchy.
#              - Default (Material You): Overview de Quickshell (Workspaces + Búsqueda).
# ==============================================================================

set -euo pipefail

# Lectura directa (~0.3 ms) sin arrancar Python; respaldo al gestor si falta theme.lua.
CURRENT_THEME=""
THEME_FILE="${XDG_CONFIG_HOME:-$HOME/.config}/hypr/modules/theme.lua"
if [[ -r "$THEME_FILE" ]]; then
    while IFS= read -r line; do
        if [[ "$line" =~ name[[:space:]]*=[[:space:]]*\"([^\"]+)\" ]]; then
            CURRENT_THEME="${BASH_REMATCH[1]}"
            break
        fi
    done < "$THEME_FILE"
fi
if [[ -z "$CURRENT_THEME" ]]; then
    CURRENT_THEME="$(python3 /home/sasel/.config/hypr/scripts/bwm-theme-manager.py get 2>/dev/null || echo "default")"
fi

# app-launcher.sh apps: sólo las aplicaciones (en Retro la cuadrícula «Apps» de Omarchy,
# Alt+Espacio o Super+Espacio); sin argumento, el lanzador/menú de cada estilo (Super)
if [[ "${1:-}" == "apps" && "$CURRENT_THEME" == "retro" ]]; then
    # One shell entry point owns the menu/grid handoff and the optional dock.
    quickshell -c ii ipc call omarchyApps toggle 2>/dev/null \
        || rofi -show drun -theme "$HOME/.config/rofi/omarchy.rasi"
    exit 0
fi

if [[ "$CURRENT_THEME" == "plasma" ]]; then
    HOST_CTL="${XDG_DATA_HOME:-$HOME/.local/share}/bwm/bin/bwm-host-ctl"
    if [[ -x "$HOST_CTL" ]] && "$HOST_CTL" toggle-launcher 2>/dev/null; then
        exit 0
    fi
    pkill -x "rofi" 2>/dev/null || true
    if python3 /home/sasel/.config/hypr/skins/plasma/scripts/plasma-host.py toggle-launcher 2>/dev/null; then
        exit 0
    fi
    quickshell -c ii ipc call plasmaKickoff toggle 2>/dev/null || rofi -show drun -theme "$HOME/.config/rofi/plasma-kickoff.rasi"
elif [[ "$CURRENT_THEME" == "retro" ]]; then
    quickshell -c ii ipc call omarchyMenu toggle 2>/dev/null \
        || rofi -show drun -theme "$HOME/.config/rofi/omarchy.rasi"
else
    quickshell -c ii ipc call search toggle 2>/dev/null || rofi -show drun
fi
