#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native Plasma reference for a Plasma style's panel background, blur and contrast.

Runs kwin_wayland 6.7.5 (--virtual) and plasmashell in private XDG roots, a private
D-Bus and a private Wayland socket. The requested Plasma style is copied into the
private data root; the user's configuration and session are never read or written,
apart from reading the style package and an optional wallpaper image. Captures the
whole workspace with KWin's ScreenShot2 so the panel corners can be compared with
the BWM host under Hyprland. Nothing is installed and no plugin is loaded.
"""
import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]


def stop(process):
    if process.poll() is None:
        try:
            os.killpg(process.pid, 15)
            process.wait(5)
        except (ProcessLookupError, subprocess.TimeoutExpired):
            try:
                os.killpg(process.pid, 9)
            except ProcessLookupError:
                pass
            process.wait(5)


def wait(predicate, description, timeout=12):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return
        time.sleep(.1)
    raise TimeoutError(description)


def find_style(name):
    for base in [Path(os.environ.get('XDG_DATA_HOME', Path.home()/'.local/share')), Path('/usr/local/share'), Path('/usr/share')]:
        path = base/'plasma/desktoptheme'/name
        if (path/'metadata.json').is_file() or (path/'metadata.desktop').is_file():
            return path
    raise FileNotFoundError('Plasma style not found: '+name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--style', required=True, help='Plasma style id (plasmarc [Theme] name)')
    parser.add_argument('--colors', default='BreezeDark', help='Colour scheme file name without .colors')
    parser.add_argument('--wallpaper', type=Path, help='Image for the desktop; a flat colour otherwise')
    parser.add_argument('--output', type=Path, required=True, help='PNG for the workspace capture')
    parser.add_argument('--width', type=int, default=1600)
    parser.add_argument('--height', type=int, default=1000)
    parser.add_argument('--thickness', type=int, default=48)
    parser.add_argument('--floating', action='store_true')
    parser.add_argument('--no-blur', action='store_true', help='Disable KWin blur and contrast effects')
    args = parser.parse_args()
    style = find_style(args.style)
    colors = next((p for p in [Path(os.environ.get('XDG_DATA_HOME', Path.home()/'.local/share'))/'color-schemes'/f'{args.colors}.colors',
                               Path('/usr/share/color-schemes')/f'{args.colors}.colors'] if p.is_file()), None)
    if colors is None:
        parser.error('Colour scheme not found')
    vendor = Path('/usr/share/glvnd/egl_vendor.d/10_nvidia.json')
    with tempfile.TemporaryDirectory(prefix='bwm-panel-reference-build-') as build_dir:
        build = Path(build_dir)
        xml = Path('/usr/share/plasma-wayland-protocols/fake-input.xml')
        subprocess.run(['wayland-scanner', 'client-header', str(xml), str(build/'fake-input-client.h')], check=True)
        subprocess.run(['wayland-scanner', 'private-code', str(xml), str(build/'fake-input-protocol.c')], check=True)
        subprocess.run(['cc', '-fPIC', '-c', str(build/'fake-input-protocol.c'), '-o', str(build/'fake-input-protocol.o')], check=True)
        flags = shlex.split(subprocess.check_output(['pkg-config', '--cflags', '--libs', 'Qt6Gui', 'Qt6DBus', 'wayland-client'], text=True))
        subprocess.run([os.environ.get('CXX', 'g++'), '-std=c++20', '-fPIC', '-O1', '-I'+str(build),
                        str(ROOT/'tests/r5_reference_client.cpp'), str(build/'fake-input-protocol.o'), '-o', str(build/'client'), *flags], check=True)
        client = build/'client'
        with tempfile.TemporaryDirectory(prefix='bwm-r5-reference-panel-') as directory:
            root = Path(directory)
            for name in ('config', 'data', 'cache', 'state', 'runtime', 'defaults', 'Desktop'):
                (root/name).mkdir(mode=0o700)
            env = {k: v for k, v in os.environ.items() if k not in ('DISPLAY', 'WAYLAND_DISPLAY', 'WAYLAND_SOCKET', 'HYPRLAND_INSTANCE_SIGNATURE')
                   and not k.startswith(('DBUS_', 'BWM_', 'QT_', 'XDG_'))}
            env.update(XDG_CONFIG_HOME=str(root/'config'), XDG_DATA_HOME=str(root/'data'), XDG_CACHE_HOME=str(root/'cache'),
                       XDG_STATE_HOME=str(root/'state'), XDG_RUNTIME_DIR=str(root/'runtime'), XDG_CONFIG_DIRS=str(root/'defaults'),
                       XDG_DATA_DIRS='/usr/local/share:/usr/share', DBUS_SYSTEM_BUS_ADDRESS='unix:path='+str(root/'no-system-bus'),
                       KWIN_COMPOSE='O2', QSG_RHI_BACKEND='opengl', XDG_SESSION_TYPE='wayland', XDG_CURRENT_DESKTOP='KDE',
                       KWIN_SCREENSHOT_NO_PERMISSION_CHECKS='1', KWIN_WAYLAND_NO_PERMISSION_CHECKS='1', LANG='en_US.UTF-8', LANGUAGE='en')
            if vendor.is_file():
                env.update(__EGL_VENDOR_LIBRARY_FILENAMES=str(vendor), GBM_BACKEND='nvidia-drm')
            (root/'config/user-dirs.dirs').write_text(f'XDG_DESKTOP_DIR="{root}/Desktop"\n')
            (root/'config/kdeglobals').write_text(colors.read_text()+'\n[KDE]\nwidgetStyle=Breeze\n')
            (root/'config/plasmarc').write_text(f'[Theme]\nname={args.style}\n')
            (root/'data/plasma/desktoptheme').mkdir(parents=True)
            shutil.copytree(style, root/'data/plasma/desktoptheme'/args.style)
            if args.no_blur:
                (root/'config/kwinrc').write_text('[Plugins]\nblurEnabled=false\ncontrastEnabled=false\n')
            if args.wallpaper:
                shutil.copy2(args.wallpaper, root/('wallpaper'+args.wallpaper.suffix))
            processes = []
            report = {'style': args.style, 'colors': args.colors, 'blur': not args.no_blur, 'floating': args.floating}

            def launch(argv, name, child_env=None):
                with (root/f'{name}.log').open('w') as log:
                    process = subprocess.Popen([str(v) for v in argv], env=child_env or env, stdout=log,
                                               stderr=subprocess.STDOUT, start_new_session=True)
                processes.append(process)
                return process

            def run(argv, timeout=10):
                reply = subprocess.run([str(v) for v in argv], env=env, capture_output=True, text=True, timeout=timeout)
                if reply.returncode:
                    raise RuntimeError(' '.join(str(v) for v in argv[:3])+': '+reply.stdout[-1500:]+reply.stderr[-1500:])
                return reply.stdout

            def script(code):
                return run(['qdbus6', 'org.kde.plasmashell', '/PlasmaShell', 'org.kde.PlasmaShell.evaluateScript', code]).strip()

            try:
                bus = subprocess.Popen(['dbus-daemon', '--session', '--nofork', '--print-address=1',
                                        '--address=unix:path='+str(root/'runtime/bus')], env=env, stdout=subprocess.PIPE,
                                       stderr=subprocess.DEVNULL, text=True, start_new_session=True)
                processes.append(bus)
                env['DBUS_SESSION_BUS_ADDRESS'] = bus.stdout.readline().strip()
                kwin = launch(['kwin_wayland', '--virtual', '--no-kactivities', '--no-global-shortcuts', '--width', str(args.width),
                               '--height', str(args.height), '--socket', 'bwm-panel-reference'], 'kwin')
                wait(lambda: (root/'runtime/bwm-panel-reference').exists(), 'Private KWin did not start')
                env.update(WAYLAND_DISPLAY=str(root/'runtime/bwm-panel-reference'), QT_QPA_PLATFORM='wayland', QT_QPA_PLATFORMTHEME='kde',
                           BWM_R5_REFERENCE_MARKER=str(root/'reference.json'))
                # The capture client only acts on this disposable KWin (see tests/r5_reference_client.cpp).
                (root/'reference.json').write_text(json.dumps({'pid': kwin.pid, 'runtime': env['XDG_RUNTIME_DIR'],
                                                               'display': env['WAYLAND_DISPLAY']}))
                launch(['/usr/libexec/kactivitymanagerd'], 'activities', dict(env, QT_QPA_PLATFORM='offscreen'))
                wait(lambda: subprocess.run(['qdbus6', 'org.kde.ActivityManager'], env=env, capture_output=True,
                                            timeout=3).returncode == 0, 'Private activity manager did not start')
                activity = run(['qdbus6', 'org.kde.ActivityManager', '/ActivityManager/Activities',
                                'org.kde.ActivityManager.Activities.CurrentActivity']).strip()
                (root/'config/plasma-org.kde.plasma.desktop-appletsrc').write_text(
                    '[Containments][1]\nactivityId='+activity+'\nplugin=org.kde.plasma.folder\nlastScreen=0\n'
                    'wallpaperplugin=org.kde.color\nlocation=0\nformfactor=0\n')
                launch(['plasmashell', '--no-respawn'], 'plasma')

                def shell_ready():
                    try:
                        return int(script('print(desktops().length)')) > 0
                    except (ValueError, RuntimeError):
                        return False
                wait(shell_ready, 'Native Plasma did not load its desktop', 25)
                wallpaper = (f'd.wallpaperPlugin="org.kde.image"; d.currentConfigGroup=["Wallpaper","org.kde.image","General"]; '
                             f'd.writeConfig("Image","file://{root}/wallpaper{args.wallpaper.suffix}"); d.writeConfig("FillMode",2);'
                             if args.wallpaper else
                             'd.wallpaperPlugin="org.kde.color"; d.currentConfigGroup=["Wallpaper","org.kde.color","General"]; d.writeConfig("Color","#202428");')
                script('panels().forEach(p=>p.remove()); var d=desktops()[0]; '+wallpaper+
                       f'var p=new Panel; p.location="bottom"; p.height={args.thickness}; p.floating={str(args.floating).lower()}; '
                       'p.opacity="translucent"; p.addWidget("org.kde.plasma.kickoff"); p.addWidget("org.kde.plasma.panelspacer"); '
                       'p.addWidget("org.kde.plasma.digitalclock");')
                time.sleep(3)
                meta = json.loads(run([client, 'capture', args.output.resolve(), 'workspace']))
                report.update(capture=str(args.output), meta=meta)
            except Exception as error:
                report['error'] = str(error)
                report['logs'] = {name: (root/f'{name}.log').read_text(errors='replace')[-2000:]
                                  for name in ('kwin', 'plasma') if (root/f'{name}.log').exists()}
            finally:
                for process in reversed(processes):
                    stop(process)
                report['cleanupVerified'] = all(process.poll() is not None for process in processes)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if 'error' not in report and report['cleanupVerified'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
