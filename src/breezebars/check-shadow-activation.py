#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 BWM
# SPDX-License-Identifier: GPL-2.0-or-later
"""Shadow-only CSD windows and KWin-style deactivation, in a disposable nested Hyprland only.

Checks, with the real bwm-decorator and the candidate breezebars:
  * a server-side window keeps its KDecoration shadow ("kde");
  * a client-side window (no title bar) gets the same theme shadow ("shadow-only");
  * the unfocused window casts the weaker inactive shadow (Breeze: half strength);
  * a layer surface holding the keyboard (rofi, like a launcher) deactivates the focused
    window: breezebars reports active=false and its shadow weakens; it recovers after.
The compositor window goes to a temporary headless host output; only the nested display is
captured, the captures are measured in memory and deleted with the temporary folder.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time

BG = (208, 208, 208)
HERE = Path(__file__).resolve().parent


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
    cursor = before["cursor"]
    if json.loads(hypr("-j", "cursorpos")) != cursor:
        hypr("dispatch", f'hl.dsp.cursor.move({{x={cursor["x"]},y={cursor["y"]}}})')
    focus = before["focus"]
    if focus.get("address") and json.loads(hypr("-j", "activewindow")).get("address") != focus["address"]:
        if any(c["address"] == focus["address"] and c["pid"] == focus["pid"] for c in json.loads(hypr("-j", "clients"))):
            hypr("dispatch", f'hl.dsp.focus({{window="address:{focus["address"]}"}})')
            time.sleep(.1)


def darkness(image, box):
    """Mean darkening against the background below a window (the strongest shadow side)."""
    x0, y0, x1, y1 = box
    total = count = 0
    for y in range(y0, y1):
        for x in range(x0, x1, 2):
            r, g, b = image.getpixel((x, y))
            total += sum(BG) / 3 - (r + g + b) / 3
            count += 1
    return total / max(1, count)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--module", type=Path, required=True)
    parser.add_argument("--helper", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--aurorae", help="Aurorae theme (in ~/.local/share/aurorae/themes) instead of Breeze")
    parser.add_argument("--x11", action="store_true",
        help="Also map an X11 window without decorations (Motif) and record its rounding")
    parser.add_argument("--expect-csd-rounding", type=int,
        help="Hyprland rounding expected on the shadow-only window (the radius the theme draws)")
    args = parser.parse_args()
    module, helper = args.module.resolve(), args.helper.resolve()
    if not module.is_file() or not helper.is_file():
        parser.error("Candidate module and helper must already be built")
    from PIL import Image
    before = snapshot()
    parent_clients = json.loads(hypr("-j", "clients"))
    if any(c.get("class") == "aquamarine" for c in parent_clients):
        parser.error("Another nested compositor is open; cannot isolate its parent window")
    instances = {i["instance"] for i in json.loads(hypr("instances", "-j"))}
    rule = f"bwm-shadow-activation-{os.getpid()}"
    host_output = f"BWM-SHADOW-HOST-{os.getpid()}"
    processes, rule_added, host_created = [], False, False
    report = {"version": 1, "passed": False, "scope": "nested Hyprland, real bwm-decorator, Breeze defaults"}
    # tests/r6_x11_client.cpp only runs under its own private configuration root.
    with tempfile.TemporaryDirectory(prefix="bwm-r6-nested-shadow-" if args.x11 else "bwm-shadow-act-",
                                     dir="/tmp" if args.x11 else None) as temporary:
        root = Path(temporary)
        try:
            for folder in ("config", "data", "cache"):
                (root / folder).mkdir(mode=0o700)
            (root / "config/kdeglobals").write_text(Path("/usr/share/color-schemes/BreezeDark.colors").read_text())
            if args.aurorae:
                import shutil
                source = Path.home() / ".local/share/aurorae/themes" / args.aurorae
                shutil.copytree(source, root / "data/aurorae/themes" / args.aurorae)
                (root / "config/kwinrc").write_text("[org.kde.kdecoration2]\nlibrary=org.kde.kwin.aurorae\n"
                                                    f"theme=__aurorae__svg__{args.aurorae}\n")
                report["scope"] = f"nested Hyprland, real bwm-decorator, Aurorae {args.aurorae}"
            else:
                (root / "config/kwinrc").write_text("[org.kde.kdecoration2]\nlibrary=org.kde.breeze\n")
            config = root / "hyprland.lua"
            config.write_text('''hl.monitor({output="",mode="1280x800",position="0x0",scale=1})
hl.config({misc={disable_hyprland_logo=true,disable_splash_rendering=true,background_color=0xffd0d0d0},
 animations={enabled=false},xwayland={enabled=false},
 decoration={shadow={enabled=false},blur={enabled=false},rounding=0},input={follow_mouse=0}})
hl.window_rule({name="ssd",match={class="^bwm-ssd$"},float=true,size="420 260",move="80 160"})
hl.window_rule({name="csd",match={class="^bwm-csd$"},float=true,size="420 260",move="700 160"})
hl.window_rule({name="x11",match={class="^bwm-r6-window$"},float=true,size="300 200",move="80 500"})
''')
            if args.x11:
                config.write_text(config.read_text().replace("xwayland={enabled=false}", "xwayland={enabled=true}"))
            runtime = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
            env = dict(os.environ, XDG_CONFIG_HOME=str(root / "config"), XDG_DATA_HOME=str(root / "data"),
                XDG_CACHE_HOME=str(root / "cache"), DBUS_SESSION_BUS_ADDRESS="unix:path=" + str(root / "no-bus"),
                BWM_DECORATOR_SOCKET=str(root / "deco.sock"))
            for key in ("HYPRLAND_INSTANCE_SIGNATURE", "WAYLAND_SOCKET", "QT_QPA_PLATFORMTHEME", "DISPLAY"):
                env.pop(key, None)
            with (root / "helper.log").open("w") as log:
                processes.append(subprocess.Popen([str(helper), "--socket", str(root / "deco.sock")],
                    env=dict(env, QT_QPA_PLATFORM="offscreen"), stdout=log, stderr=subprocess.STDOUT, start_new_session=True))
            wait(lambda: (root / "deco.sock").exists(), "Disposable decorator socket missing")
            hypr("output", "create", "headless", host_output)
            host_created = True
            hypr("eval", 'hl.monitor({output=' + json.dumps(host_output) + ',mode="1280x800@60",position="20000x20000",scale=1})')
            host = wait(lambda: next((m for m in json.loads(hypr("-j", "monitors")) if m["name"] == host_output), None), "Host output missing")
            hypr("eval", f'hl.window_rule({{name="{rule}",match={{class="^aquamarine$"}},workspace="{host["activeWorkspace"]["id"]} silent",no_initial_focus=true}})')
            rule_added = True
            with (root / "hypr.log").open("w") as log:
                nested = subprocess.Popen(["Hyprland", "--config", str(config)], env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                processes.append(nested)
            instance = wait(lambda: next((i for i in json.loads(hypr("instances", "-j"))
                if i["instance"] not in instances and i["pid"] == nested.pid), None), "Nested compositor did not start")
            sig = instance["instance"]
            wait(lambda: json.loads(hypr("-j", "monitors", instance=sig)), "Nested output missing")
            if hypr("plugin", "load", str(module), instance=sig, timeout=45).strip() != "ok":
                raise RuntimeError("Candidate module could not load in the new compositor")
            hypr("eval", "hl.config({plugin={breezebars={enabled=true}}})", instance=sig)
            nenv = dict(env, WAYLAND_DISPLAY=str(runtime / instance["wl_socket"]), HYPRLAND_INSTANCE_SIGNATURE=sig)
            for cls, extra in (("bwm-ssd", []), ("bwm-csd", ["-o", "hide_window_decorations=yes"])):
                with (root / f"{cls}.log").open("w") as log:
                    processes.append(subprocess.Popen(["kitty", "--config", "NONE", *extra, "--class", cls, "-e", "/usr/bin/sleep", "120"],
                        env=nenv, stdout=log, stderr=subprocess.STDOUT, start_new_session=True))

            def state(cls):
                data = json.loads(hypr("-j", "breezebars-csd", instance=sig))
                report["lastDecorationState"] = data
                return next((w for w in data["windows"] if w["class"] == cls), None)

            def client(cls):
                return next(w for w in json.loads(hypr("-j", "clients", instance=sig)) if w["class"] == cls)

            def focus(cls):
                hypr("dispatch", f'hl.dsp.focus({{window="class:^{cls}$"}})', instance=sig)

            output = json.loads(hypr("-j", "monitors", instance=sig))[0]["name"]

            def capture(name):
                path = root / f"{name}.png"
                time.sleep(.6)  # Breeze animates the shadow strength over ~100 ms
                subprocess.run(["grim", "-o", output, str(path)], env=nenv, check=True, capture_output=True, timeout=10)
                with Image.open(path) as image:
                    return image.convert("RGB")

            def band(cls):
                c = client(cls)
                (x, y), (w, h) = c["at"], c["size"]
                return (x + 30, y + h + 4, x + w - 30, y + h + 28)

            wait(lambda: (s := state("bwm-ssd")) and s["kind"] == "kde" and s["shadow"] == "kde", "SSD decoration/shadow never arrived")
            if args.x11:
                display = json.loads(hypr("-j", "breezebars-shadows", instance=sig))["xwaylandDisplay"]
                xclient = root / "x11-client"
                subprocess.run(["g++", "-std=c++20", "-O1", str(HERE.parents[1] / "tests/r6_x11_client.cpp"), "-lxcb", "-o", str(xclient)],
                               check=True, capture_output=True)
                with (root / "x11.log").open("w") as log:
                    processes.append(subprocess.Popen([str(xclient), "motif"], env=dict(nenv, DISPLAY=display, BWM_R6_X11_DISPLAY=display),
                        stdout=log, stderr=subprocess.STDOUT, start_new_session=True))
                wait(lambda: (s := state("bwm-r6-window")) and s["kind"] == "none", "X11 frameless window never arrived", 20)
            focus("bwm-csd")
            csd = wait(lambda: (s := state("bwm-csd")) and s["shadow"] == "shadow-only" and s["active"] and s, "CSD shadow-only never arrived", 20)
            if csd["visible"] or sum(csd["borders"].values()):
                raise AssertionError("Shadow-only window got a title bar or reserved borders")
            ssd = state("bwm-ssd")
            if ssd["active"]:
                raise AssertionError("Unfocused SSD window reported active")
            shot = capture("csd-focused")
            report["csdFocused"] = {"csd": darkness(shot, band("bwm-csd")), "ssd": darkness(shot, band("bwm-ssd"))}

            focus("bwm-ssd")
            wait(lambda: state("bwm-ssd")["active"] and not state("bwm-csd")["active"], "Focus swap not reflected")
            shot = capture("ssd-focused")
            report["ssdFocused"] = {"csd": darkness(shot, band("bwm-csd")), "ssd": darkness(shot, band("bwm-ssd"))}

            # A keyboard-exclusive layer, like the launcher: KWin makes it the active window.
            with (root / "rofi.log").open("w") as log:
                rofi = subprocess.Popen(["rofi", "-dmenu", "-no-config", "-p", "bwm", "-theme-str",
                    "window {location: north west; anchor: north west; width: 160px;} listview {lines: 1;}"], env=nenv, stdin=subprocess.PIPE,
                    stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                processes.append(rofi)
            wait(lambda: any(l.get("namespace") == "rofi" for m in json.loads(hypr("-j", "layers", instance=sig)).values()
                for lv in m["levels"].values() for l in lv), "Launcher layer never mapped")
            wait(lambda: not state("bwm-ssd")["active"], "Window stayed active while a layer held the keyboard")
            focused_window = json.loads(hypr("-j", "activewindow", instance=sig)).get("class")
            shot = capture("layer-open")
            report["layerOpen"] = {"csd": darkness(shot, band("bwm-csd")), "ssd": darkness(shot, band("bwm-ssd")),
                "hyprlandFocusedWindow": focused_window}
            os.killpg(rofi.pid, signal.SIGTERM)
            rofi.wait(5)
            wait(lambda: state("bwm-ssd")["active"], "Window did not get activation back after the layer closed")
            shot = capture("layer-closed")
            report["layerClosed"] = {"csd": darkness(shot, band("bwm-csd")), "ssd": darkness(shot, band("bwm-ssd"))}

            hypr("eval", 'hl.window_rule({name="off",match={class="^bwm-csd$"},no_shadow=true})', instance=sig)
            shot = capture("csd-off")
            report["csdNoShadowRule"] = darkness(shot, band("bwm-csd"))

            def rounding(cls):
                out = hypr("getprop", "address:" + client(cls)["address"], "rounding", instance=sig).strip()
                return int(out.split()[-1]) if out.split() and out.split()[-1].lstrip("-").isdigit() else None
            hypr("eval", 'hl.window_rule({name="off",match={class="^bwm-csd$"},no_shadow=false})', instance=sig)
            report["rounding"] = {"csd": rounding("bwm-csd"), "ssd": rounding("bwm-ssd")}
            if args.x11:
                report["rounding"]["x11"] = rounding("bwm-r6-window")
            cf, sf, lo, lc = report["csdFocused"], report["ssdFocused"], report["layerOpen"], report["layerClosed"]
            checks = {
                "csdShadowVisible": cf["csd"] > 4,
                "ssdShadowVisible": sf["ssd"] > 4,
                "csdActiveStronger": cf["csd"] > 1.3 * sf["csd"],
                "ssdActiveStronger": sf["ssd"] > 1.3 * cf["ssd"],
                "layerWeakensFocused": abs(lo["ssd"] - cf["ssd"]) < 0.15 * cf["ssd"],
                "layerKeepsHyprlandFocus": lo["hyprlandFocusedWindow"] == "bwm-ssd",
                "closingRestores": abs(lc["ssd"] - sf["ssd"]) < 0.15 * sf["ssd"],
                "noShadowRuleWins": report["csdNoShadowRule"] < 1,
            }
            if args.expect_csd_rounding is not None:
                checks["csdRoundingFollowsFrame"] = report["rounding"]["csd"] == args.expect_csd_rounding
                if args.x11:
                    checks["x11RoundingFollowsFrame"] = report["rounding"]["x11"] == args.expect_csd_rounding
            report["checks"] = checks
            report["nestedConfigErrors"] = hypr("configerrors", instance=sig).strip()
            report["passed"] = all(checks.values()) and not report["nestedConfigErrors"]
        except Exception as error:
            report.update(passed=False, error=str(error))
            report["nestedLogTail"] = (root / "hypr.log").read_text(errors="replace")[-2500:] if (root / "hypr.log").exists() else ""
        finally:
            for process in reversed(processes):
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(5)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait(5)
            if host_created:
                hypr("output", "remove", host_output)
            if rule_added:
                hypr("reload")
                time.sleep(.5)
            restore_session(before)
    after = snapshot()
    report["sessionUnchanged"] = after == before
    report["sessionDifferences"] = [key for key in before if before[key] != after[key]]
    report["cleanupVerified"] = {i["instance"] for i in json.loads(hypr("instances", "-j"))} <= instances
    report["sessionConfigErrors"] = hypr("configerrors").strip()
    report["passed"] = report["passed"] and report["cleanupVerified"] and not report["sessionConfigErrors"]
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: report.get(k) for k in ("passed", "checks", "csdFocused", "ssdFocused", "layerOpen", "layerClosed", "csdNoShadowRule", "error", "sessionDifferences")}, ensure_ascii=False, indent=1))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
