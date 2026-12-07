"""Del escritorio tradicional (Breeze) al mosaico: cada ventana va al hueco que corresponde a su
posición, y su tamaño sigue lo que se veía de ella.

Las ventanas libres de un workspace se convierten en un árbol de divisiones como el de dwindle:
en cada nodo se parte la región en dos (lado a lado o arriba/abajo) separando las ventanas por la
posición de su centro, y la proporción sale del peso de cada grupo. El peso de una ventana es la
parte que se veía de ella (lo que no tapaban las de delante) más una fracción de su tamaño: la que
estaba delante y en grande queda grande; las de detrás o pequeñas, pequeñas.

`lua_build` traduce el árbol a inserciones de dwindle (Hyprland 0.56.2, DwindleAlgorithm::addTarget):
cada ventana nueva parte el nodo más cercano al cursor (use_active_for_splits, ventana activa
flotante o en otro workspace), queda segunda (force_split = 2), su nodo nace con
default_split_ratio y, con preserve_split, con la orientación que decide split_width_multiplier en
ese momento. Todo en un único bloque Lua: no se pinta ningún fotograma intermedio, ni se cambia de
workspace; las opciones, el cursor y el foco vuelven a como estaban.
"""
from __future__ import annotations

import json
import math

GRID_W, GRID_H = 64, 36
OWN_AREA = 0.15          # parte del tamaño que cuenta aunque la ventana estuviera tapada
MIN_SHARE = 0.3          # ningún lado de una división por debajo del 30 %
SOFTEN = 0.6             # peso**SOFTEN: lo de detrás se encoge, sin quedar inservible
MIN_WEIGHT = 1e-3


def _clip(rect, box):
    x, y, w, h = rect
    bx, by, bw, bh = box
    x0, y0 = max(x, bx), max(y, by)
    x1, y1 = min(x + w, bx + bw), min(y + h, by + bh)
    return (x0, y0, max(0.0, x1 - x0), max(0.0, y1 - y0))


def weights(windows: list, box) -> dict:
    """Peso de cada ventana a mosaicar. `windows`: {key, rect, stack, tile}; las que no se van a
    mosaicar (siguen flotando) tapan igual. `box`: rectángulo del monitor."""
    bx, by, bw, bh = box
    if bw <= 0 or bh <= 0:
        return {}
    cell_w, cell_h = bw / GRID_W, bh / GRID_H
    visible = {w["key"]: 0 for w in windows}
    ordered = sorted(windows, key=lambda w: w["stack"], reverse=True)
    for gy in range(GRID_H):
        py = by + (gy + 0.5) * cell_h
        for gx in range(GRID_W):
            px = bx + (gx + 0.5) * cell_w
            for w in ordered:
                x, y, ww, wh = w["rect"]
                if x <= px < x + ww and y <= py < y + wh:
                    visible[w["key"]] += 1
                    break
    total = GRID_W * GRID_H
    result = {}
    for w in windows:
        if not w.get("tile", True):
            continue
        _, _, cw, ch = _clip(w["rect"], box)
        own = (cw * ch) / (bw * bh)
        result[w["key"]] = max(MIN_WEIGHT, visible[w["key"]] / total + OWN_AREA * own)
    return result


def _center(w, box):
    x, y, cw, ch = _clip(w["rect"], box)
    if cw <= 0 or ch <= 0:
        x, y, cw, ch = w["rect"]
    bx, by, bw, bh = box
    return ((x + cw / 2 - bx) / bw, (y + ch / 2 - by) / bh)


# Puntuación de un reparto (menor es mejor). Un hueco «bien formado» como los de dwindle al abrir
# ventanas (la espiral de Fibonacci): de 0,8 (algo más alto que ancho) a 2 (el doble de ancho) no
# penaliza; columnas estrechas o franjas bajas, mucho.
ASPECT_LOW, ASPECT_HIGH = math.log(0.8), math.log(2.0)
W_POSITION, W_SIZE, W_ASPECT = 1.0, 1.0, 20.0
PULL_TO_HALF = 0.7       # cada división se acerca a la mitad, como dwindle (1 = sólo pesos)
GROUP_PENALTY = 0.03
EXHAUSTIVE = 4           # hasta tantas ventanas se prueban todos los árboles posibles
BEAM_UPTO = 8            # hasta tantas, las 2 divisiones más prometedoras; después, la mejor


