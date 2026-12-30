#!/usr/bin/env python3
"""Colocación de ventanas al cambiar de skin (común a todas; lo usan bwm-theme-manager.py,
bwm_omarchy.restart_app y reload-spotify.py).

Cada skin dice en su skin.json (config/hypr/skins/<id>/skin.json) cómo gestiona las ventanas con la
variable "windows": "tiling" (mosaico: Default, Retro) o "traditional" (WM tradicional, ventanas
flotantes con barra de título: KDE Plasma). Al pasar de una de mosaico a una tradicional, cada ventana
se queda en el mismo sitio: el mismo rectángulo, contando la barra de título que la skin le pone encima
con los bordes reales que devuelve breezebars si la lleva, dentro del área útil (sin el panel, "panel") con un margen sutil
con los bordes ("edgeMargin") y un hueco entre ventanas ("gap"), para que se note que ya no están en
mosaico. Los datos los da bwm_skins.py.
"""
import json
import hashlib
import math
import os
import re
import subprocess
from pathlib import Path

MIN_W, MIN_H = 320, 200
THEME_MANAGER = Path(__file__).resolve().parent / "bwm-theme-manager.py"
import bwm_skins  # noqa: E402  (mismo directorio)


def windowing(skin: str) -> dict:
    """Geometría de ventanas de una skin tradicional ({} en las de mosaico)."""
    return bwm_skins.traditional(skin)


def is_traditional(skin: str) -> bool:
    """¿La skin es de WM tradicional (ventanas flotantes) en vez de mosaico?"""
    return bwm_skins.is_traditional(skin)


