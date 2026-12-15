#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Publish Firefox appearance without restarting it; policy belongs to each skin manifest."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import sys

HOME = Path.home()
CONFIG = HOME / '.config'
STATE = HOME / '.local/state/bwm/firefox/theme.json'
WAL_COLORS = HOME / '.cache/wal/colors.json'
ASSETS = Path(__file__).resolve().parents[2] / 'firefox'
PYWALFOX = HOME / '.local/share/pywalfox-venv/bin/pywalfox'


def _mix_hex(base: str, accent: str, ratio: float) -> str:
    b = base.strip().lstrip('#')
    a = accent.strip().lstrip('#')
    if len(b) != 6 or len(a) != 6:
        return base
    try:
        br, bg, bb = (int(b[i:i + 2], 16) for i in (0, 2, 4))
        ar, ag, ab = (int(a[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return base
    r = round(br * (1.0 - ratio) + ar * ratio)
    g = round(bg * (1.0 - ratio) + ag * ratio)
    bl = round(bb * (1.0 - ratio) + ab * ratio)
    return f'#{r:02x}{g:02x}{bl:02x}'


def _tint_wal_for_default(wal_path: Path = WAL_COLORS) -> None:
    """Apply subtle MD3 surface tint to Pywalfox's background (color0) in default skin so
    popups, sidebars and NTP match Kitty, Spotify, Discord and Dolphin."""
    try:
        data = json.loads(wal_path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return
    if data.get('_bwm_tinted'):
        return
    colors = data.get('colors')
    special = data.get('special')
    if not isinstance(colors, dict) or not isinstance(special, dict):
        return
    bg = colors.get('color0') or special.get('background') or ''
    accent = colors.get('color4') or colors.get('color10') or special.get('cursor') or ''
    if not bg or not accent:
        return
    tinted = _mix_hex(bg, accent, 0.08)
    colors['color0'] = tinted
    special['background'] = tinted
    data['_bwm_tinted'] = True
    wal_path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')


def current_skin():
    try:
        return json.loads((CONFIG / 'illogical-impulse/config.json').read_text())['appearance']['bwmTheme']
    except (OSError, ValueError, KeyError, TypeError):
        return 'default'


def publish():
    import bwm_skins
    skin = current_skin()
    native = bwm_skins.skin(skin).get('firefox', {}).get('theme') == 'native'
    css = ''
    if not native:
        css = (ASSETS / 'bwmChrome.css').read_text().replace('@import "material-you.css";', '')
        try:
            palette = (HOME / '.cache/material-you-firefox.css').read_text()
        except FileNotFoundError:
            palette = ''
        # Imported palette first, then the common chrome (Retro's higher specificity wins).
        css = '@-moz-document url("chrome://browser/content/browser.xhtml") {\n' + palette + '\n' + css + '\n}'
    data = {'version': 1, 'skin': skin, 'native': native, 'css': css}
    data['generation'] = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    text = json.dumps(data)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    if not STATE.exists() or STATE.read_text() != text:
        with tempfile.NamedTemporaryFile(mode='w', dir=STATE.parent, delete=False) as stream:
            stream.write(text)
            temporary = Path(stream.name)
        try:
            temporary.replace(STATE)
        finally:
            temporary.unlink(missing_ok=True)
    return data


def prepare_profiles(root=None):
    """Migrate only BWM's own legacy CSS; never replace personal userChrome.css."""
    root = root or HOME / '.mozilla/firefox'
    count = 0
    for profile in root.iterdir() if root.is_dir() else []:
        if not profile.is_dir() or not any((profile / n).is_file() for n in ('prefs.js', 'user.js')):
            continue
        chrome = profile / 'chrome/userChrome.css'
        if chrome.is_file():
            previous = chrome.read_text()
            if previous != (ASSETS / 'bwmChrome.css').read_text():
                continue
            backup = chrome.with_name('userChrome.css.bwm-before-live')
            if not backup.exists():
                backup.write_text(previous)
        chrome.parent.mkdir(parents=True, exist_ok=True)
        chrome.write_text((ASSETS / 'userChrome.css').read_text())
        count += 1
    return count


def main(args):
    if args == ['prepare-profiles']:
        print(prepare_profiles())
        return 0
    if len(args) != 1 or args[0] not in ('sync', 'update', 'dark', 'light', 'auto'):
        print('Uso: bwm_firefox.py prepare-profiles|sync|update|dark|light|auto', file=sys.stderr)
        return 2
    data = publish()
    if not data['native'] and args[0] != 'sync':
        if data['skin'] == 'default' and args[0] == 'update':
            _tint_wal_for_default()
        if PYWALFOX.is_file():
            # Never pass delayed palette hooks into Firefox while the native skin is active.
            subprocess.run([str(PYWALFOX), args[0]], check=False, timeout=5,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
