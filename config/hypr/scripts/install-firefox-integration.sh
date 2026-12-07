#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Run explicitly as root. No sudo inside this script; refuses other AutoConfig installations.
set -euo pipefail
APP_DIR="${1:-/opt/firefox}"
ASSETS="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../firefox" && pwd)"
[[ "$EUID" == 0 ]] || { echo 'Ejecuta este instalador con sudo.' >&2; exit 1; }
[[ -f "$APP_DIR/application.ini" && -d "$APP_DIR/defaults/pref" ]] || { echo 'Directorio de Firefox no válido.' >&2; exit 1; }
for pref in "$APP_DIR"/defaults/pref/*.js; do
    [[ "$(basename -- "$pref")" == bwm-autoconfig.js ]] && continue
    if grep -Eq 'general\.config\.(filename|sandbox_enabled)' "$pref"; then
        echo "Ya hay otra integración AutoConfig: $pref. No se ha modificado." >&2
        exit 1
    fi
done
for name in bwm-firefox.cfg bwm-autoconfig.js; do
    target="$APP_DIR/$name"
    [[ "$name" != bwm-autoconfig.js ]] || target="$APP_DIR/defaults/pref/$name"
    if [[ -e "$target" ]] && ! cmp -s "$ASSETS/$name" "$target"; then
        echo "El archivo ya existe y es distinto: $target. No se ha modificado." >&2
        exit 1
    fi
done
for name in bwm-firefox.cfg bwm-autoconfig.js; do
    target="$APP_DIR/$name"
    [[ "$name" != bwm-autoconfig.js ]] || target="$APP_DIR/defaults/pref/$name"
    install -m 0644 "$ASSETS/$name" "$target.bwm-new"
    mv -f -- "$target.bwm-new" "$target"
done
echo 'Integración de Firefox instalada. Se cargará al volver a abrir Firefox.'
