#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Real Kvantum in a persistent Qt app, private config/bus, no session apps."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time


def wait(read, predicate, message):
    end = time.monotonic() + 6
    while time.monotonic() < end:
        try:
            value = json.loads(read.read_text())
            if predicate(value):
                return value
        except (OSError, ValueError):
            pass
        time.sleep(.05)
    raise AssertionError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', type=Path, required=True)
    parser.add_argument('--themes', type=Path, default=Path.home()/'.config/Kvantum')
    args = parser.parse_args()
    build = args.build.resolve()
    with tempfile.TemporaryDirectory(prefix='bwm-style-sync-') as directory:
        root = Path(directory)
        for part in ('config', 'data', 'cache', 'runtime', 'defaults'):
            (root/part).mkdir(mode=0o700)
        for theme in ('Sweet', 'Sweet-Mars'):
            shutil.copytree(args.themes/theme, root/'config/Kvantum'/theme)
        config = root/'config/Kvantum/kvantum.kvconfig'
        def select(theme):
            temporary = config.with_suffix('.tmp')
            temporary.write_text('[General]\ntheme='+theme+'\n')
            temporary.replace(config)
        (root/'config/kdeglobals').write_text('[KDE]\nwidgetStyle=kvantum\n')
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(('QT_', 'QML_', 'XDG_', 'DBUS_', 'BWM_'))
               and k not in ('DISPLAY', 'WAYLAND_DISPLAY', 'WAYLAND_SOCKET', 'KDESYCOCA')}
        env.update(QT_QPA_PLATFORM='offscreen', QT_QPA_PLATFORMTHEME='kde',
                   XDG_CONFIG_HOME=str(root/'config'), XDG_DATA_HOME=str(root/'data'),
                   XDG_CACHE_HOME=str(root/'cache'), XDG_RUNTIME_DIR=str(root/'runtime'),
                   XDG_CONFIG_DIRS=str(root/'defaults'), XDG_DATA_DIRS='/usr/local/share:/usr/share',
                   DBUS_SYSTEM_BUS_ADDRESS='unix:path='+str(root/'no-system-bus'),
                   QT_PLUGIN_PATH=str(build/'plugins'))
        bus = subprocess.Popen(['dbus-daemon', '--session', '--nofork', '--print-address=1',
                                '--address=unix:path='+str(root/'runtime/bus')],
                               env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        env['DBUS_SESSION_BUS_ADDRESS'] = bus.stdout.readline().strip()
        cases = []
        try:
            for mode in ('control', 'sync', 'custom', 'override', 'argument'):
                select('Sweet')
                output = root/(mode+'.json')
                child_env = dict(env, BWM_STYLE_SYNC_PROBE=str(output))
                if mode != 'control': child_env['QT_QPA_GENERIC_PLUGINS'] = 'bwmstylesync'
                if mode == 'custom': child_env['BWM_STYLE_SYNC_CUSTOM_STYLE'] = '1'
                if mode == 'override': child_env['QT_STYLE_OVERRIDE'] = 'kvantum'
                with (root/(mode+'.log')).open('w+') as log:
                    command = [build/'test-style-sync']
                    if mode == 'argument': command += ['-style', 'kvantum']
                    child = subprocess.Popen(command, env=child_env, stdout=log, stderr=log)
                    try:
                        initial = wait(output, lambda v: True, mode+' did not start')
                        # Let generic-plugin deferred initialization and the first frame settle.
                        time.sleep(.3)
                        initial = json.loads(output.read_text())
                        select('Sweet-Mars')
                        subprocess.run(['dbus-send', '--session', '--type=signal', '/QtStyleSync',
                                        'org.bwm.QtStyleSync.configChanged'], env=env, check=True)
                        if mode == 'sync':
                            changed = wait(output, lambda v: v['changes'] > initial['changes'], 'Kvantum did not reload')
                            assert changed['pid'] == initial['pid'] and changed['pixels'] != initial['pixels'], changed
                            select('Sweet')
                            subprocess.run(['dbus-send', '--session', '--type=signal', '/QtStyleSync',
                                            'org.bwm.QtStyleSync.configChanged'], env=env, check=True)
                            restored = wait(output, lambda v: v['changes'] > changed['changes'], 'Atomic watch was lost')
                            assert restored['pixels'] == initial['pixels'], (initial, restored)
                            select('Sweet')
                            subprocess.run(['dbus-send', '--session', '--type=signal', '/QtStyleSync',
                                            'org.bwm.QtStyleSync.configChanged'], env=env, check=True)
                            time.sleep(.4)
                            assert json.loads(output.read_text())['changes'] == restored['changes'], 'Redundant reload'
                        else:
                            time.sleep(.6)
                            changed = json.loads(output.read_text())
                            assert changed['changes'] == initial['changes'] and changed['pixels'] == initial['pixels'], changed
                        cases.append({'case': mode, 'passed': True, 'initial': initial, 'after': changed})
                    except Exception:
                        log.seek(0)
                        print(log.read()[-4000:])
                        raise
                    finally:
                        Path(str(output)+'.quit').touch()
                        try: child.wait(timeout=3)
                        except subprocess.TimeoutExpired: child.kill(); child.wait()
                    assert child.returncode == 0, child.returncode
        finally:
            bus.terminate(); bus.wait(timeout=3)
        print(json.dumps({'passed': True, 'sessionModified': False, 'cases': cases}, indent=2))


if __name__ == '__main__':
    main()
