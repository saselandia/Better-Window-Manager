#!/usr/bin/env bash
""":":
exec python3 "$0" "$@"
"""
import os
import sys
import json
import argparse
import subprocess
import fcntl
import hashlib
import tempfile
from contextlib import contextmanager
from pathlib import Path

CONFIG_PATH = os.path.expanduser("~/.config/hypr/modules/monitors.lua")
WORKSPACE_RULES_PATH = os.path.expanduser("~/.config/hypr/workspace_rules.json")
LAYOUT_PATH = os.path.expanduser("~/.config/hypr/monitors_layout.json")

def transient_output(m):
    """Emergency/test outputs are not a durable physical display configuration."""
    name = m.get("name", "")
    return name == "FALLBACK" or name.startswith(("BWM-", "HEADLESS-", "WL-", "WAYLAND-"))


@contextmanager
def config_lock():
    # Separate locks for separate configurations: fixtures never lock the live profile.
    key = hashlib.sha256(os.path.realpath(LAYOUT_PATH).encode()).hexdigest()[:20]
    runtime = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    path = os.path.join(runtime, f"bwm-monitors-{os.getuid()}-{key}.lock")
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600)
    try:
        if os.fstat(fd).st_uid != os.getuid():
            raise PermissionError("El bloqueo de pantallas pertenece a otro usuario")
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def atomic_text(path, text):
    target = Path(path).resolve()
    if target.exists() and target.read_text(encoding="utf-8") == text:
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix="." + target.name + ".", dir=target.parent)
    try:
        os.fchmod(fd, target.stat().st_mode & 0o777 if target.exists() else 0o644)
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(text)
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return True


def load_workspace_config():
    if os.path.exists(WORKSPACE_RULES_PATH):
        try:
            with open(WORKSPACE_RULES_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"primary_monitor": "DP-2", "monitor_workspaces": {"DP-1": "10", "DP-2": "1-9"}}

def save_workspace_config(cfg):
    atomic_text(WORKSPACE_RULES_PATH, json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")

def load_layout_config():
    if os.path.exists(LAYOUT_PATH):
        try:
            with open(LAYOUT_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}  # No saved devices: never invent another machine's physical layout.

def save_layout_config(layout):
    atomic_text(LAYOUT_PATH, json.dumps(layout, indent=2, ensure_ascii=False) + "\n")

def monitor_selector(m):
    desc = (m.get("description") or "").strip()
    return f"desc:{desc}" if desc else m.get("name", "")

def get_monitor_brightness(m_name):
    try:
        cmd = ["omarchy-brightness-display", "--monitor", m_name]
        out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL, timeout=1.5).decode("utf-8").strip()
        val = int(out)
        return max(0, min(100, val))
    except Exception:
        return 100

def set_monitor_brightness(m_name, percent):
    percent = max(1, min(100, int(percent)))
    try:
        cmd = ["omarchy-brightness-display", "--no-osd", "--monitor", m_name, f"{percent}%"]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2)
        return True
    except Exception:
        return False

def get_nightlight_state():
    try:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        nl_py = os.path.join(script_dir, "nightlight.py")
        if os.path.exists(nl_py):
            out = subprocess.check_output(["python3", nl_py, "--status"], stderr=subprocess.DEVNULL, timeout=1).decode("utf-8")
            return json.loads(out)
    except Exception:
        pass
    return {"enabled": False, "temperature": 4000}

