#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 BWM
# SPDX-License-Identifier: GPL-2.0-or-later
"""Render the candidate shadow plugin in a disposable nested Hyprland only.

The new compositor window goes to a disposable headless host output. Only that compositor
loads the candidate, during its startup before creating clients. Screenshots contain
only the fixture's terminal/background, are measured, and are deleted on exit.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import shutil
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]


def hypr(*args, instance=None, timeout=5):
    result = subprocess.run(["hyprctl", *(["-i", instance] if instance else []), *args],
        capture_output=True, text=True, timeout=timeout, check=True)
    return result.stdout


def wait(predicate, message, timeout=15):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = predicate()
        if value:
            return value
        time.sleep(.1)
    raise TimeoutError(message)


def snapshot():
    focus = json.loads(hypr("-j", "activewindow"))
    return {"focus": {key: focus.get(key) for key in ("address", "pid")},
        "cursor": json.loads(hypr("-j", "cursorpos")),
        "plugins": json.loads(hypr("-j", "plugin", "list")),
        "monitors": [{k: m.get(k) for k in ("description", "width", "height", "x", "y", "scale", "transform", "reserved", "activeWorkspace")}
            for m in json.loads(hypr("-j", "monitors"))]}


def restore_session(before):
    """Restore test-owned focus only; concurrent user input always wins."""
    cursor = before["cursor"]
    if json.loads(hypr("-j", "cursorpos")) != cursor:
        return
    current=json.loads(hypr('-j','activewindow'))
    if current.get('address') and current.get('class')!='aquamarine':
        return
    focus = before["focus"]
    if focus.get("address") and json.loads(hypr("-j", "activewindow")).get("address") != focus["address"]:
        alive = any(c["address"] == focus["address"] and c["pid"] == focus["pid"] for c in json.loads(hypr("-j", "clients")))
        if alive:
            hypr("dispatch", f'hl.dsp.focus({{window="address:{focus["address"]}"}})')
            time.sleep(.1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--module", type=Path, required=True)
    parser.add_argument("--helper", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--xwayland",action="store_true",help="Exercise SSD and synthetic GTK/Motif hints in the private X server")
    parser.add_argument("--resize-inset",action="store_true",help="Exercise frameless Wayland CSD with 10px resize-only inset (single and subsurface)")
    parser.add_argument("--scale",type=float,default=1.0,help="Monitor scale for the nested Hyprland output (e.g. 1.25)")
    parser.add_argument('--decoration-library',default='org.kde.breeze')
    parser.add_argument('--decoration-theme',default='')
    args = parser.parse_args()
    module, helper = args.module.resolve(), args.helper.resolve()
    if not module.is_file() or not helper.is_file():
        parser.error("Candidate module and helper must already be built")
    from PIL import Image, ImageChops
    before = snapshot()
    parent_clients = json.loads(hypr("-j", "clients"))
    if any(c.get("class") == "aquamarine" for c in parent_clients):
        parser.error("Another nested compositor is open; cannot isolate its parent window")
    dialogs_before = {c["pid"] for c in parent_clients if c.get("class") == "hyprland-dialog"}
    instances = {i["instance"] for i in json.loads(hypr("instances", "-j"))}
    rule = f"bwm-r6-nested-{os.getpid()}"
    processes = []
    rule_added = False
    host_output = f"BWM-R6-HOST-{os.getpid()}"
    host_created = False
    report = {"version": 1, "passed": False, "scope": "nested-Hyprland Wayland OpenGL/output capture, not Plasma visual parity", "xwaylandTested": False}
    with tempfile.TemporaryDirectory(prefix="bwm-r6-nested-") as temporary:
        root = Path(temporary)
        try:
            for folder in ("config", "data", "cache"):
                (root / folder).mkdir(mode=0o700)
            (root / "config/kdeglobals").write_text(Path("/usr/share/color-schemes/BreezeDark.colors").read_text())
            (root / "config/kwinrc").write_text('[org.kde.kdecoration2]\nlibrary='+args.decoration_library+'\ntheme='+args.decoration_theme+'\n')
            if args.decoration_theme.startswith('__aurorae__svg__'):
                name=args.decoration_theme.removeprefix('__aurorae__svg__')
                if Path(name).name!=name:raise ValueError('Invalid native theme name')
                bases=[Path(os.environ.get('XDG_DATA_HOME',Path.home()/'.local/share')),*[Path(p) for p in os.environ.get('XDG_DATA_DIRS','/usr/local/share:/usr/share').split(':') if p]]
                source=next((base/'aurorae/themes'/name for base in bases if (base/'aurorae/themes'/name).is_dir()),None)
                if not source:raise FileNotFoundError('Native Aurorae theme not installed: '+name)
                shutil.copytree(source,root/'data/aurorae/themes'/name)
            report['decoration']={'library':args.decoration_library,'theme':args.decoration_theme}
            config = root / "hyprland.lua"
            config.write_text(f'''hl.monitor({{output="",mode="1280x800",position="0x0",scale={args.scale}}})
hl.config({{misc={{disable_hyprland_logo=true,disable_splash_rendering=true}},animations={{enabled=false}},xwayland={{enabled=false}},
 decoration={{shadow={{enabled=false}},blur={{enabled=false}}}},input={{follow_mouse=0}}}})
hl.window_rule({{name="fixture",match={{class="^bwm-r6-window$"}},float=true,size="500 300",move="220 180",no_shadow=false}})
''')
            if args.xwayland:config.write_text(config.read_text().replace('xwayland={enabled=false}','xwayland={enabled=true}'))
            runtime = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
            env = dict(os.environ, XDG_CONFIG_HOME=str(root / "config"), XDG_DATA_HOME=str(root / "data"),
                XDG_CACHE_HOME=str(root / "cache"), DBUS_SESSION_BUS_ADDRESS="unix:path="+str(root / "no-bus"),
                BWM_DECORATOR_SOCKET=str(root / "deco.sock"))
            for key in ("HYPRLAND_INSTANCE_SIGNATURE", "WAYLAND_SOCKET", "QT_QPA_PLATFORMTHEME", "DISPLAY"):
                env.pop(key, None)
            with (root / "helper.log").open("w") as log:
                processes.append(subprocess.Popen([str(helper), "--socket", str(root / "deco.sock")],
                    env=dict(env, QT_QPA_PLATFORM="offscreen"), stdout=log, stderr=subprocess.STDOUT, start_new_session=True))
            wait(lambda: (root / "deco.sock").exists(), "Disposable decorator socket missing")
            # A hidden parent workspace suppresses frame callbacks. Use a temporary
            # headless host output, as in the R5 fractional-scale checks; physical
            # outputs retain their modes/positions. Capture only the child display.
            hypr("output", "create", "headless", host_output)
            host_created = True
            hypr("eval", 'hl.monitor({output='+json.dumps(host_output)+',mode="1280x800@60",position="20000x20000",scale=1})')
            host_monitor = wait(lambda: next((m for m in json.loads(hypr("-j", "monitors")) if m["name"] == host_output),None), "Host output missing")
            workspace = host_monitor["activeWorkspace"]["id"]
            hypr("eval", f'hl.window_rule({{name="{rule}",match={{class="^aquamarine$"}},workspace="{workspace} silent",no_initial_focus=true}})')
            rule_added = True
            with (root / "hypr.log").open("w") as log:
                nested = subprocess.Popen(["Hyprland", "--config", str(config)], env=env,
                    stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                processes.append(nested)
            instance = wait(lambda: next((i for i in json.loads(hypr("instances", "-j"))
                if i["instance"] not in instances and i["pid"] == nested.pid), None), "Nested compositor did not start")
            signature = instance["instance"]
            wait(lambda: json.loads(hypr("-j", "monitors", instance=signature)), "Nested output missing")
            # Initial module setup in the new disposable compositor, before any client.
            if hypr("plugin", "load", str(module), instance=signature, timeout=45).strip() != "ok":
                raise RuntimeError("Candidate module could not load in the new compositor")
            hypr("eval", "hl.config({plugin={breezebars={enabled=true}}})", instance=signature)
            native_env = dict(env, WAYLAND_DISPLAY=str(runtime / instance["wl_socket"]), HYPRLAND_INSTANCE_SIGNATURE=signature)
            if args.xwayland:
                display=json.loads(hypr('-j','breezebars-shadows',instance=signature))['xwaylandDisplay']
                if not display.startswith(':') or not display[1:].isdigit():raise AssertionError('Private XWayland display missing')
                native_env.update(DISPLAY=display,BWM_R6_X11_DISPLAY=display)
                xclient=root/'xclient'
                subprocess.run(['g++','-std=c++20','-O1',str(ROOT/'tests/r6_x11_client.cpp'),'-lxcb','-o',str(xclient)],check=True,capture_output=True)
            with (root / "client.log").open("w") as log:
                command=[str(xclient),'ssd'] if args.xwayland else ["kitty", "--config", "NONE", "--class", "bwm-r6-window", "--title", "BWM R6 fixture", "-e", "/usr/bin/sleep", "120"]
                processes.append(subprocess.Popen(command, env=native_env,
                    stdout=log, stderr=subprocess.STDOUT, start_new_session=True))
            def decorated():
                state = json.loads(hypr("-j", "breezebars-csd", instance=signature))
                report["lastDecorationState"] = state
                return next((w for w in state["windows"] if w["class"] == "bwm-r6-window" and w["kind"] == "kde"), None)
            view = wait(decorated, "Native decoration never arrived")
            output = json.loads(hypr("-j", "monitors", instance=signature))[0]["name"]

            def capture(name):
                path = root / f"{name}.png"
                time.sleep(.25)
                subprocess.run(["grim", "-o", output, str(path)], env=native_env, check=True, capture_output=True, timeout=10)
                with Image.open(path) as image:
                    return image.convert("RGB")

            client_before = next(w for w in json.loads(hypr("-j", "clients", instance=signature)) if w["class"] == "bwm-r6-window")
            shadow = capture("shadow")
            hypr("eval", 'hl.window_rule({name="fixture-shadow-off",match={class="^bwm-r6-window$"},no_shadow=true})', instance=signature)
            plain = capture("plain")
            client = next(w for w in json.loads(hypr("-j", "clients", instance=signature)) if w["class"] == "bwm-r6-window")
            if any(client[key] != client_before[key] for key in ("pid", "at", "size")):
                raise AssertionError("Fixture identity/geometry changed during shadow comparison")
            x,y = client["at"]; width,height = client["size"]; b = view["borders"]
            sc = args.scale
            frame = (int(round((x-b["left"])*sc)),int(round((y-b["top"])*sc)),int(round((x+width+b["right"])*sc)),int(round((y+height+b["bottom"])*sc)))
            difference = ImageChops.difference(shadow, plain)
            difference.paste((0,0,0), frame)
            affected = sum(any(p) for p in difference.get_flattened_data())
            if affected < 100:
                raise AssertionError(f"No measurable external shadow in GPU output ({affected} changed pixels)")
            report.update(passed=True, nativeDecoration=True, externalShadowChangedPixels=affected,
                externalDifferenceBounds=difference.getbbox(), nestedConfigErrors=hypr("configerrors", instance=signature).strip())
            if report["nestedConfigErrors"]:
                raise AssertionError(report["nestedConfigErrors"])
            if args.xwayland:
                first=processes[-1];os.killpg(first.pid,signal.SIGTERM);first.wait(5)
                hypr('eval','hl.window_rule({name="fixture-shadow-off",match={class="^bwm-r6-window$"},no_shadow=false})',instance=signature)
                for mode,field in (('gtk','gtkFrameExtents'),('gtk-zero','gtkFrameExtents'),('motif','motifNoBorder')):
                    with (root/(mode+'.log')).open('w') as log:
                        child=subprocess.Popen([str(xclient),mode],env=native_env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
                    processes.append(child)
                    def classified():
                        state=json.loads(hypr('-j','breezebars-csd',instance=signature))
                        return next((w for w in state['windows'] if w['pid']==child.pid and w['ready'] and w['observed'][field]),None)
                    record=wait(classified,'X11 hint not observed: '+mode)
                    if record['visible'] or sum(record['borders'].values()):raise AssertionError('Second decoration on '+mode)
                    expected='none' if mode=='gtk' else 'shadow-only'
                    record=wait(lambda:next((w for w in json.loads(hypr('-j','breezebars-csd',instance=signature))['windows'] if w['pid']==child.pid and w['shadow']==expected),None),'Wrong shadow source: '+mode)
                    if mode!='gtk':
                        on=capture(mode+'-on')
                        hypr('eval','hl.window_rule({name="fixture-shadow-off",match={class="^bwm-r6-window$"},no_shadow=true})',instance=signature)
                        off=capture(mode+'-off')
                        delta=ImageChops.difference(on,off);delta.paste((0,0,0),(220,180,720,480))
                        count=sum(any(p) for p in delta.get_flattened_data())
                        if count<100:raise AssertionError('No measured CSD fallback shadow: '+mode)
                        record['measuredExternalPixels']=count
                        hypr('eval','hl.window_rule({name="fixture-shadow-off",match={class="^bwm-r6-window$"},no_shadow=false})',instance=signature)
                    report.setdefault('syntheticX11Hints',[]).append(dict(mode=mode,state=record))
                    os.killpg(child.pid,signal.SIGTERM);child.wait(5)
                report['xwaylandTested']=True
                report['x11ClientOwnedShadowPixelsTested']=False
                with (root/'native.log').open('w') as log:
                    child=subprocess.Popen([str(xclient),'cycle'],env=native_env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
                processes.append(child)
                sequence=[('native','x11-protocol'),('native-alt','x11-protocol'),('removed','shadow-only'),('invalid','shadow-only'),
                    ('restored','x11-protocol'),('atlas-limit','shadow-only'),('oversize','shadow-only'),('freed-pixmap','shadow-only'),('gtk-zero','shadow-only')]
                for index,(name,expected) in enumerate(sequence):
                    if index:os.kill(child.pid,signal.SIGUSR1);time.sleep(.35)
                    record=wait(lambda:next((w for w in json.loads(hypr('-j','breezebars-csd',instance=signature))['windows'] if w['pid']==child.pid and w['ready'] and w['shadow']==expected),None),'Native X11 transition missing: '+name)
                    if record['visible'] or sum(record['borders'].values()):raise AssertionError('Added titlebar in native shadow transition')
                    on=capture('native-'+name+'-on')
                    hypr('eval','hl.window_rule({name="fixture-shadow-off",match={class="^bwm-r6-window$"},no_shadow=true})',instance=signature)
                    off=capture('native-'+name+'-off');delta=ImageChops.difference(on,off);delta.paste((0,0,0),(220,180,720,480))
                    count=sum(any(p) for p in delta.get_flattened_data())
                    if count<100:raise AssertionError('No external X11 shadow pixels: '+name)
                    if name in ('native','native-alt','restored'):
                        # The fixture publishes flat ARGB tiles: check a pixel in the left tile
                        # against premultiplied source-over, using the captured real backdrop.
                        point=(212,260);back=off.getpixel(point);actual=on.getpixel(point)
                        alpha=96 if name=='native-alt' else 144
                        source=(0,0,36) if name=='native-alt' else (0,0,0)
                        expected_pixel=tuple(round(source[n]+back[n]*(255-alpha)/255) for n in range(3))
                        if max(abs(actual[n]-expected_pixel[n]) for n in range(3))>2:
                            raise AssertionError(f'Native X11 pixel changed: {name} {actual} vs {expected_pixel}')
                    report.setdefault('nativeX11Transitions',[]).append(dict(case=name,source=record['shadow'],externalPixels=count))
                    hypr('eval','hl.window_rule({name="fixture-shadow-off",match={class="^bwm-r6-window$"},no_shadow=false})',instance=signature)
                os.kill(child.pid,signal.SIGUSR1)
                wait(lambda:next((w for w in json.loads(hypr('-j','breezebars-csd',instance=signature))['windows'] if w['pid']==child.pid and w['shadow']=='x11-protocol'),None),'Native X11 shadow not restored before destruction')
                os.killpg(child.pid,signal.SIGTERM);child.wait(5)
                wait(lambda:json.loads(hypr('-j','breezebars-shadows',instance=signature))['applied']==0,'Native X11 shadow survived its owner')
                report['x11NativeShadowPixelsTested']=True
                for mode in ('special','override'):
                    with (root/(mode+'.log')).open('w') as log:
                        child=subprocess.Popen([str(xclient),mode],env=native_env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
                    processes.append(child)
                    record=wait(lambda:next((w for w in json.loads(hypr('-j','breezebars-csd',instance=signature))['windows'] if w['pid']==child.pid and w['ready']),None),'Special X11 fixture missing')
                    if record['shadow']!='none' or record['visible']:raise AssertionError('Fallback on unmanaged/special X11 surface')
                    report.setdefault('x11ExcludedTypes',[]).append(mode)
                    os.killpg(child.pid,signal.SIGTERM);child.wait(5)
            if args.resize_inset:
                hypr("eval", "hl.plugin.breezebars.client_frames({enabled=true})", instance=signature)
                hypr("eval", 'hl.window_rule({name="resize-inset-fixture",match={class="^bwm-resize-inset$"},float=true,move="260 200",no_shadow=false})', instance=signature)
                proto_dir = root / "proto"; proto_dir.mkdir()
                xdg_xml = "/usr/share/wayland-protocols/stable/xdg-shell/xdg-shell.xml"
                deco_xml = "/usr/share/wayland-protocols/unstable/xdg-decoration/xdg-decoration-unstable-v1.xml"
                subprocess.run(["wayland-scanner", "client-header", xdg_xml, str(proto_dir / "xdg-shell-client-protocol.h")], check=True)
                subprocess.run(["wayland-scanner", "private-code", xdg_xml, str(proto_dir / "xdg-shell-protocol.c")], check=True)
                subprocess.run(["wayland-scanner", "client-header", deco_xml, str(proto_dir / "xdg-decoration-unstable-v1-client-protocol.h")], check=True)
                subprocess.run(["wayland-scanner", "private-code", deco_xml, str(proto_dir / "xdg-decoration-unstable-v1-protocol.c")], check=True)
                rclient = root / "resize_inset_client"
                subprocess.run(["gcc", "-O1", "-c", str(proto_dir / "xdg-shell-protocol.c"), "-o", str(proto_dir / "xdg-shell.o")], check=True)
                subprocess.run(["gcc", "-O1", "-c", str(proto_dir / "xdg-decoration-unstable-v1-protocol.c"), "-o", str(proto_dir / "xdg-deco.o")], check=True)
                subprocess.run(["g++", "-std=c++20", "-O1", f"-I{proto_dir}", str(ROOT / "tests/resize_inset_client.cpp"),
                    str(proto_dir / "xdg-shell.o"), str(proto_dir / "xdg-deco.o"), "-lwayland-client", "-o", str(rclient)], check=True)
                BLUE = (42, 111, 151)
                def pdist(a, b): return max(abs(a[i] - b[i]) for i in range(3))
                for mode in ("single", "subsurface"):
                    with (root / f"resize-{mode}.log").open("w") as log:
                        child = subprocess.Popen([str(rclient), mode], env=native_env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                    processes.append(child)
                    cf = wait(lambda: next((w for w in json.loads(hypr("-j", "breezebars-client-frame", instance=signature)).get("windows", [])
                        if w["pid"] == child.pid and w.get("mode") == "resize-inset"), None), f"Resize-inset mode not detected: {mode}")
                    cf_meta = json.loads(hypr("-j", "breezebars-client-frame", instance=signature))
                    if (cf_meta.get("resizeInsetVersion") or 0) < 2:
                        raise AssertionError(f"Missing resizeInsetVersion>=2: {cf_meta}")
                    if not cf.get("opaqueCorners"):
                        raise AssertionError(f"Expected opaqueCorners=true for {mode}: {cf}")
                    csd_rec = wait(lambda: next((w for w in json.loads(hypr("-j", "breezebars-csd", instance=signature))["windows"]
                        if w["pid"] == child.pid and w["ready"] and w["shadow"] == "shadow-only"), None), f"Expected shadow-only for {mode}")
                    if csd_rec["visible"] or sum(csd_rec["borders"].values()):
                        raise AssertionError(f"Unexpected server bar on resize-inset {mode}")
                    cl = next(c for c in json.loads(hypr("-j", "clients", instance=signature)) if c["pid"] == child.pid)
                    cx, cy = int(cl["at"][0]), int(cl["at"][1]); cw, ch = int(cl["size"][0]), int(cl["size"][1])
                    if (cw, ch) != (400, 280):
                        raise AssertionError(f"Wrong window size for {mode}: {(cw, ch)}")
                    on = capture(f"resize-{mode}-on")
                    hypr("eval", 'hl.window_rule({name="resize-inset-shadow-off",match={class="^bwm-resize-inset$"},no_shadow=true})', instance=signature)
                    off = capture(f"resize-{mode}-off")
                    hypr("eval", 'hl.window_rule({name="resize-inset-shadow-off",match={class="^bwm-resize-inset$"},no_shadow=false})', instance=signature)
                    px, py = int(round(cx * sc)), int(round(cy * sc))
                    pw, ph = int(round(cw * sc)), int(round(ch * sc))
                    # Alignment: interior edges match BLUE; outside does not.
                    inner = off.getpixel((px + int(round(12 * sc)), py + int(round(12 * sc))))
                    left_in = off.getpixel((px + 2, py + ph // 2))
                    right_in = off.getpixel((px + pw - 3, py + ph // 2))
                    left_out = off.getpixel((px - 3, py + ph // 2))
                    if pdist(inner, BLUE) > 2 or pdist(left_in, BLUE) > 2 or pdist(right_in, BLUE) > 2:
                        raise AssertionError(f"Content misaligned/missing in {mode}: inner={inner} left={left_in} right={right_in}")
                    if pdist(left_out, BLUE) < 40:
                        raise AssertionError(f"Inset leaked outside frame in {mode}: left_out={left_out}")
                    # Rounded corners: all 4 outer corners clipped to background (not BLUE).
                    corners = {
                        "tl": off.getpixel((px, py)),
                        "tr": off.getpixel((px + pw - 1, py)),
                        "bl": off.getpixel((px, py + ph - 1)),
                        "br": off.getpixel((px + pw - 1, py + ph - 1)),
                    }
                    for cname, cpx in corners.items():
                        if pdist(cpx, BLUE) < 40:
                            raise AssertionError(f"Corner {cname} remained square in {mode}: {cpx} vs BLUE {BLUE}")
                    # External shadow from active KDecoration theme.
                    delta = ImageChops.difference(on, off)
                    delta.paste((0, 0, 0), (px, py, px + pw, py + ph))
                    ext_px = sum(any(p) for p in delta.get_flattened_data())
                    if ext_px < 100:
                        raise AssertionError(f"No external theme shadow measured for {mode}: {ext_px}")
                    report.setdefault("resizeInsetCases", []).append({
                        "mode": mode, "size": [cw, ch], "clientFrame": cf,
                        "shadowSource": csd_rec["shadow"], "corners": {k: list(v) for k, v in corners.items()},
                        "externalShadowPixels": ext_px,
                    })
                    os.killpg(child.pid, signal.SIGTERM); child.wait(5)
        except Exception as error:
            report.update(passed=False,error=str(error))
            report["nestedLogTail"] = (root / "hypr.log").read_text(errors="replace")[-2500:] if (root / "hypr.log").exists() else ""
            for name in ("client", "helper"):
                report[name+"LogTail"] = (root / f"{name}.log").read_text(errors="replace")[-1200:] if (root / f"{name}.log").exists() else ""
        finally:
            for process in reversed(processes):
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(5)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL); process.wait(5)
            if host_created:
                hypr("output", "remove", host_output)
            # Retire the temporary rule as prescribed in AGENTS.md.
            if rule_added:
                hypr("reload")
                time.sleep(.5)
            # A blocked nested client can cause its parent to launch an unresponsive
            # application dialog outside the fixture process group. Retire only new
            # dialogs that explicitly name this test's aquamarine backend.
            for client in json.loads(hypr("-j", "clients")):
                if client.get("class") != "hyprland-dialog" or client["pid"] in dialogs_before:
                    continue
                try:
                    argv = Path(f'/proc/{client["pid"]}/cmdline').read_bytes().split(b'\0')
                    if any(b'An application aquamarine - WAYLAND-1 - aquamarine is not responding.' in arg for arg in argv):
                        os.kill(client["pid"], signal.SIGTERM)
                except (ProcessLookupError, FileNotFoundError):
                    pass
            time.sleep(.1)
            restore_session(before)
    after = snapshot()
    report["sessionUnchanged"] = after == before
    report["sessionDifferences"] = [key for key in before if before[key] != after[key]]
    report["cleanupVerified"] = {i["instance"] for i in json.loads(hypr("instances", "-j"))} <= instances
    report["sessionConfigErrors"] = hypr("configerrors").strip()
    report['renderChecksPassed']=report['passed']
    report["passed"] = report["passed"] and report["sessionUnchanged"] and report["cleanupVerified"] and not report["sessionConfigErrors"]
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(report,ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
