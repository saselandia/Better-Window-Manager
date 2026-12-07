#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Breeze window interaction like KWin, in an isolated Hyprland (§3.448).

* A client's own maximize/restore (xdg_toplevel.set_maximized, what a client-side title bar
  button sends) maximizes to the work area through kwin-window.py and restores, although BWM
  suppresses client maximize requests globally.
* A click near the edge of a window that overlaps another reaches the window under the pointer
  (activates and raises it) instead of starting a resize of the upper window in Hyprland's
  15 px border band; the upper window keeps its size.

Only the child compositor loads the candidate plugin at startup. No daily app or physical display
is touched. Input goes through tests/traditional_drag_input.cpp, which refuses every compositor
but this runner's child. No screenshots.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('bwm_nested_tools', ROOT/'src/breezebars/check-r6-nested.py')
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)
hypr, wait = helper.hypr, helper.wait


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--module', type=Path, required=True)
    parser.add_argument('--client', type=Path, required=True)
    parser.add_argument('--gtk-client', type=Path, required=True, help='Real GTK CSD fixture (tests/client_frame_gtk.cpp)')
    parser.add_argument('--drag-input', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--skip-maximize', action='store_true')
    parser.add_argument('--skip-click', action='store_true')
    parser.add_argument('--legacy-border', action='store_true', help='Negative control: Hyprland 15 px border band (before §3.448)')
    args = parser.parse_args()
    for path in (args.module, args.client, args.gtk_client, args.drag_input):
        if not path.is_file():
            parser.error(f'missing {path}')
    if any(c['class'] == 'aquamarine' for c in json.loads(hypr('-j', 'clients'))):
        parser.error('Another nested compositor is open')
    output = f'BWM-INTERACTION-{os.getpid()}'
    rule = f'bwm-interaction-{os.getpid()}'
    created = rule_added = False
    processes = []
    results = {}
    report = {'passed': False, 'results': results, 'pluginSha256': hashlib.sha256(args.module.read_bytes()).hexdigest()}
    with tempfile.TemporaryDirectory(prefix='bwm-r6-surface-', dir='/tmp') as temporary:
        root = Path(temporary)
        try:
            hypr('output', 'create', 'headless', output)
            created = True
            hypr('eval', f'hl.monitor({{output="{output}",mode="1280x800@60",position="20000x20000",scale=1}})')
            mon = wait(lambda: next((m for m in json.loads(hypr('-j', 'monitors')) if m['name'] == output), None), 'temporary output')
            hypr('eval', f'hl.window_rule({{name="{rule}",match={{class="^aquamarine$"}},workspace="{mon["activeWorkspace"]["id"]} silent",no_initial_focus=true,tag="+bwm-keep-geometry"}})')
            rule_added = True
            config = root/'hyprland.lua'
            config.write_text(f'''package.path={json.dumps(str(ROOT/'config/hypr/?.lua')+';')}..package.path
hl.monitor({{output="",mode="1280x800",position="0x0",scale=1,reserved={{bottom=48}}}})
hl.config({{misc={{disable_hyprland_logo=true,disable_splash_rendering=true}},animations={{enabled=false}},
 xwayland={{enabled=false}},decoration={{blur={{enabled=false}}}},general={{border_size=0,resize_on_border=true,extend_border_grab_area=15}}}})
hl.plugin.load({json.dumps(str(args.module.resolve()))})
hl.config({{plugin={{breezebars={{enabled=true}}}}}})
-- Native client frames, as skins/plasma/hypr/kwin.lua enables them in Breeze
if hl.plugin.breezebars.client_frames then hl.plugin.breezebars.client_frames({{ enabled = true }}) end
-- Breeze's own options, as the daily configuration loads them (modules/appearance.lua)
require("skins.plasma.hypr.misc")
{'hl.config({general={resize_on_border=true}})' if args.legacy_border else ''}
hl.window_rule({{name="float-fixture",match={{class=".*"}},float=true}})
-- The common rule of modules/rules.lua
hl.window_rule({{name="suppress-maximize-events",match={{class=".*"}},suppress_event="maximize"}})
hl.window_rule({{name="lower",match={{class="^lower$"}},size="600 400",move="100 100"}})
hl.window_rule({{name="upper",match={{class="^upper$"}},size="600 400",move="400 200"}})
''')
            env = {k: v for k, v in os.environ.items() if not k.startswith(('QT_', 'DBUS_', 'BWM_'))
                   and k not in ('HYPRLAND_INSTANCE_SIGNATURE', 'WAYLAND_SOCKET', 'DISPLAY', 'XDG_ACTIVATION_TOKEN')}
            for variable, name in [('XDG_CONFIG_HOME', 'config'), ('XDG_DATA_HOME', 'data'), ('XDG_CACHE_HOME', 'cache'), ('XDG_STATE_HOME', 'state')]:
                (root/name).mkdir(mode=0o700)
                env[variable] = str(root/name)
            env.update(DBUS_SESSION_BUS_ADDRESS='unix:path='+str(root/'no-bus'), BWM_DECORATOR_SOCKET=str(root/'no-decorator.sock'))
            with (root/'hypr.log').open('w') as log:
                nested = subprocess.Popen(['Hyprland', '--config', str(config)], env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            processes.append(nested)
            instance = wait(lambda: next((i for i in json.loads(hypr('instances', '-j')) if i['pid'] == nested.pid), None), 'child compositor')
            signature = instance['instance']
            call = lambda *a: hypr(*a, instance=signature)
            mons = lambda: json.loads(call('-j', 'monitors'))
            wait(mons, 'child monitor')
            errors = call('configerrors').strip()
            assert errors == '', errors
            results['resizeOnBorder'] = json.loads(call('-j', 'getoption', 'general:resize_on_border')).get('int',
                                         json.loads(call('-j', 'getoption', 'general:resize_on_border')).get('bool'))
            runtime = Path(os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}'))
            client_env = dict(env, WAYLAND_DISPLAY=str(runtime/instance['wl_socket']), HYPRLAND_INSTANCE_SIGNATURE=signature, QT_QPA_PLATFORM='wayland')
            if os.environ.get('BWM_TEST_WAYLAND_DEBUG') == '1':
                client_env['WAYLAND_DEBUG'] = 'client'
            clients = lambda: json.loads(call('-j', 'clients'))

            def client(cls, w, h, *flags):
                with (root/'client.log').open('a') as log:
                    proc = subprocess.Popen([str(args.client.resolve()), cls, str(w), str(h), *flags], env=client_env,
                                            stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                processes.append(proc)
                return wait(lambda: next((c for c in clients() if c['pid'] == proc.pid and c['title'] == 'BWM geometry fixture'), None), 'client '+cls)

            def fresh(c):
                return next(w for w in clients() if w['address'] == c['address'] and w['pid'] == c['pid'])

            if not args.skip_maximize:
                # A real GTK client-side decoration: its own maximize button calls gtk_window_maximize
                gtk_env = dict(client_env, BWM_R6_TEST_ROOT=str(root), BWM_R6_WAYLAND_DISPLAY=client_env['WAYLAND_DISPLAY'],
                               BWM_R6_COMPOSITOR_PID=str(nested.pid))
                with (root/'gtk.log').open('w') as log:
                    gtk = subprocess.Popen([str(args.gtk_client.resolve())], env=gtk_env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                processes.append(gtk)
                win = wait(lambda: next((c for c in clients() if c['pid'] == gtk.pid), None), 'GTK client')
                sequence = 0

                def command(**values):
                    nonlocal sequence
                    sequence += 1
                    tmp = root/'command.json.tmp'
                    tmp.write_text(json.dumps(dict(values, sequence=sequence)))
                    os.replace(tmp, root/'command.json')
                command()
                time.sleep(.8)
                before = fresh(win)
                frame_state = json.loads(call('-j', 'breezebars-client-frame'))
                results['clientFrameAdopted'] = any(w.get('address') == win['address'] for w in frame_state.get('windows', []))
                mon = mons()[0]
                l, t, r, b = mon['reserved']
                command(maximized=True)
                maximized = None
                deadline = time.monotonic()+3
                while time.monotonic() < deadline:
                    now = fresh(win)
                    if {'bwm-max-v', 'bwm-max-h'} <= set(now['tags']):
                        maximized = now
                        break
                    time.sleep(.05)
                results['maximizeRequest'] = {'maximized': maximized is not None,
                                              'size': (maximized or fresh(win))['size'], 'at': (maximized or fresh(win))['at'],
                                              'workArea': [mon['width']-l-r, mon['height']-t-b]}
                assert maximized, 'client maximize request was ignored'
                assert maximized['size'][0] >= mon['width']-l-r-2, maximized
                time.sleep(.5)
                command(maximized=False)
                restored = wait(lambda: (lambda n: n if not {'bwm-max-v', 'bwm-max-h'} & set(n['tags']) else None)(fresh(win)), 'client restore request', timeout=4)
                time.sleep(.3)
                restored = fresh(win)
                results['restoreRequest'] = {'restored': True, 'size': restored['size'], 'before': before['size'],
                                             'at': restored['at'], 'beforeAt': before['at']}
                assert abs(restored['size'][0]-before['size'][0]) <= 2 and abs(restored['size'][1]-before['size'][1]) <= 2, (restored['size'], before['size'])
                command(quit=True)
                time.sleep(.4)

            if not args.skip_click:
                lower = client('lower', 600, 400)
                upper = client('upper', 600, 400)
                time.sleep(.3)
                lower, upper = fresh(lower), fresh(upper)
                order = [c['address'] for c in clients()]
                assert order.index(upper['address']) > order.index(lower['address']), 'upper window should be on top'
                upper_size = upper['size']
                input_env = dict(client_env, BWM_TRADITIONAL_NESTED='1', BWM_TRADITIONAL_PEER_PID=str(nested.pid), BWM_TRADITIONAL_CONFIG=str(config))
                wrong = subprocess.run([str(args.drag_input.resolve())], env=dict(input_env, BWM_TRADITIONAL_PEER_PID=str(nested.pid+1000000)),
                                       capture_output=True, text=True, timeout=5)
                assert wrong.returncode == 4, f'private pointer guard accepted the wrong compositor peer (rc={wrong.returncode})'
                driver = subprocess.Popen([str(args.drag_input.resolve())], env=input_env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                          stderr=subprocess.PIPE, text=True, bufsize=1, start_new_session=True)
                processes.append(driver)
                assert driver.stdout.readline().strip() == 'ready', 'guarded input driver failed'

                def pointer(command):
                    driver.stdin.write(command+'\n')
                    driver.stdin.flush()
                    assert driver.stdout.readline().strip() == 'ok', 'private pointer request failed'
                mon = mons()[0]
                # 8 px left of the upper window, inside the lower one (Hyprland's band was 15 px)
                ux, uy = upper['at']
                x, y = ux-8, uy+150
                assert lower['at'][0] < x < lower['at'][0]+lower['size'][0]
                pointer(f'move {x} {y} {mon["width"]} {mon["height"]}')
                time.sleep(.1)
                pointer('down')
                pointer(f'move {x-30} {y+20} {mon["width"]} {mon["height"]}')
                time.sleep(.1)
                pointer('up')
                time.sleep(.3)
                active = json.loads(call('-j', 'activewindow'))
                order = [c['address'] for c in clients()]
                results['clickNearUpperEdge'] = {'activeIsLower': active.get('address') == lower['address'],
                                                 'lowerRaised': order.index(lower['address']) > order.index(upper['address']),
                                                 'upperSizeKept': fresh(upper)['size'] == upper_size,
                                                 'upperSize': fresh(upper)['size']}
                assert results['clickNearUpperEdge']['upperSizeKept'], 'a click beside the upper window resized it'
                assert results['clickNearUpperEdge']['activeIsLower'], 'the clicked lower window was not activated'
                assert results['clickNearUpperEdge']['lowerRaised'], 'the clicked lower window was not raised'
            report['passed'] = True
        except AssertionError as error:
            report['error'] = str(error)
        finally:
            if 'signature' in locals():
                runtime_log = Path(os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}'))/'hypr'/signature/'hyprland.log'
                if runtime_log.exists():
                    lines = runtime_log.read_text(errors='replace').splitlines()
                    report['childLogMatches'] = [l[:300] for l in lines if any(k in l for k in ('kwin-window', 'spawn', 'xec', 'ERR', 'maxim'))][-40:]
            for proc in reversed(processes):
                if proc.poll() is None:
                    try:
                        os.killpg(proc.pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
            for proc in processes:
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
            if rule_added:
                hypr('eval', f'hl.window_rule({{name="{rule}",match={{class="^bwm-never-matches-{os.getpid()}$"}}}})')
            if created:
                hypr('output', 'remove', output)
            if (root/'client.log').exists():
                report['clientProtocol'] = [l[:200] for l in (root/'client.log').read_text(errors='replace').splitlines()
                                            if 'maximized' in l or 'xdg_toplevel' in l and 'configure' in l][:30]
            log = root/'hypr.log'
            if log.exists():
                report['childLogTail'] = log.read_text(errors='replace').splitlines()[-15:]
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps({k: v for k, v in report.items() if k != 'childLogTail'}, indent=2))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