def get_monitors(with_brightness=False):
    try:
        out = subprocess.check_output(["hyprctl", "monitors", "all", "-j"], stderr=subprocess.DEVNULL).decode("utf-8")
        data = json.loads(out)
    except Exception as e:
        return []

    ws_cfg = load_workspace_config()
    layout_cfg = load_layout_config()
    primary_name = ws_cfg.get("primary_monitor", "DP-2")
    monitor_workspaces = ws_cfg.get("monitor_workspaces", {})

    connected_names = [value for m in data for value in (m.get("name"), monitor_selector(m))]
    # Hyprland reports `mirrorOf` as "none" or the mirrored monitor (name or id); the editors
    # identify screens by description, so hand that over
    description_of = {}
    for m in data:
        description_of[str(m.get("name"))] = m.get("description", "")
        description_of[str(m.get("id"))] = m.get("description", "")
    if primary_name not in connected_names and connected_names:
        primary_name = "DP-2" if "DP-2" in connected_names else connected_names[0]

    result = []
    for m in data:
        m_name = m.get("name", "")
        m_desc = m.get("description", "")
        sel = monitor_selector(m)
        saved = layout_cfg.get(sel) or layout_cfg.get(m_name) or {}

        modes = m.get("availableModes", [])
        res_map = {}
        for mode in modes:
            if "@" in mode:
                res, hz_str = mode.split("@", 1)
                hz_val = hz_str.replace("Hz", "").strip()
                try:
                    hz_float = round(float(hz_val), 1)
                    if res not in res_map:
                        res_map[res] = []
                    if hz_float not in res_map[res]:
                        res_map[res].append(hz_float)
                except Exception:
                    pass

        for r in res_map:
            res_map[r].sort(reverse=True)

        res_list = sorted(list(res_map.keys()), key=lambda r: int(r.split("x")[0]) * int(r.split("x")[1]), reverse=True)

        cur_w = m.get("width") or saved.get("width", 1920)
        cur_h = m.get("height") or saved.get("height", 1080)
        cur_res = f"{cur_w}x{cur_h}"
        if cur_res not in res_list and cur_res:
            res_list.insert(0, cur_res)
            res_map[cur_res] = [round(float(m.get("refreshRate") or saved.get("refreshRate", 60.0)), 1)]

        is_prim = (primary_name in (m_name, sel))
        assigned_ws = monitor_workspaces.get(sel, monitor_workspaces.get(m_name, "1-9" if is_prim else "10"))

        # Position preservation
        cur_x = m.get("x", 0)
        cur_y = m.get("y", 0)
        if cur_x == 0 and cur_y == 0 and saved:
            cur_x = saved.get("x", 0)
            cur_y = saved.get("y", 0)

        cur_scale = m.get("scale", 1.0)
        if cur_scale == 1.0 and saved.get("scale"):
            cur_scale = saved.get("scale")

        cur_transform = m.get("transform", 0)
        if cur_transform == 0 and saved.get("transform"):
            cur_transform = saved.get("transform")

        b_val = 100
        if with_brightness and not m.get("disabled", False):
            b_val = get_monitor_brightness(m_name)

        result.append({
            "id": m.get("id", 0),
            "name": m_name,
            "description": m_desc,
            "model": m.get("model", "") or m_name,
            "make": m.get("make", ""),
            "width": cur_w,
            "height": cur_h,
            "refreshRate": round(float(m.get("refreshRate") or saved.get("refreshRate", 60.0)), 1),
            "x": cur_x,
            "y": cur_y,
            "scale": cur_scale,
            "transform": cur_transform,
            "focused": m.get("focused", False),
            "disabled": m.get("disabled", False),
            "mirrorOf": description_of.get(str(m.get("mirrorOf")), "") if str(m.get("mirrorOf", "none")) != "none" else "",
            "is_primary": is_prim,
            "workspaces": assigned_ws,
            "resolutions": res_list,
            "modesMap": res_map,
            "availableModes": modes,
            "brightness": b_val
        })
    return result

def parse_workspace_range(ws_str):
    parts = []
    for item in ws_str.split(","):
        item = item.strip()
        if not item:
            continue
        if "-" in item:
            try:
                start, end = item.split("-", 1)
                for x in range(int(start), int(end) + 1):
                    parts.append(x)
            except Exception:
                pass
        else:
            try:
                parts.append(int(item))
            except Exception:
                pass
    return parts

def mirror_source(monitors, m):
    """The monitor `m` duplicates, or None: it must exist, be on, be another screen and not be a copy itself."""
    wanted = m.get("mirrorOf") or ""
    if not wanted or m.get("disabled"):
        return None
    for other in monitors:
        if other is m or other.get("description") != wanted and monitor_selector(other) != wanted:
            continue
        if other.get("disabled") or other.get("mirrorOf"):
            return None
        return other
    return None

