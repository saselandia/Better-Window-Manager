#!/usr/bin/env python3
"""GTK de Breeze: formato GTK original y colores de kde-gtk-config, sin política Adwaita."""
from __future__ import annotations
import importlib.util
import fcntl
import os
from pathlib import Path
import subprocess
import sys

SCRIPTS = Path(__file__).resolve().parents[3] / 'scripts'
spec = importlib.util.spec_from_file_location('bwm_common_gtk_theme', SCRIPTS / 'gtk-theme.py')
common = importlib.util.module_from_spec(spec);spec.loader.exec_module(common)
NAMES = ('BWM-Plasma-1', 'BWM-Plasma-2')
MANAGED = (*common.NAMES, *NAMES, 'Breeze', 'Breeze-Dark')
STATE = Path(os.environ.get('XDG_STATE_HOME', Path.home() / '.local/state')) / 'bwm/plasma'


def native_base():
    roots = [Path(os.environ.get('XDG_DATA_HOME', Path.home() / '.local/share')) / 'themes',
             Path.home() / '.themes', *[Path(p) / 'themes' for p in os.environ.get('XDG_DATA_DIRS', '/usr/local/share:/usr/share').split(':') if p]]
    return next((root / 'Breeze' for root in roots if (root / 'Breeze/gtk-3.0/gtk.css').is_file()), None)


def apply(argv):
    if argv[:1] == ['set'] and len(argv) == 2 and argv[1] in ('light', 'dark'):
        variant = argv[1]
    elif argv == ['reload'] or not argv:
        variant = common.current_variant()
    else:
        raise ValueError('Uso: gtk-theme.py set light|dark | reload')
    current = common.gsetting('gtk-theme')
    if current and current not in MANAGED:
        # A GTK theme selected explicitly through native preferences remains authoritative.
        return {'status': 'user-theme', 'theme': current}
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / 'gtk-theme.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return apply_owned(argv, variant)


def apply_owned(argv, variant):
    current = common.gsetting('gtk-theme')
    if current and current not in MANAGED:
        return {'status': 'user-theme', 'theme': current}
    base = native_base()
    if base is None:
        raise FileNotFoundError('Falta Breeze GTK (breeze-gtk). No se sustituye por Adwaita.')
    helper = Path.home() / '.local/share/bwm/bin/bwm-gtk-colors'
    css = subprocess.run([str(helper)], check=True, capture_output=True, text=True, timeout=10).stdout
    if not css.startswith('@define-color ') or len(css) > 65536:
        raise ValueError('El auxiliar no devolvió colores GTK nativos válidos')
    target = STATE / 'gtk-colors.css'
    changed = not target.is_file() or target.read_text() != css
    if changed:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(css)
    if changed or argv == ['reload'] or current not in NAMES or variant != common.current_variant():
        common.switch(variant, base=base, colors=target, names=NAMES)
    return {'status': 'native', 'base': str(base), 'theme': common.gsetting('gtk-theme')}


if __name__ == '__main__':
    try:
        apply(sys.argv[1:])
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f'BWM GTK Plasma: {error}', file=sys.stderr);raise SystemExit(1)
