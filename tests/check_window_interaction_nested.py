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
    parser.add_argument('--decorator', type=Path, help='Real bwm-decorator: test the KDecoration resize-only borders (Breeze defaults)')
    parser.add_argument('--universal', action='store_true', help='With --decorator: also a bare Wayland window and a frameless X11 window (§457)')
    parser.add_argument('--electron', type=Path, help='With --decorator: a real Electron app (frame:false, e.g. Antigravity) with a throwaway profile (§459)')
    args = parser.parse_args()
    if args.decorator:
        args.skip_maximize = True
    for path in (args.module, args.client, args.gtk_client, args.drag_input, *([args.decorator] if args.decorator else []), *([args.electron] if args.electron else [])):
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
{'hl.config({input={follow_mouse=2}})' if os.environ.get('BWM_TEST_FOLLOW_MOUSE') == '2' else ''}
hl.window_rule({{name="float-fixture",match={{class=".*"}},float=true}})
-- The common rule of modules/rules.lua
hl.window_rule({{name="suppress-maximize-events",match={{class=".*"}},suppress_event="maximize"}})
hl.window_rule({{name="lower",match={{class="^lower$"}},size="600 400",move="100 100"}})
hl.window_rule({{name="upper",match={{class="^upper$"}},size="600 400",move="400 200"}})
hl.window_rule({{name="bare",match={{class="^bare$"}},size="180 150",move="1060 60"}})
hl.window_rule({{name="x11",match={{class="^bwm-r6-window$"}},float=true,size="180 150",move="1060 400"}})
''')
            if args.universal:
                config.write_text(config.read_text().replace('xwayland={enabled=false}', 'xwayland={enabled=true}'))
            env = {k: v for k, v in os.environ.items() if not k.startswith(('QT_', 'DBUS_', 'BWM_'))
                   and k not in ('HYPRLAND_INSTANCE_SIGNATURE', 'WAYLAND_SOCKET', 'DISPLAY', 'XDG_ACTIVATION_TOKEN')}
            for variable, name in [('XDG_CONFIG_HOME', 'config'), ('XDG_DATA_HOME', 'data'), ('XDG_CACHE_HOME', 'cache'), ('XDG_STATE_HOME', 'state')]:
                (root/name).mkdir(mode=0o700)
                env[variable] = str(root/name)
            env.update(DBUS_SESSION_BUS_ADDRESS='unix:path='+str(root/'no-bus'), BWM_DECORATOR_SOCKET=str(root/'no-decorator.sock'))
            if args.decorator:
                # Breeze defaults (no side/bottom borders): KDecoration adds resizeOnlyBorders
                (root/'config/kdeglobals').write_text(Path('/usr/share/color-schemes/BreezeDark.colors').read_text())
                (root/'config/kwinrc').write_text('[org.kde.kdecoration2]\nlibrary=org.kde.breeze\n')
                env['BWM_DECORATOR_SOCKET'] = str(root/'deco.sock')
                helper_env = {k: v for k, v in env.items() if k != 'WAYLAND_DISPLAY'}
                with (root/'helper.log').open('w') as hlog:
                    processes.append(subprocess.Popen([str(args.decorator.resolve()), '--socket', str(root/'deco.sock')],
                                                      env=dict(helper_env, QT_QPA_PLATFORM='offscreen'), stdout=hlog,
                                                      stderr=subprocess.STDOUT, start_new_session=True))
                wait(lambda: (root/'deco.sock').exists(), 'decorator socket')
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
                if args.decorator:
                    report_csd = lambda: {w['address']: w for w in json.loads(call('-j', 'breezebars-csd'))['windows']}
                    wait(lambda: all(report_csd().get(c['address'], {}).get('kind') == 'kde' for c in (lower, upper)) or None,
                         'KDE decorations', timeout=8)
                    time.sleep(.3)
                    lower, upper = fresh(lower), fresh(upper)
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
                W, H = mon['width'], mon['height']
                if args.decorator:
                    deco = report_csd()[upper['address']]
                    b = deco['borders']
                    # A plugin before this change does not report it: probe Breeze's 10 px band anyway
                    r = deco.get('resizeOnly', {'left': 10, 'top': 0, 'right': 10, 'bottom': 10})
                    results['upperDecoration'] = {'borders': b, 'resizeOnly': r}
                    assert r['left'] > 0 and r['right'] > 0, f'no resize-only borders from the decoration: {deco}'

                    def drag(x, y, dx, dy):
                        pointer(f'move {round(x)} {round(y)} {W} {H}')
                        time.sleep(.15)
                        pointer('down')
                        time.sleep(.05)
                        for i in range(1, 6):
                            pointer(f'move {round(x+dx*i/5)} {round(y+dy*i/5)} {W} {H}')
                            time.sleep(.04)
                        time.sleep(.1)
                        pointer('up')
                        time.sleep(.3)
                    ux, uy = upper['at']
                    uw, uh = upper['size']
                    # Inside the left band, over the lower window: resizes the upper window (KWin input region)
                    before = fresh(upper)
                    drag(ux-b['left']-r['left']/2, uy+150, -30, 0)
                    after = fresh(upper)
                    results['leftBand'] = {'before': [before['at'], before['size']], 'after': [after['at'], after['size']]}
                    assert after['size'][0] >= before['size'][0]+25 and after['at'][0] <= before['at'][0]-25, results['leftBand']
                    # Bottom band
                    if r['bottom'] > 0:
                        before = after
                        bx = before['at'][0]+before['size'][0]//2
                        drag(bx, before['at'][1]+before['size'][1]+b['bottom']+r['bottom']/2, 0, 25)
                        after = fresh(upper)
                        results['bottomBand'] = {'before': before['size'], 'after': after['size']}
                        assert after['size'][1] >= before['size'][1]+20, results['bottomBand']
                    upper = fresh(upper)
                    upper_size = upper['size']
                if args.universal:
                    # §457: windows with no decoration and no handles of their own
                    with (root/'bare.log').open('w') as log:
                        bare_proc = subprocess.Popen([str(args.client.resolve()), 'bare', '180', '150', 'frameless'],
                                                     env=client_env,
                                                     stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                    processes.append(bare_proc)
                    bare = wait(lambda: next((c for c in clients() if c['pid'] == bare_proc.pid), None), 'bare client')
                    xdisplay = json.loads(call('-j', 'breezebars-shadows'))['xwaylandDisplay']
                    xclient = root/'x11-client'
                    subprocess.run(['g++', '-std=c++20', '-O1', str(ROOT/'tests/r6_x11_client.cpp'), '-lxcb', '-o', str(xclient)],
                                   check=True, capture_output=True)
                    xroot = Path(tempfile.mkdtemp(prefix='bwm-r6-nested-', dir='/tmp'))
                    try:
                        with (root/'x11.log').open('w') as log:
                            x11_proc = subprocess.Popen([str(xclient), 'motif'], env=dict(env, DISPLAY=xdisplay, BWM_R6_X11_DISPLAY=xdisplay,
                                                        XDG_CONFIG_HOME=str(xroot)), stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                        processes.append(x11_proc)
                        x11 = wait(lambda: next((c for c in clients() if c['class'] == 'bwm-r6-window'), None), 'X11 client', timeout=20)
                    finally:
                        import shutil
                        shutil.rmtree(xroot, ignore_errors=True)
                    time.sleep(.6)
                    kinds = report_csd()
                    results['universalKinds'] = {'bare': kinds.get(bare['address'], {}).get('kind'), 'x11': kinds.get(x11['address'], {}).get('kind')}
                    bare, x11 = fresh(bare), fresh(x11)
                    bx, by = bare['at']
                    bw, bh = bare['size']
                    drag(bx-5, by+bh/2, -30, 0)
                    after = fresh(bare)
                    results['bareLeft'] = {'before': [[bx, by], [bw, bh]], 'after': [after['at'], after['size']]}
                    assert after['size'][0] >= bw+25 and after['at'][0] <= bx-25, results['bareLeft']
                    bare = after
                    bx, by = bare['at']
                    bw, bh = bare['size']
                    drag(bx+bw+4, by-4, 15, -15)
                    after = fresh(bare)
                    results['bareCorner'] = {'before': [[bx, by], [bw, bh]], 'after': [after['at'], after['size']]}
                    assert after['size'][0] >= bw+10 and after['size'][1] >= bh+10 and after['at'][1] <= by-10, results['bareCorner']
                    bare = after
                    # 15 px out: nothing (empty desktop)
                    drag(bare['at'][0]-15, bare['at'][1]+60, -20, 0)
                    results['bareBeyond'] = {'unchanged': fresh(bare)['size'] == bare['size'] and fresh(bare)['at'] == bare['at']}
                    assert results['bareBeyond']['unchanged'], 'a press 15 px away resized the window'
                    xx, xy = x11['at']
                    xw, xh = x11['size']
                    drag(xx+xw/2, xy+xh+5, 0, 25)
                    after = fresh(x11)
                    results['x11Bottom'] = {'before': [[xx, xy], [xw, xh]], 'after': [after['at'], after['size']]}
                    assert after['size'][1] >= xh+20, results['x11Bottom']
                    drag(xx+xw+5, xy+xh/2, 25, 0)
                    after2 = fresh(x11)
                    results['x11Right'] = {'before': after['size'], 'after': after2['size']}
                    assert after2['size'][0] >= after['size'][0]+20, results['x11Right']
                if args.electron:
                    # §459: Electron frame:false in resize-inset mode (10 px transparent band of its own)
                    profile = root/'electron'
                    profile.mkdir()
                    with (root/'electron.log').open('w') as log:
                        el_proc = subprocess.Popen([str(args.electron.resolve()), '--user-data-dir='+str(profile/'data'),
                                                    '--extensions-dir='+str(profile/'ext'), '--new-window', '--skip-welcome',
                                                    '--disable-workspace-trust'],
                                                   env=dict(client_env, ELECTRON_OZONE_PLATFORM_HINT='wayland'),
                                                   stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                    processes.append(el_proc)
                    frames = lambda: {w['address']: w for w in json.loads(call('-j', 'breezebars-client-frame')).get('windows', [])}
                    el = wait(lambda: next((c for c in clients() if c['class'] == 'antigravity' and c['mapped']), None), 'Electron window', timeout=40)
                    deadline = time.monotonic()+20
                    while time.monotonic() < deadline and frames().get(el['address'], {}).get('mode') != 'resize-inset':
                        time.sleep(.2)
                    # No size rule (it would make the geometry static and opt the window out of client frames)
                    def place(win, x=560, y=300, w=600, h=420):
                        call('dispatch', f'(function() local w = hl.get_window("address:{win["address"]}") '
                             f'hl.dispatch(hl.dsp.window.resize({{ x = {w}, y = {h}, relative = false, window = w }})) '
                             f'hl.dispatch(hl.dsp.window.move({{ x = {x}, y = {y}, relative = false, window = w }})) '
                             f'return hl.dsp.no_op() end)()')
                        time.sleep(.4)
                    place(el)
                    time.sleep(1.5)
                    el = fresh(el)
                    results['electronFrame'] = frames().get(el['address'])
                    results['electronCsd'] = report_csd().get(el['address'])
                    assert (results['electronFrame'] or {}).get('mode') == 'resize-inset', 'Electron window not in resize-inset mode'
                    ex, ey = el['at']
                    ew, eh = el['size']
                    if os.environ.get('BWM_TEST_ELECTRON_HOVER') == '1':
                        # Hover the band (no press): the cursor the client asks for, from its protocol log
                        mark = (root/'electron.log').stat().st_size
                        x0, y0 = el['at']
                        w0, h0 = el['size']
                        for px, py in ((x0+w0+5, y0+h0/2), (x0+w0/2, y0+h0+5), (x0+w0+5, y0+h0+5)):
                            for k in range(4):
                                pointer(f'move {round(px)+k%2} {round(py)} {W} {H}')
                                time.sleep(.12)
                            time.sleep(.3)
                        with (root/'electron.log').open(errors='replace') as log:
                            log.seek(mark)
                            results['electronHoverCursor'] = [l.strip()[:160] for l in log if 'set_shape' in l or 'set_cursor' in l][-12:]
                        results['compositorCursor'] = call('-j', 'cursorpos')
                    if os.environ.get('BWM_TEST_ELECTRON_PROBE') == '1':
                        # Nothing under the probed edges: the fixture windows go to the left
                        if os.environ.get('BWM_TEST_ELECTRON_KEEP_FIXTURES') != '1':
                            place(lower, 0, 40, 220, 200)
                            place(upper, 0, 420, 220, 200)
                        else:
                            # Windows under the corner: who gets the press
                            place(el)
                            snap = lambda: {c['class']: [c['at'], c['size']] for c in clients()}
                            before_all = snap()
                            drag(el['at'][0]-5, el['at'][1]-5, -20, -20)
                            results['electronCornerOverWindows'] = {'before': before_all, 'after': snap(),
                                                                    'active': json.loads(call('-j', 'activewindow')).get('class')}
                        place(el)
                        results['electronProbeOrder'] = [c['class'] for c in clients()]
                        # Which distances from the visible right edge resize (negative: inside the window)
                        probe = {}
                        for edge in os.environ.get('BWM_TEST_ELECTRON_EDGES', 'right,left,bottom').split(','):
                            row = {}
                            for d in (-4, -2, 1, 2, 3, 4, 5, 6, 7, 8, 9, 12):
                                place(el)
                                if os.environ.get('BWM_TEST_ELECTRON_UNFOCUSED') == '1':
                                    call('dispatch', f'(function() hl.dispatch(hl.dsp.focus({{ window = hl.get_window("address:{lower["address"]}") }})) return hl.dsp.no_op() end)()')
                                    time.sleep(.2)
                                cur = fresh(el)
                                (x0, y0), (w0, h0) = cur['at'], cur['size']
                                if edge == 'right':
                                    drag(x0+w0-1+d, y0+h0/2, 20, 0)
                                elif edge == 'left':
                                    drag(x0-d, y0+h0/2, -20, 0)
                                elif edge == 'top':
                                    drag(x0+w0/2, y0-d, 0, -20)
                                elif edge == 'topleft':
                                    drag(x0-d, y0-d, -20, -20)
                                elif edge == 'bottomright':
                                    drag(x0+w0-1+d, y0+h0-1+d, 20, 20)
                                else:
                                    drag(x0+w0/2, y0+h0-1+d, 0, 20)
                                new = fresh(el)
                                row[d] = (new['size'][0]-w0, new['size'][1]-h0) if edge in ('topleft', 'bottomright') else \
                                         (new['size'][1]-h0) if edge in ('bottom', 'top') else (new['size'][0]-w0)
                            probe[edge] = row
                        results['electronProbe'] = probe
                        place(el)
                        # Back where the click test expects them
                        place(lower, *lower['at'], *lower['size'])
                        place(upper, *upper['at'], *upper['size'])
                        el = fresh(el)
                        ex, ey = el['at']
                        ew, eh = el['size']
                    drag(ex+ew+5, ey+eh/2, 30, 0)
                    after = fresh(el)
                    results['electronRight'] = {'before': [[ex, ey], [ew, eh]], 'after': [after['at'], after['size']]}
                    assert after['size'][0] >= ew+25, results['electronRight']
                    el = after
                    ex, ey = el['at']
                    ew, eh = el['size']
                    drag(ex-5, ey+eh/2, -30, 0)
                    after = fresh(el)
                    results['electronLeft'] = {'before': [[ex, ey], [ew, eh]], 'after': [after['at'], after['size']]}
                    assert after['size'][0] >= ew+25 and after['at'][0] <= ex-25, results['electronLeft']
                    el = after
                    ex, ey = el['at']
                    ew, eh = el['size']
                    drag(ex+ew/2, ey+eh+5, 0, 25)
                    after = fresh(el)
                    results['electronBottom'] = {'before': [[ex, ey], [ew, eh]], 'after': [after['at'], after['size']]}
                    assert after['size'][1] >= eh+20, results['electronBottom']
                    os.killpg(el_proc.pid, signal.SIGTERM)
                    time.sleep(.5)
                # Beyond the band (or 8 px with no decoration): the lower window gets the click
                ux, uy = upper['at']
                # Beyond the decoration's band and the universal 10 px band (§457): the lower window gets it
                x, y = (ux-b['left']-max(r['left'], 10)-6, uy+150) if args.decorator else (ux-16, uy+150)
                assert lower['at'][0] < x < lower['at'][0]+lower['size'][0]
                pointer(f'move {round(x)} {round(y)} {mon["width"]} {mon["height"]}')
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
        except (AssertionError, TimeoutError) as error:
            report['error'] = f'{type(error).__name__}: {error}'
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