def sanitize_mirrors(monitors):
    """Drops a duplication that cannot work (the screen it copies is off, missing or a copy itself) and
    keeps the rest; what a mirror copies is stored as the description of that screen."""
    for m in monitors:
        source = mirror_source(monitors, m)
        m["mirrorOf"] = source.get("description", "") if source else ""
    # a screen that is copied cannot also be a copy: sources are resolved once more after clearing
    for m in monitors:
        source = mirror_source(monitors, m)
        m["mirrorOf"] = source.get("description", "") if source else ""
    return monitors

def set_mirror(monitors, screen, source):
    """Makes `screen` a copy of `source` (a monitor dict) or, with None, an independent screen again.
    A copy owns no workspaces: when it held 1-9 they go to the screen it copies."""
    if source is None:
        screen["mirrorOf"] = ""
        if not screen.get("workspaces"):
            screen["workspaces"] = "10"
        return
    if source is screen:
        raise ValueError("Una pantalla no puede duplicarse a sí misma")
    if source.get("disabled") or screen.get("disabled"):
        raise ValueError("Las dos pantallas deben estar activas")
    if source.get("mirrorOf"):
        raise ValueError("La pantalla elegida ya es una copia de otra")
    if any(o is not screen and (o.get("mirrorOf") or "") in (screen.get("description"), monitor_selector(screen)) for o in monitors):
        raise ValueError("Otra pantalla ya duplica a esta")
    if screen.get("is_primary") or screen.get("workspaces") == "1-9":
        for o in monitors:
            o["is_primary"] = o is source
        source["workspaces"] = "1-9"
    screen["mirrorOf"] = source.get("description", "")
    screen["is_primary"] = False
    screen["workspaces"] = ""

def stored_monitor(selector, saved):
    result = dict(saved)
    result["description"] = selector.removeprefix("desc:") if selector.startswith("desc:") else ""
    result.setdefault("name", selector)
    return result


def write_monitors_lua(monitors):
    with config_lock():
        return _write_monitors_lua(monitors)