def _children(region, axis, share):
    rx, ry, rw, rh, aspect = region
    if axis == "x":
        return ((rx, ry, rw * share, rh, aspect * share),
                (rx + rw * share, ry, rw * (1 - share), rh, aspect * (1 - share)))
    return ((rx, ry, rw, rh * share, aspect / share),
            (rx, ry + rh * share, rw, rh * (1 - share), aspect / (1 - share)))


def _leaf_cost(item, region, total):
    key, cx, cy, weight = item
    rx, ry, rw, rh, aspect = region
    position = (rx + rw / 2 - cx) ** 2 + (ry + rh / 2 - cy) ** 2
    size = math.log((rw * rh) / max(weight / total, 1e-6)) ** 2
    shape = (max(0.0, ASPECT_LOW - math.log(aspect)) + max(0.0, math.log(aspect) - ASPECT_HIGH)) ** 2
    return W_POSITION * position + W_SIZE * size + W_ASPECT * shape


def _candidates(items, region, free_axis, mult):
    """Divisiones posibles, como la espiral de dwindle al abrir ventanas: una ventana se separa
    del resto, en el lado donde estaba respecto a las demás, por el lado largo del hueco (con
    preserve_split también por el otro). Su parte: la de los pesos, la mitad o la áurea."""
    natural = "x" if region[4] > mult else "y"  # lo que haría dwindle por la forma del hueco
    total = sum(i[3] for i in items)
    for axis in ((natural, "y" if natural == "x" else "x") if free_axis else (natural,)):
        idx = 1 if axis == "x" else 2
        for single in items:
            rest = [i for i in items if i is not single]
            rest_weight = sum(i[3] for i in rest)
            rest_center = sum(i[idx] * i[3] for i in rest) / rest_weight
            first = single[idx] <= rest_center
            fraction = single[3] / total
            weighted = 0.5 + PULL_TO_HALF * (fraction - 0.5)
            golden = 0.618 if fraction >= 0.5 else 0.382
            for part in {round(min(1 - MIN_SHARE, max(MIN_SHARE, v)), 4) for v in (weighted, 0.5, golden)}:
                if first:
                    yield axis, part, [single], rest, 0.0
                else:
                    yield axis, round(1 - part, 4), rest, [single], 0.0
        # Dos grupos (p. ej. fila de arriba / fila de abajo): un poco menos preferidos que la espiral
        if len(items) >= 4:
            order = sorted(items, key=lambda i: (i[idx], i[0]))
            acc = 0.0
            for k in range(2, len(order) - 1):
                acc = sum(i[3] for i in order[:k])
                share = round(min(1 - MIN_SHARE, max(MIN_SHARE, 0.5 + PULL_TO_HALF * (acc / total - 0.5))), 4)
                yield axis, share, order[:k], order[k:], GROUP_PENALTY