def hypr_json(what: str):
    try:
        return json.loads(subprocess.run(["hyprctl", what, "-j"], capture_output=True, text=True,
                                         timeout=3).stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def current_skin() -> str:
    out = subprocess.run(["python3", str(THEME_MANAGER), "get"], capture_output=True, text=True)
    return out.stdout.strip().splitlines()[-1] if out.stdout.strip() else ""


def focus_body_lua() -> str:
    """Activate the live workspace before raising w; never extract a scratchpad window.

    Use focus, not toggle_special: delayed/repeated activations must not hide the workspace.
    Storage for minimized windows must be restored by the minimize controller first.
    """
    return '''
        local ws = w.workspace
        if not ws or ws.name == "special:minimized" or ws.id == 99 then return hl.dsp.no_op() end
        if ws.id < 0 then
            hl.dispatch(hl.dsp.focus({ workspace = ws.name }))
        end
        hl.dispatch(hl.dsp.focus({ window = w }))
        hl.dispatch(hl.dsp.window.bring_to_top({ window = w }))
        hl.dispatch(hl.dsp.window.alter_zorder({ mode = "top", window = w }))
        local guard = package.loaded["windowing.fullscreen"]
        if guard then guard.front(w) end
    '''


def focus_window(client: dict):
    """Focus with address+PID checked again inside the compositor."""
    addr, pid = client.get("address", ""), client.get("pid")
    if not re.fullmatch(r"0x[0-9a-fA-F]+", addr) or not isinstance(pid, int) or pid <= 0:
        return
    dispatch([f'''local w = hl.get_window("address:{addr}")
        if w and w.pid == {pid} then
            local cursor = hl.get_cursor_pos()
            {focus_body_lua()}
            if cursor then hl.dispatch(hl.dsp.cursor.move({{ x = cursor.x, y = cursor.y }})) end
        end'''])


GAME_CLASS = re.compile(r"^(steam_app_[0-9]+|steam_proton|gamescope|.*\.exe)$", re.IGNORECASE)
GAME_ENV = ("SteamAppId", "SteamGameId", "LUTRIS_GAME_UUID", "HEROIC_APP_NAME")


def is_game(client: dict) -> bool:
    """Same criterion as windowing/fullscreen.lua: window class, content type or launcher environment."""
    if GAME_CLASS.match(client.get("class") or "") or client.get("contentType") == "game":
        return True
    pid = client.get("pid")
    if not isinstance(pid, int) or pid <= 1:
        return False
    try:
        with open(f"/proc/{pid}/environ", "rb") as stream:
            names = {entry.split(b"=", 1)[0].decode("utf-8", "replace") for entry in stream.read().split(b"\0")}
    except OSError:
        return False
    return not names.isdisjoint(GAME_ENV)


def monitor_box(mon: dict, *, round_to_nearest: bool = False) -> tuple:
    """(x, y, ancho, alto) lógicos del monitor (escala y rotación)."""
    scale = mon.get("scale") or 1
    w, h = mon["width"] / scale, mon["height"] / scale
    if mon.get("transform", 0) % 2:
        w, h = h, w
    if round_to_nearest:
        if not math.isfinite(w) or not math.isfinite(h):
            raise ValueError("Invalid logical monitor size")
        # Hyprland rounds the positive logical extents with std::round.
        w, h = math.floor(w + 0.5), math.floor(h + 0.5)
    return mon["x"], mon["y"], int(w), int(h)


def monitor_matches(mon: dict, selector: str) -> bool:
    """¿Es `selector` («desc:…» o el nombre) este monitor? Hyprland guarda dos descripciones: la
    de hyprctl (m_shortDescription) y otra con el conector al final, «… (DP-2)» (m_description),
    que es la que mandaba breezebars hasta F10; se aceptan las dos."""
    desc = mon.get("description") or ""
    name = mon.get("name") or ""
    return bool(selector) and (selector == name or (bool(desc) and selector in
                                                   ("desc:" + desc, f"desc:{desc} ({name})")))


def monitor_for(at, size, monitors: list):
    """El monitor que contiene el centro de la ventana (o el primero)."""
    cx, cy = at[0] + size[0] / 2, at[1] + size[1] / 2
    for mon in monitors:
        x, y, w, h = monitor_box(mon)
        if x <= cx < x + w and y <= cy < y + h:
            return mon
    return monitors[0] if monitors else None


def titlebars() -> dict:
    """F7: authoritative frame records keyed by (address, PID), never class/title."""
    try:
        res = subprocess.run(["hyprctl", "-j", "breezebars-csd"], capture_output=True, text=True, timeout=3)
        if res.returncode != 0:
            return {}
        data = json.loads(res.stdout)
        if data.get("version") != 1 or data.get("api") != "breezebars-csd":
            return {}
        records = {}
        for item in data.get("windows", []):
            if not isinstance(item, dict) or not item.get("address") or not isinstance(item.get("pid"), int):
                continue
            records[(item["address"], item["pid"])] = item
        return records
    except (OSError, ValueError, TypeError, AttributeError, subprocess.SubprocessError):
        return {}  # No plugin => no actual plugin frame; never invent a 30 px bar.


def decoration_extents(client: dict, records: dict) -> dict:
    record = records.get((client.get("address"), client.get("pid")), {}) if isinstance(records, dict) else {}
    raw = record.get("borders", {}) if record.get("visible") is True else {}
    return normalized_extents(raw)


def normalized_extents(raw) -> dict:
    result = {side: 0 for side in ("left", "top", "right", "bottom")}
    if not isinstance(raw, dict):
        return result
    for side in result:
        value = raw.get(side, 0)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
            result[side] = max(0, math.ceil(value))
    return result


def has_titlebar(client: dict, records: dict) -> bool:
    return decoration_extents(client, records)["top"] > 0


def traditional_box(at, size, mon: dict, decoration, win: dict) -> tuple:
    """Posición y tamaño (del contenido) de una ventana flotante que ocupe el rectángulo `at`/`size`
    que tenía en mosaico, separada de las vecinas (`gap`) y dentro del área útil de la skin
    tradicional `win` (su bloque "traditional")."""
    mx, my, mw, mh = monitor_box(mon)
    margin, half_gap = win.get("edgeMargin", 10), win.get("gap", 0) / 2
    panel = win.get("panel", {})
    # Layer-shell es la fuente: incluye paneles verticales y deja de reservar al ocultarse.
    # El manifiesto sólo sirve antes de que el compositor haya publicado reserved.
    raw_reserved = mon.get("reserved")
    if isinstance(raw_reserved, dict):
        reserve = {e: raw_reserved.get(e, 0) for e in ("left", "top", "right", "bottom")}
    elif isinstance(raw_reserved, (list, tuple)) and len(raw_reserved) == 4:
        reserve = dict(zip(("left", "top", "right", "bottom"), raw_reserved))
    else:
        reserve = {e: (panel.get("size", 0) if panel.get("edge") == e else 0) for e in ("top", "bottom", "left", "right")}
    left, top = mx + reserve["left"] + margin, my + reserve["top"] + margin
    right, bottom = mx + mw - reserve["right"] - margin, my + mh - reserve["bottom"] - margin
    x0, y0 = max(at[0] + half_gap, left), max(at[1] + half_gap, top)
    x1, y1 = min(at[0] + size[0] - half_gap, right), min(at[1] + size[1] - half_gap, bottom)
    frame = normalized_extents(decoration)
    w = max(MIN_W, x1 - x0 - frame["left"] - frame["right"])
    h = max(MIN_H, y1 - y0 - frame["top"] - frame["bottom"])
    x = min(x0 + frame["left"], right - w - frame["right"])
    y = min(y0 + frame["top"], bottom - h - frame["bottom"])
    return int(x), int(y), int(w), int(h)


def place_lua(addr: str, workspace=None, box=None, make_floating=False, pid=None) -> str:
    """Lua de Hyprland 0.55+ que mueve una ventana a su workspace y, con `box`, la deja flotante
    en esa posición/tamaño."""
    identity = f" and w.pid == {int(pid)}" if pid is not None else ""
    lua = f"local w = hl.get_window('address:{addr}'); if w{identity} then "
    if workspace is not None:
        target = workspace if str(workspace).lstrip("-").isdigit() else json.dumps(str(workspace))
        lua += f"hl.dispatch(hl.dsp.window.move({{ workspace = {target}, follow = false, window = w }})) "
    if make_floating:
        lua += "hl.dispatch(hl.dsp.window.float({ action = 'enable', window = w })) "
    if box:
        x, y, bw, bh = box
        lua += (f"hl.dispatch(hl.dsp.window.resize({{ x = {bw}, y = {bh}, relative = false, window = w }})) "
                f"hl.dispatch(hl.dsp.window.move({{ x = {x}, y = {y}, relative = false, window = w }})) ")
    return lua + "end "


def dispatch(lua_blocks: list):
    if not lua_blocks:
        return
    code = "(function() " + " ".join(f"do {b} end" for b in lua_blocks) + " return hl.dsp.no_op() end)()"
    subprocess.run(["hyprctl", "dispatch", code], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def skin_state_tags(client: dict) -> list:
    """Only mutable tags owned by BWM's traditional window state, never user/rule tags."""
    return [tag for tag in client.get("tags", []) if isinstance(tag, str) and not tag.endswith("*")
            and (tag == "snapped" or tag.startswith(("snapped_", "bwm-max")))]


def traditional_cache(skin: str) -> Path:
    """Session-local geometry, never user configuration or cross-session window identity."""
    session = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", os.environ.get("XDG_SESSION_ID", ""))
    token = hashlib.sha256((session + ":" + skin).encode()).hexdigest()[:16]
    return Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")) / ("bwm-window-geometry-" + token + ".json")


def process_generation(pid) -> str:
    try:
        return (Path("/proc") / str(int(pid)) / "stat").read_text().split(") ", 1)[1].split()[19]
    except (OSError, ValueError, IndexError, TypeError):
        return ""


def free_window(client: dict) -> bool:
    return bool(client.get("mapped", True) and not client.get("hidden")
                and not client.get("fullscreen", 0) and not client.get("pinned")
                and client.get("workspace", {}).get("id", 0) > 0
                and not any(str(tag).startswith(("bwm-max", "snapped")) for tag in client.get("tags", [])))


TILING_MEMORY = "tiling"  # una memoria para la familia de mosaico (default y Retro la comparten)


def _write_memory(key: str, saved: dict):
    path = traditional_cache(key)
    temporary = path.with_suffix(".tmp")
    try:
        temporary.write_text(json.dumps(saved), encoding="utf-8")
        temporary.replace(path)
    except OSError:
        temporary.unlink(missing_ok=True)


def read_memory(key: str) -> dict:
    try:
        saved = json.loads(traditional_cache(key).read_text())
        return saved if isinstance(saved, dict) else {}
    except (OSError, ValueError):
        return {}


def _remember_windows(key: str, clients: list, skip=None):
    """Recuerda cómo está cada ventana flotante (marco, monitor, estado de maximizado/encaje y su
    lugar en el apilado) para devolverla igual al volver a esta familia de skins. Identidad:
    dirección + PID + inicio del proceso; una ventana cerrada o abierta de nuevo no hereda nada.
    `clients` en el orden de Hyprland: de abajo arriba."""
    monitors, records, saved = hypr_json("monitors"), titlebars(), {}
    active = hypr_json("activewindow")
    active = active if isinstance(active, dict) else {}
    for stack, c in enumerate(clients):
        if (not c.get("address") or not c.get("floating") or not c.get("mapped", True) or c.get("hidden")
                or c.get("fullscreen", 0) or c.get("pinned") or c.get("workspace", {}).get("id", 0) <= 0
                or (skip and skip(c))):
            continue
        generation = process_generation(c.get("pid"))
        mon = next((m for m in monitors if m.get("id") == c.get("monitor")), None)
        if not generation or not mon or not mon.get("description"):
            continue
        frame = decoration_extents(c, records)
        x, y = c.get("at", [0, 0]); w, h = c.get("size", [0, 0])
        if w < MIN_W or h < MIN_H:  # Do not remember transient menus/tooltips.
            continue
        saved[c["address"]] = {"pid": c["pid"], "generation": generation,
            "workspace": c["workspace"]["id"], "monitor": mon["description"],
            "monitorBox": monitor_box(mon), "tags": skin_state_tags(c), "stack": stack,
            "active": active.get("address") == c["address"] and active.get("pid") == c.get("pid"),
            "borders": frame, "content": [x, y, w, h],
            "frame": [x-frame["left"], y-frame["top"], w+frame["left"]+frame["right"], h+frame["top"]+frame["bottom"]]}
    _write_memory(key, saved)


def remember_traditional(skin: str, clients: list):
    """Al salir de una skin tradicional: todas sus ventanas flotan."""
    if is_traditional(skin):
        _remember_windows(skin, clients)


def remember_tiling(clients: list):
    """Al salir de una skin de mosaico: las ventanas que flotaban (Alt+Q, reglas…). Las de un
    workspace flotante del modo de Retro las vuelve a gestionar ese modo."""
    _remember_windows(TILING_MEMORY, clients, skip=lambda c: any(
        str(t).rstrip("*").startswith(("omarchy-floating-workspace", "omarchy-mode-floated")) for t in c.get("tags", [])))


def _remembered(saved: dict, client: dict, leaving_state: bool = False):
    """El registro de esa misma ventana (no de una dirección reutilizada ni de una reabierta).
    `leaving_state`: la ventana aún lleva el estado (maximizado/encaje) de la skin que se deja."""
    item = saved.get(client.get("address"), {})
    free = free_window(dict(client, tags=[])) if leaving_state else free_window(client)
    if (not isinstance(item, dict) or not item or not free or item.get("pid") != client.get("pid")
            or item.get("generation") != process_generation(client.get("pid"))):
        return None
    frame = item.get("frame", [])
    if not isinstance(frame, (list, tuple)) or len(frame) != 4 or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in frame):
        return None
    return item


def stacking_lua(saved: dict, clients: list, raise_new: bool) -> list:
    """Bloques que devuelven el apilado recordado: las ventanas recordadas de abajo arriba; con
    `raise_new`, encima las que no estaban (las más recientes). Si el foco cambió mientras tanto,
    la ventana activa queda arriba, como al activarla."""
    remembered, new = [], []
    for c in clients:
        if not c.get("floating") or c.get("fullscreen", 0) or c.get("workspace", {}).get("id", 0) <= 0:
            continue
        item = _remembered(saved, c, leaving_state=True)
        stack = item.get("stack") if item else None
        if isinstance(stack, int) and not isinstance(stack, bool):
            remembered.append((stack, c))
        else:
            new.append(c)
    order = [c for _, c in sorted(remembered, key=lambda e: e[0])] + (new if raise_new else [])
    was_active = next((c for _, c in remembered if _remembered(saved, c, True).get("active")), None)
    active = hypr_json("activewindow")
    if (isinstance(active, dict) and active.get("address") and order
            and (was_active is None or was_active.get("address") != active.get("address"))):
        top = next((c for c in order if c.get("address") == active["address"] and c.get("pid") == active.get("pid")), None)
        if top is not None:
            order = [c for c in order if c is not top] + [top]
    blocks = []
    for c in order:
        if not re.fullmatch(r"0x[0-9a-fA-F]+", str(c.get("address", ""))):
            continue
        blocks.append(f"local w = hl.get_window('address:{c['address']}'); if w and w.pid == {int(c.get('pid') or 0)} then "
                      "hl.dispatch(hl.dsp.window.alter_zorder({ mode = 'top', window = w })) end ")
    return blocks


def _same_output(item: dict, mon: dict) -> bool:
    return item.get("monitor") == mon.get("description") and item.get("monitorBox") == list(monitor_box(mon))


def remembered_box(saved: dict, client: dict, mon: dict, borders: dict, leaving_state: bool = False):
    """Marco que tenía la ventana en la skin tradicional. Si mientras tanto se pasó a otro
    workspace se queda en él; si está en otro monitor (o éste cambió de modo/escala) conserva su
    posición relativa y su tamaño, ajustados para que quepa."""
    item = _remembered(saved, client, leaving_state)
    if not item:
        return None
    content, saved_borders = item.get("content"), item.get("borders")
    if (_same_output(item, mon) and isinstance(content, list) and len(content) == 4
            and all(isinstance(v, (int, float)) and math.isfinite(v) for v in content)
            and content[2] >= MIN_W and content[3] >= MIN_H):
        # Misma ventana, mismo monitor: exactamente lo que tenía. El marco que informa el
        # plugin justo al reactivarse puede no estar sincronizado todavía.
        return tuple(int(v) for v in content)
    if isinstance(saved_borders, dict):
        borders = normalized_extents(saved_borders)
    x, y, w, h = item["frame"]
    if not _same_output(item, mon):
        old = item.get("monitorBox")
        mx, my, mw, mh = monitor_box(mon)
        ox, oy = (old[0], old[1]) if isinstance(old, (list, tuple)) and len(old) == 4 else (mx, my)
        w, h = min(w, mw), min(h, mh)
        x = min(max(mx + (x - ox), mx), mx + mw - w)
        y = min(max(my + (y - oy), my), my + mh - h)
    cw, ch = w-borders["left"]-borders["right"], h-borders["top"]-borders["bottom"]
    if cw < MIN_W or ch < MIN_H:
        return None
    return int(x+borders["left"]), int(y+borders["top"]), int(cw), int(ch)


def remembered_tags(saved: dict, client: dict, mon: dict) -> list:
    """Estado de maximizado/encaje recordado; sólo vale en el mismo monitor con el mismo modo."""
    item = _remembered(saved, client)
    if not item or not _same_output(item, mon):
        return []
    tags = item.get("tags", [])
    return [t for t in tags if isinstance(t, str) and re.fullmatch(r"[A-Za-z0-9_-]+", t)
            and (t == "snapped" or t.startswith(("snapped_", "bwm-max")))] if isinstance(tags, list) else []


def float_in_place(skin: str, clients: list = None):
    """Al entrar en una skin tradicional, cada ventana vuelve a como estaba la última vez en ella
    (marco, maximizado/encaje) si es la misma ventana; las demás en mosaico flotan en su mismo
    sitio (con su barra de título, el margen y el hueco de la skin)."""
    win = windowing(skin)
    clients = clients if clients is not None else hypr_json("clients")
    monitors = hypr_json("monitors")
    bars = titlebars()
    saved = read_memory(skin)
    blocks = []
    for c in clients:
        if (c.get("fullscreen", 0) or c.get("pinned") or not c.get("address")
                or not c.get("mapped", True) or c.get("workspace", {}).get("id", 0) <= 0):
            continue
        mon = next((m for m in monitors if m.get("id") == c.get("monitor")), None) \
            or monitor_for(c["at"], c["size"], monitors)
        if not mon:
            continue
        borders = decoration_extents(c, bars)
        box = remembered_box(saved, c, mon, borders)
        if box is None:
            if c.get("floating"):
                continue  # flotaba ya en la skin de mosaico y no hay nada que recordar
            box = traditional_box(c["at"], c["size"], mon, borders, win)
        block = place_lua(c["address"], box=box, make_floating=True, pid=c.get("pid"))
        tags = remembered_tags(saved, c, mon)
        if tags:
            block = block[:-len("end ")] + " ".join(
                f"hl.dispatch(hl.dsp.window.tag({{ tag = {json.dumps('+' + t)}, window = w }}))" for t in tags) + " end "
        blocks.append(block)
    dispatch(blocks)
    if saved:
        # Las ventanas se hicieron flotar en el orden de la lista; el apilado de antes manda
        dispatch(stacking_lua(saved, [c for c in hypr_json("clients") or [] if c.get("floating")], raise_new=True))
    return len(blocks)


def tiling_float_ids(clients: list) -> set:
    """(dirección, PID) de las ventanas que flotaban la última vez en la familia de mosaico."""
    saved = read_memory(TILING_MEMORY)
    return {(c.get("address"), c.get("pid")) for c in clients
            if saved and _remembered(saved, c, leaving_state=True)}


def restore_tiling_floats(clients: list):
    """Al volver a una skin de mosaico: las ventanas que flotaban en ella (Alt+Q…) vuelven a flotar
    donde estaban y con su apilado. Devuelve las direcciones que se quedan flotando; las demás van
    al mosaico (bwm-theme-manager.sync_floating_windows)."""
    saved = read_memory(TILING_MEMORY)
    if not saved:
        return set()
    monitors = hypr_json("monitors")
    keep, blocks = set(), []
    for c in clients:
        if (c.get("fullscreen", 0) or c.get("pinned") or not c.get("address")
                or not c.get("mapped", True) or c.get("workspace", {}).get("id", 0) <= 0):
            continue
        mon = next((m for m in monitors if m.get("id") == c.get("monitor")), None) \
            or monitor_for(c["at"], c["size"], monitors)
        box = remembered_box(saved, c, mon, normalized_extents({}), leaving_state=True) if mon else None
        if box is None:
            continue
        keep.add((c["address"], c.get("pid")))
        blocks.append(place_lua(c["address"], box=box, make_floating=True, pid=c.get("pid")))
    dispatch(blocks)
    if keep:
        live = [c for c in hypr_json("clients") or [] if (c.get("address"), c.get("pid")) in keep]
        dispatch(stacking_lua(saved, live, raise_new=False))
    return keep


def restored_box(record: dict, client: dict):
    """Geometría para una ventana que vuelve tras reiniciar su app: la que tenía si flotaba; si
    estaba en mosaico y ahora flota (skin tradicional), la de float_in_place; si no, ninguna."""
    if not client.get("floating"):
        return None
    if record.get("floating"):
        return (*record["at"], *record["size"])
    skin = current_skin()
    if not is_traditional(skin):
        return None
    monitors = hypr_json("monitors")
    mon = monitor_for(record["at"], record["size"], monitors)
    return traditional_box(record["at"], record["size"], mon, decoration_extents(client, titlebars()),
                        windowing(skin)) if mon else None


def hold_new_windows(name: str, classes: list, workspace):
    """Regla temporal: las ventanas nuevas de esas clases (la de carga de Steam, diálogos de una
    app que se reinicia) se abren directamente en `workspace`, sin robar el foco ni aparecer en el
    workspace que estás mirando. release_new_windows la retira."""
    pattern = "^(" + "|".join(re.escape(c) for c in classes if c) + ")$"
    ws = str(workspace)
    subprocess.run(["hyprctl", "eval", f"hl.window_rule({{ name = {json.dumps(name)}, match = {{ class = {json.dumps(pattern)} }}, "
                    f"workspace = {json.dumps(ws + ' silent')}, no_initial_focus = true, focus_on_activate = false }})"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def release_new_windows(name: str):
    """Quita la regla de hold_new_windows: redefinida con el mismo nombre no casa con nada."""
    subprocess.run(["hyprctl", "eval", f"hl.window_rule({{ name = {json.dumps(name)}, match = {{ class = \"^$BWM-none^\" }}, "
                    "workspace = \"1 silent\" })"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class quiet_activation:
    """Bloque `with`: misc:focus_on_activate apagado mientras una app se reinicia sola. Steam activa
    su ventana al cerrarse con `steam -shutdown` y varias veces al volver (también la de carga), y
    cada activación te llevaba a su workspace; las reglas de ventana no frenan esas peticiones y
    FocusKeeper sólo deshacía la primera. Con varios reinicios a la vez (Steam y Firefox) el valor
    original vuelve al terminar el último: un archivo por proceso en $XDG_RUNTIME_DIR, con candado."""

    DIR = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "bwm-quiet-activation"

    def _locked(self, fn):
        import fcntl
        self.DIR.mkdir(parents=True, exist_ok=True)
        with open(self.DIR / ".lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            return fn()

    def _holders(self):
        holders = []
        for f in self.DIR.glob("pid-*"):
            pid = f.name[4:]
            if pid.isdigit() and Path(f"/proc/{pid}").exists():
                holders.append(f)
            else:
                f.unlink(missing_ok=True)
        return holders

    @staticmethod
    def _set(value: bool):
        subprocess.run(["hyprctl", "eval", f"hl.config({{ misc = {{ focus_on_activate = {str(value).lower()} }} }})"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def __enter__(self):
        def enter():
            orig = self.DIR / "original"
            if not self._holders() or not orig.exists():
                out = subprocess.run(["hyprctl", "getoption", "misc:focus_on_activate", "-j"],
                                     capture_output=True, text=True).stdout
                try:
                    value = bool(json.loads(out).get("bool", True))
                except ValueError:
                    value = True
                orig.write_text("1" if value else "0")
            (self.DIR / f"pid-{os.getpid()}").touch()
            self._set(False)
        self._locked(enter)
        return self

    def __exit__(self, *exc):
        def leave():
            (self.DIR / f"pid-{os.getpid()}").unlink(missing_ok=True)
            orig = self.DIR / "original"
            if not self._holders():
                self._set(not orig.exists() or orig.read_text().strip() != "0")
                orig.unlink(missing_ok=True)
        self._locked(leave)
        return False


def _active_workspace_id(mon: dict):
    ws = mon.get("activeWorkspace") or {}
    return ws.get("id") if ws.get("id", 0) > 0 else None


def mpris_playing() -> list:
    """Reproductores MPRIS (Stremio, Spotify, navegadores…) que están sonando."""
    try:
        names = subprocess.run(["busctl", "--user", "--no-legend", "list"], capture_output=True, text=True,
                               timeout=3).stdout.split("\n")
    except (OSError, subprocess.SubprocessError):
        return []
    playing = []
    for line in names:
        name = line.split(" ")[0]
        if not name.startswith("org.mpris.MediaPlayer2.") or name.endswith("playerctld"):
            continue
        out = subprocess.run(["busctl", "--user", "get-property", name, "/org/mpris/MediaPlayer2",
                              "org.mpris.MediaPlayer2.Player", "PlaybackStatus"],
                             capture_output=True, text=True).stdout
        if "Playing" in out:
            playing.append(name)
    return playing


def snapshot_focus(media: bool = True) -> dict:
    """Workspace visible de cada monitor, monitor y ventana con el foco, y qué estaba sonando.
    Una app que se reabre toma el foco (focus_on_activate) y te cambia de workspace, y lo que
    queda oculto puede pausarse: restore_focus lo deja como estaba."""
    monitors = hypr_json("monitors")
    win = hypr_json("activewindow")
    win = win if isinstance(win, dict) else {}
    return {"workspaces": {m["name"]: _active_workspace_id(m) for m in monitors},
            "focused_monitor": next((m["name"] for m in monitors if m.get("focused")), None),
            "window": win.get("address"), "window_pid": win.get("pid"),
            "playing": mpris_playing() if media else []}


def restore_focus(snap: dict):
    """Vuelve a los workspaces, al monitor y a la ventana de snapshot_focus y reanuda lo que
    sonaba y se pausó."""
    monitors = {m["name"]: m for m in hypr_json("monitors")}
    blocks = []
    for name, ws in snap["workspaces"].items():
        mon = monitors.get(name)
        if ws and mon and _active_workspace_id(mon) != ws:
            selector = "desc:" + mon["description"] if mon.get("description") else name
            blocks.append(f"hl.dispatch(hl.dsp.focus({{ monitor = {json.dumps(selector)} }})) "
                          f"hl.dispatch(hl.dsp.focus({{ workspace = {ws} }}))")
    focused = next((m["name"] for m in monitors.values() if m.get("focused")), None)
    wanted = monitors.get(snap.get("focused_monitor"))
    if wanted and (blocks or focused != snap["focused_monitor"]):
        selector = "desc:" + wanted["description"] if wanted.get("description") else wanted["name"]
        blocks.append(f"hl.dispatch(hl.dsp.focus({{ monitor = {json.dumps(selector)} }}))")
    # Hyprland reutiliza direcciones; una ventana distinta no debe llevarnos a otro workspace.
    win = next((c for c in hypr_json("clients") if c["address"] == snap.get("window")
                and c.get("pid") == snap.get("window_pid")), None)
    active = hypr_json("activewindow")
    if (win and isinstance(active, dict) and active.get("address") != win["address"]
            and win.get("workspace", {}).get("id") in snap["workspaces"].values()):
        blocks.append(f"hl.dispatch(hl.dsp.focus({{ window = 'address:{win['address']}' }}))")
    dispatch(blocks)
    now = set(mpris_playing())
    for name in snap.get("playing", []):
        if name not in now:
            subprocess.run(["busctl", "--user", "call", name, "/org/mpris/MediaPlayer2",
                            "org.mpris.MediaPlayer2.Player", "Play"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=5)


class FocusKeeper:
    """Mientras una app se reinicia sola (cambio de tema): si una ventana nueva suya te quita el
    foco o te lleva a su workspace nada más aparecer, vuelves a donde estabas justo antes.
    La foto se renueva en cada comprobación, así que lo que hagas tú entretanto (cambiar de
    workspace, enfocar esa app a propósito) no se deshace, a diferencia de restaurar al final una
    foto tomada al empezar. `is_new(client)` dice si una ventana es nueva de esa app."""

    STEAL_SECS = 2.5  # un robo es inmediato; después, el foco en esa ventana es cosa tuya

    def __init__(self, is_new):
        import time
        self._time = time.time
        self.is_new = is_new
        self.snap = snapshot_focus()          # lo que sonaba al empezar
        self.playing = self.snap["playing"]
        self.seen = {}                        # dirección -> cuándo apareció
        self.handled = set()

    def check(self, clients=None):
        now = self._time()
        clients = clients if clients is not None else hypr_json("clients")
        fresh = [c for c in clients if self.is_new(c)]
        for c in fresh:
            self.seen.setdefault(c["address"], now)
        recent = {c["address"]: c for c in fresh
                  if now - self.seen[c["address"]] < self.STEAL_SECS and c["address"] not in self.handled}
        active = hypr_json("activewindow")
        active = active if isinstance(active, dict) else {}
        monitors = hypr_json("monitors")
        moved_to = {_active_workspace_id(m) for m in monitors} - set(self.snap["workspaces"].values())
        stolen = active.get("address") in recent or any(
            c.get("workspace", {}).get("id") in moved_to for c in recent.values())
        if stolen:
            self.handled.update(recent)
            self.snap["playing"] = self.playing
            restore_focus(self.snap)
        else:
            self.snap = snapshot_focus(media=False)


if __name__ == "__main__":
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == "float-in-place":
        print(float_in_place(sys.argv[2]))
    else:
        print("Uso: bwm_windows.py float-in-place <skin>", file=sys.stderr)
        sys.exit(2)