def _write_monitors_lua(monitors):
    monitors = [m for m in monitors if not transient_output(m)]
    if not monitors:
        return False  # Never replace the physical profile with emergency FALLBACK.
    ws_cfg = load_workspace_config()
    layout_cfg = load_layout_config()
    # Disconnected displays retain their exact rules. A partial/empty live snapshot
    # must not erase the layout needed when they reconnect.
    combined = {selector: stored_monitor(selector, saved) for selector, saved in layout_cfg.items()
                if isinstance(saved, dict) and not transient_output(stored_monitor(selector, saved))}
    for m in monitors:
        combined[monitor_selector(m)] = m
    configured = list(combined.values())
    sanitize_mirrors(configured)
    for m in configured:
        if m.get("mirrorOf"):
            m["is_primary"] = False
    active_monitors = [m for m in configured if not m.get("disabled") and not m.get("mirrorOf")]
    primary_candidate = next((monitor_selector(m) for m in monitors
                              if m.get("is_primary") and not m.get("disabled") and not m.get("mirrorOf")), None)
    previous = ws_cfg.get("primary_monitor", "DP-2")
    # Migrate legacy connectors using the connected displays, never a disconnected
    # old screen whose DP-N may now belong to another device.
    primary = next((monitor_selector(m) for m in monitors if previous in (m.get("name"), monitor_selector(m))), previous)
    active_selectors = {monitor_selector(m) for m in active_monitors}
    if primary_candidate:
        primary = primary_candidate
    elif primary not in active_selectors:
        preferred = next((m for m in monitors if m.get("workspaces") == "1-9" and not m.get("disabled") and not m.get("mirrorOf")), None)
        primary = monitor_selector(preferred or active_monitors[0]) if active_monitors else primary
    ws_cfg["primary_monitor"] = primary
    assignments = ws_cfg.setdefault("monitor_workspaces", {})
    for m in monitors:
        if m.get("disabled") or m.get("mirrorOf"):
            continue
        selector = monitor_selector(m)
        assignments[selector] = str(m.get("workspaces") or assignments.get(selector) or
                                    assignments.get(m["name"]) or ("1-9" if selector == primary else "10")).strip()
    save_workspace_config(ws_cfg)

    for m in monitors:
        selector = monitor_selector(m)
        layout_cfg[selector] = {key: m.get(key, default) for key, default in (
            ("name", selector), ("x", 0), ("y", 0), ("width", 1920), ("height", 1080),
            ("refreshRate", 60.0), ("scale", 1.0), ("transform", 0), ("disabled", False), ("mirrorOf", ""))}
    save_layout_config(layout_cfg)
    monitors = configured

    lines = [
        "------------------",
        "---- MONITORS ----",
        "------------------",
        "",
        "-- Archivo gestionado automáticamente por Quickshell Display Settings",
        "-- See https://wiki.hypr.land/Configuring/Basics/Monitors/",
        "-- Por descripción (desc:), no por conector: los nombres DP-N cambian si cambia el orden",
        "-- en que arrancan las GPU (iGPU AMD / NVIDIA) y entonces las reglas caen en el monitor equivocado.",
        "",
    ]

    for m in monitors:
        sel = monitor_selector(m)
        if m.get("disabled"):
            lines.append(f'hl.monitor({{ output = "{sel}", mode = "disable" }})')
            continue

        name = m.get("name")
        w = m.get("width", 1920)
        h = m.get("height", 1080)
        hz = m.get("refreshRate", 60.0)
        x = m.get("x", 0)
        y = m.get("y", 0)
        scale = m.get("scale", 1.0)
        transform = m.get("transform", 0)

        mode_str = f"{w}x{h}@{hz}" if hz else f"{w}x{h}"
        pos_str = f"{x}x{y}"
        scale_str = f"{scale}"

        lines.append(f"-- {name}")
        lines.append("hl.monitor({")
        lines.append(f'    output   = "{sel}",')
        lines.append(f'    mode     = "{mode_str}",')
        lines.append(f'    position = "{pos_str}",')
        lines.append(f'    scale    = "{scale_str}",')
        if transform:
            lines.append(f'    transform = {transform},')
        source = mirror_source(monitors, m)
        if source:
            lines.append(f'    mirror   = "{monitor_selector(source)}",')
        lines.append("})")
        lines.append("")

    lines.extend([
        "-------------------------",
        "---- WORKSPACE RULES ----",
        "-------------------------",
        "",
    ])

    primary_name = ws_cfg.get("primary_monitor", "DP-2")
    for m in active_monitors:
        m_name = m["name"]
        sel = monitor_selector(m)
        is_prim = (sel == primary_name)
        # Only stable assignments belong in persistent rules; do not bind the
        # old disconnected HP to the current MSI merely because both used DP-2.
        ws_str = ws_cfg["monitor_workspaces"].get(sel, "1-9" if is_prim else "")
        if not ws_str:
            continue
        
        if ws_str == "1-9":
            lines.append(f"-- Monitor Principal (Workspaces 1 al 9)")
            lines.append("for i = 1, 9 do")
            lines.append("    hl.workspace_rule({")
            lines.append("        workspace = tostring(i),")
            lines.append(f'        monitor   = "{sel}",')
            lines.append("        default   = (i == 1),")
            lines.append("        persistent = (i == 1),")
            lines.append("    })")
            lines.append("end")
            lines.append("")
        elif ws_str == "10":
            lines.append(f"-- Monitor Secundario: Workspace 10 persistente")
            lines.append("hl.workspace_rule({")
            lines.append('    workspace = "10",')
            lines.append(f'    monitor   = "{sel}",')
            lines.append("    default   = true,")
            lines.append("    persistent = true,")
            lines.append("})")
            lines.append("")
        else:
            parsed = parse_workspace_range(ws_str)
            if parsed:
                lines.append(f"-- Workspaces personalizados ({ws_str}) vinculados al monitor ({m_name})")
                for idx, ws_num in enumerate(parsed):
                    lines.append("hl.workspace_rule({")
                    lines.append(f'    workspace = "{ws_num}",')
                    lines.append(f'    monitor   = "{sel}",')
                    lines.append(f'    default   = {str(idx == 0).lower()},')
                    lines.append("})")
                lines.append("")

    content = "\n".join(lines)

    changed = atomic_text(CONFIG_PATH, content)
    if not changed:
        return False

    import bwm_settings_hooks
    bwm_settings_hooks.changed()

    # Recargar Hyprland
    subprocess.run(["hyprctl", "reload"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True

def _has_lid_switch():
    try:
        return any(name.startswith("LID") for name in os.listdir("/proc/acpi/button/lid"))
    except OSError:
        return False


def choose_scale(width, height, phys_w, phys_h, internal=False, has_lid=False):
    """OutputConfigurationStore::chooseScale de KWin 6.7.5: la escala que KDE da a una
    pantalla nueva según su densidad (96 ppp = 1x en un monitor, 125 en un portátil,
    30,5 en una TV de más de 500 mm de alto), sin bajar de 800 px lógicos."""
    if not phys_w or not phys_h or phys_w < 3 or phys_h < 3:
        return 1.0
    if internal:
        target, min_size = (125.0, 800.0) if has_lid else (150.0, 360.0)
    else:
        target = 30.5 if phys_h > 500 else 96.0
        min_size = 800.0
    clamp = lambda v, lo, hi: max(lo, min(hi, v))
    scale_x = clamp((width / (phys_w / 25.4)) / target, 1.0, clamp(width / min_size, 1.0, 3.0))
    scale_y = clamp((height / (phys_h / 25.4)) / target, 1.0, clamp(height / min_size, 1.0, 3.0))
    scale = round(100.0 * min(scale_x, scale_y) / 5) * 5 / 100.0
    if scale < 1.20:
        return 1.0
    whole = round(scale)
    return float(whole) if abs(whole - scale) < 0.06 else scale


def hyprland_scale(width, height, scale):
    """La escala que Hyprland 0.56.2 aplicará de verdad (CMonitor::applyMonitorRule):
    si deja píxeles lógicos fraccionarios busca el divisor exacto más cercano en
    pasos de 1/120, probando primero hacia arriba."""
    def clean(s):
        return width / s == round(width / s) and height / s == round(height / s)
    if clean(scale):
        return scale
    step = float(round(scale * 120.0))
    if clean(step / 120.0):
        return step / 120.0
    for i in range(1, 90):
        if clean((step + i) / 120.0):
            return (step + i) / 120.0
        if clean((step - i) / 120.0):
            return (step - i) / 120.0
    return scale


def is_internal_output(name):
    return name.split("-", 1)[0] in ("eDP", "LVDS", "DSI")


def adopt_new_monitors(data=None):
    with config_lock():
        return _adopt_new_monitors(data)


def _adopt_new_monitors(data=None):
    """Monitores conectados sin configuración guardada: escala como la elegiría KDE.
    Los que ya están en monitors_layout.json (elegidos por el usuario o por esta
    función) no se tocan nunca. Devuelve los monitores adoptados."""
    if data is None:
        try:
            data = json.loads(subprocess.check_output(["hyprctl", "monitors", "all", "-j"],
                                                      stderr=subprocess.DEVNULL).decode("utf-8"))
        except Exception:
            return []
    if not os.path.exists(LAYOUT_PATH):
        layout_cfg = {}
    else:
        layout_cfg = load_layout_config()
    adopted = {}
    for m in data:
        if transient_output(m) or m.get("disabled") or not m.get("width") or not m.get("height"):
            continue
        if layout_cfg.get(monitor_selector(m)) or layout_cfg.get(m.get("name", "")):
            continue
        wanted = choose_scale(m["width"], m["height"], m.get("physicalWidth", 0), m.get("physicalHeight", 0),
                              internal=is_internal_output(m.get("name", "")), has_lid=_has_lid_switch())
        adopted[m.get("name")] = hyprland_scale(m["width"], m["height"], wanted)
    if not adopted:
        return []
    mons = get_monitors(with_brightness=False)
    primary = load_workspace_config().get("primary_monitor", "")
    for mon in mons:
        saved = layout_cfg.get(monitor_selector(mon)) or layout_cfg.get(mon["name"])
        if saved:
            name = mon["name"]
            mon.update(saved)  # Keep known mode/position/scale, not transient runtime placement.
            mon["name"] = name  # Connectors can change; the description remains the identity.
        if mon["name"] in adopted:
            mon["scale"] = adopted[mon["name"]]
        if primary.startswith("desc:"):
            mon["is_primary"] = monitor_selector(mon) == primary
    _write_monitors_lua(mons)
    return [{"monitor": name, "scale": scale} for name, scale in adopted.items()]


def restore_saved_layout():
    """Explicit repair: regenerate rules from remembered devices, not their fallback placement."""
    with config_lock():
        layout = load_layout_config()
        monitors = get_monitors()
        for mon in monitors:
            saved = layout.get(monitor_selector(mon)) or layout.get(mon["name"])
            if saved:
                # The description is the identity; retain the CURRENT connector for the UI.
                name = mon["name"]
                mon.update(saved)
                mon["name"] = name
        return _write_monitors_lua(monitors)


def find_target_monitor(monitors, name_or_desc):
    target = None
    for m in monitors:
        if m["name"] == name_or_desc or monitor_selector(m) == name_or_desc or m.get("description") == name_or_desc:
            return m
    return None

def main():
    parser = argparse.ArgumentParser(description="Gestor de Monitores para Hyprland (BWM)")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("list", help="Lista los monitores conectados en JSON")
    subparsers.add_parser("get-state", help="Devuelve el estado completo (monitores, brillo, luz nocturna) en JSON")
    subparsers.add_parser("restore-saved", help="Restaura la disposición guardada por identidad de pantalla")
    subparsers.add_parser("adopt-new", help="Da a los monitores sin configuración guardada la escala que elegiría KDE")

    mode_parser = subparsers.add_parser("set-mode", help="Establece resolución y tasa de refresco")
    mode_parser.add_argument("monitor", help="Nombre o descripción del monitor")
    mode_parser.add_argument("resolution", help="Resolución (ej. 1920x1080)")
    mode_parser.add_argument("refresh_rate", nargs="?", type=float, help="Tasa de refresco en Hz (ej. 144.0)")

    scale_parser = subparsers.add_parser("set-scale", help="Establece el escalado de un monitor")
    scale_parser.add_argument("monitor", help="Nombre o descripción del monitor")
    scale_parser.add_argument("scale", type=float, help="Escalado (ej. 1.25)")

    transform_parser = subparsers.add_parser("set-transform", help="Establece la rotación del monitor (0, 1, 2, 3)")
    transform_parser.add_argument("monitor", help="Nombre o descripción del monitor")
    transform_parser.add_argument("transform", type=int, choices=[0, 1, 2, 3], help="Rotación: 0=normal, 1=90, 2=180, 3=270")

    bright_parser = subparsers.add_parser("set-brightness", help="Establece el brillo de un monitor")
    bright_parser.add_argument("monitor", help="Nombre o descripción del monitor")
    bright_parser.add_argument("percent", type=int, help="Brillo en %% (1-100)")

    bright_get_parser = subparsers.add_parser("get-brightness", help="Obtiene el brillo de un monitor")
    bright_get_parser.add_argument("monitor", help="Nombre o descripción del monitor")

    toggle_parser = subparsers.add_parser("toggle-enable", help="Activa o desactiva un monitor")
    toggle_parser.add_argument("monitor", help="Nombre o descripción del monitor")
    toggle_parser.add_argument("state", nargs="?", choices=["enable", "disable", "toggle"], default="toggle")

    mirror_parser = subparsers.add_parser("set-mirror", help="Duplica una pantalla en otra (espejo) o la vuelve independiente")
    mirror_parser.add_argument("monitor", help="Nombre o descripción de la pantalla que será la copia")
    mirror_parser.add_argument("source", help="Nombre o descripción de la pantalla que se copia, o «none» para dejar de duplicar")

    set_prim_parser = subparsers.add_parser("set-primary", help="Establece el monitor principal (workspaces 1-9)")
    set_prim_parser.add_argument("monitor", help="Nombre del monitor principal")

    apply_parser = subparsers.add_parser("apply", help="Aplica la configuración de monitores desde JSON")
    apply_parser.add_argument("json_data", help="JSON con la lista de monitores configurados")

    align_parser = subparsers.add_parser("align", help="Alinea un monitor relativo a otro")
    align_parser.add_argument("--target", required=True, help="Nombre del monitor a mover")
    align_parser.add_argument("--relative-to", required=True, help="Nombre del monitor de referencia")
    align_parser.add_argument("--direction", required=True, choices=["left", "right", "top", "bottom"], help="Dirección")

    args = parser.parse_args()

    if args.command == "list" or not args.command:
        mons = get_monitors(with_brightness=False)
        print(json.dumps(mons, indent=2))

    elif args.command == "get-state":
        mons = get_monitors(with_brightness=True)
        focused = next((m["name"] for m in mons if m.get("focused")), "")
        primary = next((m["name"] for m in mons if m.get("is_primary")), "")
        nl = get_nightlight_state()
        state = {
            "monitors": mons,
            "focused": focused,
            "primary": primary,
            "nightlight": nl
        }
        print(json.dumps(state, indent=2))

    elif args.command == "set-brightness":
        mons = get_monitors(with_brightness=False)
        target = find_target_monitor(mons, args.monitor)
        name = target["name"] if target else args.monitor
        ok = set_monitor_brightness(name, args.percent)
        print(json.dumps({"status": "success" if ok else "error", "brightness": args.percent, "monitor": name}))

    elif args.command == "get-brightness":
        mons = get_monitors(with_brightness=False)
        target = find_target_monitor(mons, args.monitor)
        name = target["name"] if target else args.monitor
        b = get_monitor_brightness(name)
        print(json.dumps({"status": "success", "brightness": b, "monitor": name}))

    elif args.command == "restore-saved":
        print(json.dumps({"status": "success", "changed": restore_saved_layout()}))

    elif args.command == "adopt-new":
        print(json.dumps({"status": "success", "adopted": adopt_new_monitors()}))

    elif args.command == "set-scale":
        mons = get_monitors(with_brightness=False)
        target = find_target_monitor(mons, args.monitor)
        if not target:
            print(json.dumps({"status": "error", "message": f"Monitor {args.monitor} no encontrado"}), file=sys.stderr)
            sys.exit(1)
        target["scale"] = float(args.scale)
        write_monitors_lua(mons)
        print(json.dumps({"status": "success", "monitor": target["name"], "scale": target["scale"]}))

    elif args.command == "set-mode":
        mons = get_monitors(with_brightness=False)
        target = find_target_monitor(mons, args.monitor)
        if not target:
            print(json.dumps({"status": "error", "message": f"Monitor {args.monitor} no encontrado"}), file=sys.stderr)
            sys.exit(1)
        try:
            w_str, h_str = args.resolution.split("x", 1)
            target["width"] = int(w_str)
            target["height"] = int(h_str)
        except Exception:
            print(json.dumps({"status": "error", "message": f"Formato de resolución inválido: {args.resolution}"}), file=sys.stderr)
            sys.exit(1)

        if args.refresh_rate:
            target["refreshRate"] = float(args.refresh_rate)
        else:
            rates = target.get("modesMap", {}).get(args.resolution, [])
            if rates:
                target["refreshRate"] = float(rates[0])

        write_monitors_lua(mons)
        print(json.dumps({"status": "success", "monitor": target["name"], "resolution": args.resolution, "refreshRate": target["refreshRate"]}))

    elif args.command == "set-transform":
        mons = get_monitors(with_brightness=False)
        target = find_target_monitor(mons, args.monitor)
        if not target:
            print(json.dumps({"status": "error", "message": f"Monitor {args.monitor} no encontrado"}), file=sys.stderr)
            sys.exit(1)
        target["transform"] = int(args.transform)
        write_monitors_lua(mons)
        print(json.dumps({"status": "success", "monitor": target["name"], "transform": target["transform"]}))

    elif args.command == "toggle-enable":
        mons = get_monitors(with_brightness=False)
        target = find_target_monitor(mons, args.monitor)
        if not target:
            print(json.dumps({"status": "error", "message": f"Monitor {args.monitor} no encontrado"}), file=sys.stderr)
            sys.exit(1)

        active_count = len([m for m in mons if not m.get("disabled")])
        cur_disabled = target.get("disabled", False)

        if args.state == "enable":
            new_disabled = False
        elif args.state == "disable":
            new_disabled = True
        else:
            new_disabled = not cur_disabled

        if new_disabled and active_count <= 1 and not cur_disabled:
            print(json.dumps({"status": "error", "message": "No se puede apagar la única pantalla activa"}), file=sys.stderr)
            sys.exit(1)

        target["disabled"] = new_disabled
        write_monitors_lua(mons)
        print(json.dumps({"status": "success", "monitor": target["name"], "disabled": new_disabled}))

    elif args.command == "set-mirror":
        mons = get_monitors(with_brightness=False)
        screen = find_target_monitor(mons, args.monitor)
        source = None if args.source.lower() == "none" else find_target_monitor(mons, args.source)
        if not screen or (args.source.lower() != "none" and not source):
            print(json.dumps({"status": "error", "message": "Monitor no encontrado"}), file=sys.stderr)
            sys.exit(1)
        try:
            set_mirror(mons, screen, source)
        except ValueError as e:
            print(json.dumps({"status": "error", "message": str(e)}), file=sys.stderr)
            sys.exit(1)
        write_monitors_lua(mons)
        print(json.dumps({"status": "success", "monitor": screen["name"], "mirrorOf": screen.get("mirrorOf", "")}))

    elif args.command == "set-primary":
        mons = get_monitors(with_brightness=False)
        target = find_target_monitor(mons, args.monitor)
        if not target:
            print(json.dumps({"status": "error", "message": f"Monitor '{args.monitor}' no encontrado"}), file=sys.stderr)
            sys.exit(1)
        if target.get("mirrorOf"):
            print(json.dumps({"status": "error", "message": "Una pantalla duplicada no puede ser la principal"}), file=sys.stderr)
            sys.exit(1)
        for m in mons:
            if m["name"] == target["name"]:
                m["is_primary"] = True
                m["workspaces"] = "1-9"
            else:
                m["is_primary"] = False
                m["workspaces"] = "10"
        write_monitors_lua(mons)
        print(json.dumps({"status": "success", "message": f"Monitor '{target['name']}' establecido como principal (workspaces 1-9)"}))

    elif args.command == "apply":
        try:
            mons = json.loads(args.json_data)
            write_monitors_lua(mons)
            print(json.dumps({"status": "success", "message": "Configuración aplicada y guardada en monitors.lua"}))
        except Exception as e:
            print(json.dumps({"status": "error", "message": str(e)}), file=sys.stderr)
            sys.exit(1)

    elif args.command == "align":
        mons = get_monitors(with_brightness=False)
        target = find_target_monitor(mons, args.target)
        ref = find_target_monitor(mons, args.relative_to)
        if not target or not ref:
            print(json.dumps({"status": "error", "message": "Monitor no encontrado"}), file=sys.stderr)
            sys.exit(1)

        if args.direction == "right":
            target["x"] = ref["x"] + ref["width"]
            target["y"] = ref["y"]
        elif args.direction == "left":
            target["x"] = max(0, ref["x"] - target["width"])
            target["y"] = ref["y"]
        elif args.direction == "bottom":
            target["x"] = ref["x"]
            target["y"] = ref["y"] + ref["height"]
        elif args.direction == "top":
            target["x"] = ref["x"]
            target["y"] = max(0, ref["y"] - target["height"])

        write_monitors_lua(mons)
        print(json.dumps({"status": "success", "monitors": mons}))

if __name__ == "__main__":
    main()