def _search(items, region, total, free_axis, mult, memo):
    if len(items) == 1:
        return _leaf_cost(items[0], region, total), items[0][0]
    memo_key = (tuple(sorted(i[0] for i in items)), tuple(round(v, 6) for v in region))
    if memo_key in memo:
        return memo[memo_key]
    best = None
    options = list(_candidates(items, region, free_axis, mult))
    if len(items) > EXHAUSTIVE:
        # Demasiadas para probarlas todas: las mejores divisiones según una estimación rápida
        def quick(option):
            axis, share, first, second, _ = option
            r1, r2 = _children(region, axis, share)
            return sum(_leaf_cost(("", *_centroid(g), sum(i[3] for i in g)), r, total)
                       for g, r in ((first, r1), (second, r2)))
        options = sorted(options, key=quick)[:2 if len(items) <= BEAM_UPTO else 1]
    for axis, share, first, second, extra in options:
        r1, r2 = _children(region, axis, share)
        c1, t1 = _search(first, r1, total, free_axis, mult, memo)
        if best is not None and c1 >= best[0]:
            continue
        c2, t2 = _search(second, r2, total, free_axis, mult, memo)
        cost = c1 + c2 + extra + (0.02 if axis != ("x" if region[4] > mult else "y") else 0.0)
        if best is None or cost < best[0] - 1e-12:
            best = (cost, {"axis": axis, "share": share, "first": t1, "second": t2, "region": region})
    memo[memo_key] = best
    return best


def _centroid(group):
    total = sum(i[3] for i in group)
    return (sum(i[1] * i[3] for i in group) / total, sum(i[2] * i[3] for i in group) / total)


def plan(windows: list, box, area_aspect: float, free_axis: bool = True, mult: float = 1.0):
    """Árbol para las ventanas a mosaicar de un workspace. Hojas: key. Nodos:
    {"axis": "x"|"y", "share": fracción del primer hijo, "first", "second", "region"}.
    Se elige el reparto que mejor conserva a la vez la posición de cada ventana, su tamaño según
    lo que se veía de ella y una forma de hueco razonable (sin columnas ni franjas estiradas).
    `area_aspect`: ancho/alto del área de mosaico (decide la forma de cada hueco)."""
    weight = weights(windows, box)
    items = [(w["key"], *_center(w, box), weight[w["key"]] ** SOFTEN) for w in windows if w["key"] in weight]
    if not items:
        return None
    total = sum(i[3] for i in items)
    return _search(items, (0.0, 0.0, 1.0, 1.0, area_aspect), total, free_axis, mult, {})[1]


def first_leaf(tree):
    while isinstance(tree, dict):
        tree = tree["first"]
    return tree


def operations(tree) -> list:
    """Inserciones en orden: (nueva, objetivo, eje, proporción de dwindle, centro del objetivo).
    La primera no tiene objetivo (ocupa todo el workspace). El objetivo siempre es la primera hoja
    del primer hijo, ya colocada, y su hueco es exactamente la región del nodo."""
    ops = [(first_leaf(tree), None, None, None, None)]

    def walk(node):
        if not isinstance(node, dict):
            return
        rx, ry, rw, rh, _ = node["region"]
        ops.append((first_leaf(node["second"]), first_leaf(node["first"]), node["axis"],
                    round(2 * node["share"], 4), (rx + rw / 2, ry + rh / 2)))
        walk(node["first"])
        walk(node["second"])

    walk(tree)
    return ops


def _q(s: str) -> str:
    return json.dumps(s)


