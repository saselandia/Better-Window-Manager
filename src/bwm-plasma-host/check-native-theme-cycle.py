#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare a reused native panel to fresh panels after real installed style changes.

Offscreen Qt rendering checks SVG alpha, geometry and mask invalidation. It does
not certify compositor blur, popup input or visual parity with a different Plasma
version. No live shell, daily configuration or user app is accessed.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--themes', default='default,Sweet,Sweet-Ambar-Blue,Sweet-mars,Nordic,Nordic-Solid,Nordic-bluish,Nordic-bluish-solid,Nordic-darker,Nordic-darker-solid,Layan,Gently,Blur-Glassy,Utterly-Round,Se7enAeroStyle,Sweet,default')
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    source_roots = [Path(os.environ.get('XDG_DATA_HOME', Path.home()/'.local/share')),
                    *map(Path, os.environ.get('XDG_DATA_DIRS', '/usr/local/share:/usr/share').split(':'))]
    with tempfile.TemporaryDirectory(prefix='bwm-native-theme-cycle-') as directory:
        root = Path(directory)
        for name in ('config', 'data', 'cache', 'runtime', 'defaults'):
            (root/name).mkdir(mode=0o700)
        for theme in set(args.themes.split(',')):
            source = next((p/'plasma/desktoptheme'/theme for p in source_roots
                           if (p/'plasma/desktoptheme'/theme).is_dir()), None)
            if source is None: raise FileNotFoundError(theme)
            shutil.copytree(source, root/'data/plasma/desktoptheme'/theme)
        env = {k: v for k, v in os.environ.items() if not k.startswith(('QT_', 'QML_', 'DBUS_', 'BWM_', 'XDG_'))
               and k not in ('DISPLAY', 'WAYLAND_DISPLAY', 'WAYLAND_SOCKET', 'HYPRLAND_INSTANCE_SIGNATURE', 'KDESYCOCA')}
        env.update(QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software', QT_QPA_PLATFORMTHEME='kde',
                   XDG_CONFIG_HOME=str(root/'config'), XDG_DATA_HOME=str(root/'data'),
                   XDG_CACHE_HOME=str(root/'cache'), XDG_RUNTIME_DIR=str(root/'runtime'),
                   XDG_CONFIG_DIRS=str(root/'defaults'), XDG_DATA_DIRS='/usr/local/share:/usr/share',
                   DBUS_SESSION_BUS_ADDRESS='unix:path='+str(root/'no-bus'),
                   DBUS_SYSTEM_BUS_ADDRESS='unix:path='+str(root/'no-system-bus'), BWM_PANEL_THEME_CYCLE=args.themes,
                   BWM_PANEL_THEME_CAPTURE=str(args.report.resolve().parent/'native-theme-images'))
        reply = subprocess.run([args.binary.resolve(), 'nativePanelInstalledThemeCycle', 'nativePanelMaskSettlesWithoutBindingLoops'], env=env,
                               capture_output=True, text=True, timeout=90)
        report = {'passed': reply.returncode == 0, 'themes': args.themes.split(','),
                  'sessionModified': False, 'compositorTested': False, 'output': reply.stdout, 'errors': reply.stderr}
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
        for line in (reply.stdout+reply.stderr).splitlines():
            if any(key in line for key in ('PASS ', 'FAIL!', 'Totals:', 'match a fresh', 'Loc:')): print(line)
        return reply.returncode


if __name__ == '__main__':
    raise SystemExit(main())
