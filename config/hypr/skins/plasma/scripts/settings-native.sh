#!/usr/bin/env bash
# Native KDE System Settings launcher with locally installed BWM KCMs.
set -euo pipefail
bwm_lang_cli="$(dirname -- "${BASH_SOURCE[0]}")/../../../scripts/bwm-language.py"
if bwm_lang="$(python3 "$bwm_lang_cli" preference)" && [[ "$bwm_lang" != auto ]]; then
    export LANGUAGE="$bwm_lang"
fi
bwm_settings_prefix="${XDG_DATA_HOME:-$HOME/.local/share}/bwm/systemsettings"
export QT_PLUGIN_PATH="$bwm_settings_prefix/lib/qt6/plugins${QT_PLUGIN_PATH:+:$QT_PLUGIN_PATH}"
# Supported KAuthorized/Kiosk restrictions, scoped to this host process. No plugin deletion.
bwm_settings_profile="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../settings-profile" && pwd)"
bwm_kdedefaults="${XDG_CONFIG_HOME:-$HOME/.config}/kdedefaults"
bwm_cfg_dirs="${XDG_CONFIG_DIRS:-/etc/xdg}"
if [[ -d "$bwm_kdedefaults" && ":$bwm_cfg_dirs:" != *":$bwm_kdedefaults:"* ]]; then
    bwm_cfg_dirs="$bwm_kdedefaults:$bwm_cfg_dirs"
fi
export XDG_CONFIG_DIRS="$bwm_settings_profile:$bwm_cfg_dirs"
# Protect against stale/login-shell environments (e.g. Gentoo /etc/env.d/98qt6ct
# setting QT_QPA_PLATFORMTHEME=qt5ct) without overriding offscreen test runs.
if [[ "${QT_QPA_PLATFORM:-}" != "offscreen" ]]; then
    if [[ -z "${QT_QPA_PLATFORMTHEME:-}" || "${QT_QPA_PLATFORMTHEME:-}" == "qt5ct" || "${QT_QPA_PLATFORMTHEME:-}" == "qt6ct" ]]; then
        if [[ -f /usr/lib64/qt6/plugins/platformthemes/KDEPlasmaPlatformTheme6.so || -f /usr/lib/qt6/plugins/platformthemes/KDEPlasmaPlatformTheme6.so ]]; then
            export QT_QPA_PLATFORMTHEME=kde
        fi
    fi
    bwm_style_root="${XDG_DATA_HOME:-$HOME/.local/share}/bwm/plugins"
    if [[ -f "$bwm_style_root/generic/libbwmstylesync.so" ]]; then
        if [[ ":${QT_PLUGIN_PATH:-}:" != *":$bwm_style_root:"* ]]; then
            export QT_PLUGIN_PATH="${QT_PLUGIN_PATH:+$QT_PLUGIN_PATH:}$bwm_style_root"
        fi
        if [[ ",${QT_QPA_GENERIC_PLUGINS:-}," != *",bwmstylesync,"* ]]; then
            export QT_QPA_GENERIC_PLUGINS="${QT_QPA_GENERIC_PLUGINS:+$QT_QPA_GENERIC_PLUGINS,}bwmstylesync"
        fi
    fi
fi
# Opening a shared alias always selects its functional BWM or KDE replacement.
case "${1:-}" in
    effects|kcm_kwin_effects|kcm_kwin_effects_x11|kcm_animations|kcm_animations_x11) shift; set -- kcm_bwm_effects "$@" ;;
    windowbehavior|windows|kcm_kwinoptions) shift; set -- kcm_bwm_windows "$@" ;;
    display|screens|kcm_kscreen) shift; set -- kcm_bwm_screens "$@" ;;
    workspaces|kcm_kwin_virtualdesktops) shift; set -- kcm_bwm_workspaces "$@" ;;
    keybinds|shortcuts) shift; set -- kcm_bwm_shortcuts "$@" ;;
    globalshortcuts) shift; set -- kcm_keys "$@" ;;
    cursor|cursors|kcm_bwm_cursor) shift; set -- kcm_cursortheme "$@" ;;
    mouse|touchpad|input|kcm_mouse|kcm_touchpad) shift; set -- kcm_bwm_input "$@" ;;
    idle|energy|power|kcm_powerdevilprofilesconfig) shift; set -- kcm_bwm_energy "$@" ;;
    nightlight|kcm_nightcolor|kcm_nightlight) shift; set -- kcm_bwm_nightlight "$@" ;;
    defaultapps|apps|kcm_componentchooser) shift; set -- kcm_bwm_apps "$@" ;;
    autostart|startup|kcm_autostart) shift; set -- kcm_bwm_startup "$@" ;;
    sound|audio) shift; set -- kcm_pulseaudio "$@" ;;
    network|wifi) shift; set -- kcm_networkmanagement "$@" ;;
    globaltheme|themes) shift; set -- kcm_lookandfeel "$@" ;;
    colors) shift; set -- kcm_colors "$@" ;;
    plasmastyle) shift; set -- kcm_desktoptheme "$@" ;;
    decorations) shift; set -- kcm_kwindecoration "$@" ;;
    icons) shift; set -- kcm_icons "$@" ;;
    appstyle) shift; set -- kcm_style "$@" ;;
    fonts) shift; set -- kcm_fonts "$@" ;;
    wallpaper|background|kcm_wallpaper) shift; set -- kcm_wallpaper "$@" ;;
    behavior|interface) shift; set -- kcm_workspace "$@" ;;
esac
exec "${BWM_SYSTEMSETTINGS_BIN:-systemsettings}" "$@"