def lua_build(workspaces: list, options: dict, free_axis: bool) -> str:
    """Bloque Lua que mosaica cada workspace según su árbol. `workspaces`: [{"ops": operations(),
    "pids": {addr: pid}}]. `options`: valores actuales de dwindle a devolver al terminar.
    Sin dwindle en el workspace (modo de desplazamiento de Retro…), sólo se quita la flotación."""
    restore = ", ".join(f"{k} = {json.dumps(v)}" for k, v in options.items())
    out = ["(function()",
           "local cursor = hl.get_cursor_pos()",
           "local active = hl.get_active_window()",
           "local function W(a, p) local w = hl.get_window('address:' .. a); if w and w.pid == p then return w end end",
           "hl.config({ dwindle = { use_active_for_splits = true, smart_split = false, split_bias = 0, "
           "precise_mouse_move = false, force_split = 2 } })"]
    for ws in workspaces:
        pids = ws["pids"]
        new, _, _, _, _ = ws["ops"][0]
        out.append("do")
        out.append(f"local first = W({_q(new)}, {int(pids[new])})")
        out.append("if first then hl.dispatch(hl.dsp.window.float({ action = 'disable', window = first })) end")
        out.append("local dw = first and not first.floating and first.layout and first.layout.name == 'dwindle'")
        out.append("local ax, ay, aw, ah = 0, 0, 1, 1")
        out.append("if dw then ax, ay, aw, ah = first.at.x, first.at.y, math.max(1, first.size.x), math.max(1, first.size.y) end")
        out.append("local mine = dw and active and active.workspace and first.workspace and active.workspace.id == first.workspace.id")
        for new, target, axis, ratio, center in ws["ops"][1:]:
            mult = (0.01 if axis == "x" else 100) if free_axis else None
            cfg = f"default_split_ratio = {ratio}" + (f", split_width_multiplier = {mult}" if mult is not None else "")
            out.append("do")
            out.append(f"local n, t = W({_q(new)}, {int(pids[new])}), W({_q(target)}, {int(pids[target])})")
            out.append("if n then")
            out.append("if dw and t and not t.floating then")
            out.append(f"hl.config({{ dwindle = {{ {cfg} }} }})")
            out.append(f"hl.dispatch(hl.dsp.cursor.move({{ x = math.floor(ax + {center[0]} * aw), y = math.floor(ay + {center[1]} * ah) }}))")
            out.append("if mine then hl.dispatch(hl.dsp.focus({ window = t })) end")
            out.append("end")
            out.append("hl.dispatch(hl.dsp.window.float({ action = 'disable', window = n }))")
            out.append("end")
            out.append("end")
        out.append("end")
    out.append(f"hl.config({{ dwindle = {{ {restore} }} }})")
    out.append("if cursor then hl.dispatch(hl.dsp.cursor.move({ x = cursor.x, y = cursor.y })) end")
    out.append("if active then local now = hl.get_active_window(); if not now or now.address ~= active.address then "
               "hl.dispatch(hl.dsp.focus({ window = active })) end end")
    out.append("return hl.dsp.no_op()")
    out.append("end)()")
    return "\n".join(out)


def plan_workspaces(clients: list, tile: set, monitors: list, free_axis: bool, mult: float):
    """Árboles para cada workspace. `clients`: los de Hyprland en su orden (de abajo arriba), antes
    de recargar las reglas; `tile`: (dirección, PID) de las que pasan a mosaico. Un workspace con
    ventanas ya en mosaico (o sin monitor) se deja al camino simple. Devuelve (workspaces para
    lua_build, (dirección, PID) que se colocan así)."""
    by_ws = {}
    for stack, c in enumerate(clients):
        ws = c.get("workspace", {}).get("id", 0)
        if ws <= 0 or not c.get("address") or not c.get("mapped", True) or c.get("hidden"):
            continue
        by_ws.setdefault(ws, []).append((stack, c))
    result, handled = [], set()
    mons = {m.get("id"): m for m in monitors}
    for ws, entries in sorted(by_ws.items()):
        chosen = [(s, c) for s, c in entries if (c["address"], c.get("pid")) in tile]
        if not chosen or any(not c.get("floating") for _, c in entries):
            continue
        mon = mons.get(chosen[0][1].get("monitor"))
        if not mon:
            continue
        scale = mon.get("scale") or 1
        width, height = mon.get("width", 0) / scale, mon.get("height", 0) / scale
        if mon.get("transform", 0) % 2:
            width, height = height, width
        if width <= 0 or height <= 0:
            continue
        box = (mon.get("x", 0), mon.get("y", 0), width, height)
        wins = [{"key": c["address"], "rect": (*c.get("at", (0, 0)), *c.get("size", (0, 0))), "stack": s,
                 "tile": (c["address"], c.get("pid")) in tile} for s, c in entries]
        tree = plan(wins, box, width / height, free_axis, mult)
        if tree is None:
            continue
        result.append({"ops": operations(tree), "pids": {c["address"]: int(c.get("pid") or 0) for _, c in chosen}})
        handled |= {(c["address"], c.get("pid")) for _, c in chosen}
    return result, handled
