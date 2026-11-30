#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Live Dolphin/Kvantum reload in a private virtual KWin, with native screenshots.

All configuration, D-Bus and Wayland sockets are disposable. The daily Dolphin
cannot receive commands or signals. Captures show only generated empty folders.
"""
import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    build = args.build.resolve()
    captures = args.report.resolve().parent/'dolphin-theme-images'
    captures.mkdir(parents=True, exist_ok=True)
    processes = []
    report = {'passed': False, 'sessionModified': False, 'compositor': 'private KWin virtual'}
    with tempfile.TemporaryDirectory(prefix='bwm-r5-reference-dolphin-') as directory:
        root = Path(directory)
        for name in ('config', 'data', 'cache', 'runtime', 'defaults', 'files'):
            (root/name).mkdir(mode=0o700)
        for name in ('Documents', 'Downloads'): (root/'files'/name).mkdir()
        kvantum = Path(os.environ.get('XDG_CONFIG_HOME', Path.home()/'.config'))/'Kvantum'
        for name in ('Sweet', 'Sweet-Mars'): shutil.copytree(kvantum/name, root/'config/Kvantum'/name)
        data_home = Path(os.environ.get('XDG_DATA_HOME', Path.home()/'.local/share'))
        shutil.copytree(data_home/'icons/candy-icons', root/'data/icons/candy-icons', symlinks=True)
        (root/'config/kdeglobals').write_text('[KDE]\nwidgetStyle=kvantum\n[Icons]\nTheme=candy-icons\n')
        (root/'config/user-dirs.dirs').write_text(
            f'XDG_DOCUMENTS_DIR="{root}/files/Documents"\nXDG_DOWNLOAD_DIR="{root}/files/Downloads"\n')
        (root/'config/kwinrc').write_text('[Windows]\nPlacement=Centered\n[org.kde.kdecoration2]\nlibrary=org.kde.breeze\n')
        env = {k: v for k, v in os.environ.items() if not k.startswith(('QT_', 'QML_', 'DBUS_', 'BWM_', 'XDG_'))
               and k not in ('DISPLAY', 'WAYLAND_DISPLAY', 'WAYLAND_SOCKET', 'HYPRLAND_INSTANCE_SIGNATURE', 'KDESYCOCA')}
        env.update(XDG_CONFIG_HOME=str(root/'config'), XDG_DATA_HOME=str(root/'data'),
                   XDG_CACHE_HOME=str(root/'cache'), XDG_RUNTIME_DIR=str(root/'runtime'),
                   XDG_CONFIG_DIRS=str(root/'defaults'), XDG_DATA_DIRS='/usr/local/share:/usr/share',
                   DBUS_SYSTEM_BUS_ADDRESS='unix:path='+str(root/'no-system-bus'),
                   KWIN_COMPOSE='O2', KWIN_SCREENSHOT_NO_PERMISSION_CHECKS='1',
                   XDG_SESSION_TYPE='wayland', XDG_CURRENT_DESKTOP='KDE')
        vendor = Path('/usr/share/glvnd/egl_vendor.d/10_nvidia.json')
        if vendor.is_file(): env.update(__EGL_VENDOR_LIBRARY_FILENAMES=str(vendor), GBM_BACKEND='nvidia-drm')
        def launch(command, name, child_env=None):
            with (root/(name+'.log')).open('w') as log:
                child = subprocess.Popen(list(map(str, command)), env=child_env or env,
                                         stdout=log, stderr=log, start_new_session=True)
            processes.append(child)
            return child
        def run(command):
            return subprocess.run(list(map(str, command)), env=env, check=True,
                                  capture_output=True, text=True, timeout=10).stdout
        def wait(predicate, message):
            end = time.monotonic()+15
            while time.monotonic() < end:
                if predicate(): return
                time.sleep(.1)
            raise TimeoutError(message)
        def select(name):
            path = root/'config/Kvantum/kvantum.kvconfig'
            temporary = path.with_suffix('.tmp')
            temporary.write_text('[General]\ntheme='+name+'\n'); temporary.replace(path)
        try:
            xml = Path('/usr/share/plasma-wayland-protocols/fake-input.xml')
            subprocess.run(['wayland-scanner', 'client-header', xml, root/'fake-input-client.h'], check=True)
            subprocess.run(['wayland-scanner', 'private-code', xml, root/'fake-input.c'], check=True)
            subprocess.run(['cc', '-fPIC', '-c', root/'fake-input.c', '-o', root/'fake-input.o'], check=True)
            flags = shlex.split(subprocess.check_output(['pkg-config', '--cflags', '--libs', 'Qt6Gui', 'Qt6DBus', 'wayland-client'], text=True))
            subprocess.run(['c++', '-std=c++20', '-fPIC', '-O1', '-I'+str(root), ROOT/'tests/r5_reference_client.cpp',
                            root/'fake-input.o', '-o', root/'capture', *flags], check=True)
            bus = subprocess.Popen(['dbus-daemon', '--session', '--nofork', '--print-address=1',
                                    '--address=unix:path='+str(root/'runtime/bus')], env=env,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True)
            processes.append(bus); env['DBUS_SESSION_BUS_ADDRESS'] = bus.stdout.readline().strip()
            compositor = launch(['kwin_wayland', '--virtual', '--no-kactivities', '--no-global-shortcuts',
                                 '--width', '1280', '--height', '900', '--socket', 'dolphin-fixture'], 'kwin')
            wait(lambda: (root/'runtime/dolphin-fixture').exists(), 'Private compositor did not start')
            env.update(WAYLAND_DISPLAY=str(root/'runtime/dolphin-fixture'), QT_QPA_PLATFORM='wayland',
                       QT_QPA_PLATFORMTHEME='kde', BWM_R5_REFERENCE_MARKER=str(root/'reference.json'))
            (root/'reference.json').write_text(json.dumps({'pid': compositor.pid,
                'runtime': env['XDG_RUNTIME_DIR'], 'display': env['WAYLAND_DISPLAY']}))
            select('Sweet')
            app_env = dict(env, QT_PLUGIN_PATH=str(build/'plugins'), QT_QPA_GENERIC_PLUGINS='bwmstylesync')
            dolphin = launch(['dolphin', '--new-window', root/'files'], 'dolphin', app_env)
            wait(lambda: 'libbwmstylesync.so' in Path(f'/proc/{dolphin.pid}/maps').read_text(), 'Dolphin did not load the plugin')
            time.sleep(2)
            for name, theme in (('before', 'Sweet'), ('changed', 'Sweet-Mars'), ('restored', 'Sweet')):
                select(theme)
                run(['dbus-send', '--session', '--type=signal', '/QtStyleSync', 'org.bwm.QtStyleSync.configChanged'])
                time.sleep(1)
                assert dolphin.poll() is None, 'Dolphin exited'
                report[name] = json.loads(run([root/'capture', 'capture', captures/(name+'.png')]))
            from PIL import Image, ImageChops
            before = Image.open(captures/'before.png').convert('RGB')
            changed = Image.open(captures/'changed.png').convert('RGB')
            restored = Image.open(captures/'restored.png').convert('RGB')
            difference = ImageChops.difference(before, changed)
            report['changedPixels'] = sum(any(pixel) for pixel in difference.get_flattened_data())
            report['restoredPixels'] = sum(any(pixel) for pixel in ImageChops.difference(before, restored).get_flattened_data())
            assert report['changedPixels'] > 10000, 'Dolphin appearance did not change'
            assert report['restoredPixels'] < 1000, 'Dolphin did not recover the initial theme'
            report.update(passed=True, sameProcessPid=dolphin.pid, pluginLoaded=True)
        except Exception as error:
            report['error'] = str(error)
            report['logs'] = {name: (root/(name+'.log')).read_text(errors='replace')[-2000:]
                              for name in ('kwin', 'dolphin') if (root/(name+'.log')).exists()}
        finally:
            for child in reversed(processes):
                if child.poll() is None:
                    os.killpg(child.pid, signal.SIGTERM)
                    try: child.wait(3)
                    except subprocess.TimeoutExpired: os.killpg(child.pid, signal.SIGKILL); child.wait(3)
            report['cleanupVerified'] = all(child.poll() is not None for child in processes)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
