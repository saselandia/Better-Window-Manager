-- -----------------------------------------------------
-- Colocación de ventanas nuevas de Breeze (Kde plasma), como «Mínimo solapamiento» (Smart), la
-- política de KWin: una ventana nueva va al hueco libre del escritorio en vez de encima de otra.
-- La carga modules/appearance.lua sólo en esta skin.
--
-- Hyprland centra las ventanas flotantes; aquí, al abrirse, se busca la posición que menos tape a
-- las demás del mismo workspace. Si el centro está libre se queda en el centro (lo que haría
-- Hyprland); si no, la posición libre más arriba y a la izquierda, como KWin; sin hueco libre, la
-- que menos se solapa. Se ajusta su tamaño inicial al área útil y la barra Breeze (breezebars),
-- el margen y el hueco del bloque «traditional» de skins/plasma/skin.json.
-- -----------------------------------------------------

local EDGE_MARGIN = 10
local GAP = 10
local kwin = package.loaded["skins.plasma.hypr.kwin"] or {}

-- Ventanas con su sitio propio (reglas de modules/rules.lua) o colocadas por otro mecanismo
local KEEP_CLASSES = {
    "^steam_app_%d+$", "^gamescope$", "%.exe$", "%.EXE$", "^aquamarine$", "^org%.omarchy%.", "^omacalc$", "^hyprland%-run$", "^bwm%-", "^xdg%-desktop%-portal",
}
local KEEP_TITLES = { "^Open%f[%W]", "^Save%f[%W]", "^Select%f[%W]", "^Abrir%f[%W]", "^Guardar%f[%W]", "^Seleccionar%f[%W]" }

local function matches(value, patterns)
    value = value or ""
    for _, pattern in ipairs(patterns) do
        if value:find(pattern) then
            return true
        end
    end
    return false
end

-- Geometría reutilizable por las skins tradicionales; Breeze conserva aquí Smart y kwinrc.
local geometry = require("windowing.traditional")
local live_fit=hl.plugin and hl.plugin.breezebars and hl.plugin.breezebars.drag_fit
if live_fit then live_fit({enabled=true,margin=EDGE_MARGIN}) end
hl.window_rule({name="bwm-fitting-no-animation",match={tag="bwm-fitting"},no_anim=true})
-- Los temporizadores se destruyen al recargar; retirar sólo nuestra etiqueta temporal si quedó.
for _, w in ipairs(hl.get_windows and hl.get_windows() or {}) do
    for _, tag in ipairs(w.tags or {}) do
        local clean=tag:gsub("%*$", "")
        if clean == "bwm-fitting" or clean == "bwm-fit-drag" then
            hl.dispatch(hl.dsp.window.tag({tag="-"..clean,window=w}))
        end
    end
end
local function work_area(monitor) return geometry.area(monitor, EDGE_MARGIN) end
local function query(window)
    local fn = hl.plugin and hl.plugin.breezebars and hl.plugin.breezebars.decoration
    if not fn then return nil end
    local ok, state = pcall(fn, window.address, window.pid)
    return ok and state or nil
end
local function protected(window, state)
    for _, tag in ipairs(window.tags or {}) do
        tag = tag:gsub("%*$", "")
        if tag == "bwm-keep-geometry" or tag == "bwm-ignore-kwin-rules" or tag == "snapped"
            or tag:find("^snapped_") or tag:find("^bwm%-max")
            or tag:find("^bwm%-kwin%-rule%-screen%-") or tag:find("^bwm%-kwin%-rule%-size%-") or tag:find("^bwm%-kwin%-rule%-position%-") then return true end
    end
    return state and state.geometry and state.geometry.explicitGeometry
end
local function eligible(window, state)
    local ws, mon = window.workspace, window.monitor
    return window.floating and window.mapped ~= false and not window.hidden and not window.pinned
        and (window.fullscreen or 0) == 0 and (window.fullscreen_client or 0) == 0
        and ws and ws.id and ws.id > 0 and ws.id ~= 99 and mon and mon.width and mon.width > 0
        and mon.height and mon.height > 0 and mon.scale and mon.scale > 0
        and not protected(window, state) and not matches(window.class, KEEP_CLASSES)
        and not matches(window.title, KEEP_TITLES)
end
local function normal(state)
    local g = state and state.geometry
    return not g or (g.normal and not g.parent and not g.fixed)
end
-- F7: same committed frame as IPC/quick-tile, queried in-process without class heuristics.
local function borders(window)
    local zero = { left = 0, top = 0, right = 0, bottom = 0 }
    local query = hl.plugin and hl.plugin.breezebars and hl.plugin.breezebars.decoration
    if not query then return zero end
    local ok, state = pcall(query, window.address, window.pid)
    if not ok or not state then return zero end
    if state.ready == false then return nil end
    if not state.visible then return zero end
    for side in pairs(zero) do
        local n = state.borders and state.borders[side]
        if type(n) == "number" and n == n and n < math.huge then zero[side] = math.max(0, n) end
    end
    return zero
end
local function clamp(value, low, high) return math.max(low, math.min(value, high)) end
local function frame(window, border)
    return { x = window.at.x - border.left, y = window.at.y - border.top,
             w = window.size.x + border.left + border.right, h = window.size.y + border.top + border.bottom }
end

local function overlap(a, b)
    local w = math.min(a.x + a.w, b.x + b.w + GAP) - math.max(a.x, b.x - GAP)
    local h = math.min(a.y + a.h, b.y + b.h + GAP) - math.max(a.y, b.y - GAP)
    if w <= 0 or h <= 0 then
        return 0
    end
    return w * h
end

local function total_overlap(rect, others)
    local sum = 0
    for _, other in ipairs(others) do
        sum = sum + overlap(rect, other)
    end
    return sum
end

local function best_position(size, area, others)
    local function clamp(value, low, high)
        return math.max(low, math.min(value, high))
    end
    local max_x, max_y = area.x + area.w - size.w, area.y + area.h - size.h

    local center = {
        x = math.floor(area.x + (area.w - size.w) / 2),
        y = math.floor(area.y + (area.h - size.h) / 2),
        w = size.w,
        h = size.h,
    }
    if total_overlap(center, others) == 0 then
        return center
    end

    -- Candidatas como KWin: los bordes del área y los de cada ventana (a su lado, con el hueco)
    local xs, ys = { area.x, max_x }, { area.y, max_y }
    for _, other in ipairs(others) do
        table.insert(xs, other.x + other.w + GAP)
        table.insert(xs, other.x - GAP - size.w)
        table.insert(ys, other.y + other.h + GAP)
        table.insert(ys, other.y - GAP - size.h)
    end

    local best, best_score
    for _, x in ipairs(xs) do
        for _, y in ipairs(ys) do
            local rect = { x = clamp(x, area.x, max_x), y = clamp(y, area.y, max_y), w = size.w, h = size.h }
            local score = total_overlap(rect, others)
            if not best
                or score < best_score
                or (score == best_score and (rect.y < best.y or (rect.y == best.y and rect.x < best.x))) then
                best, best_score = rect, score
            end
        end
    end
    return best
end

local function place(window)
    local state = query(window)
    if not eligible(window, state) then return end
    if state and state.geometry and state.geometry.interactive then return false end
    local own_border = borders(window)
    if not own_border then return false end -- wait for the initial X11 reply / xdg commit
    local workspace, monitor = window.workspace, window.monitor
    if not workspace or not workspace.id or workspace.id < 1 or not monitor or not monitor.width then
        return
    end
    if matches(window.class, KEEP_CLASSES) or matches(window.title, KEEP_TITLES) then
        return
    end

    local area = work_area(monitor)
    if not area then return false end
    local supported = state and state.geometry
    local main = normal(state)
    local content = geometry.size({ w=window.size.x, h=window.size.y }, area, own_border,
        state and state.geometry, {maximum=main and .85 or 1, initial=main})
    -- El plugin anterior no expone reglas estáticas ni parentesco: conservar su comportamiento
    -- hasta el próximo login, sin imponerle tamaños que puedan pisar una regla del usuario.
    if not supported then content = {w=window.size.x,h=window.size.y} end
    local size = {w=content.w+own_border.left+own_border.right, h=content.h+own_border.top+own_border.bottom}
    if not supported and (size.w > area.w or size.h > area.h) then return end
    local others, secondary = {}, not main
    for _, other in ipairs(hl.get_workspace_windows(workspace.id) or {}) do
        if other.address ~= window.address and other.mapped and not other.hidden then
            -- Con el plugin anterior se conserva la colocación previa; con datos nativos,
            -- el parentesco/tipo decide qué es un diálogo, nunca el PID compartido.
            if not supported and other.pid == window.pid then return end
            local other_border = borders(other)
            if not other_border then return false end
            table.insert(others, frame(other, other_border))
        end
    end
    local policy = kwin.placement or "Smart"
    if policy == "NoPlacement" then return end
    if not supported and (policy == "OnMainWindow" or (#others == 0 and (policy == "Smart" or policy == "Default"))) then return end
    local rect
    if secondary or policy == "OnMainWindow" or (#others == 0 and (policy == "Smart" or policy == "Default")
            and content.w == window.size.x and content.h == window.size.y)
        or size.w > area.w or size.h > area.h then
        rect = {x=window.at.x-own_border.left, y=window.at.y-own_border.top}
    elseif policy == "Centered" then
        rect = { x = area.x + (area.w - size.w) / 2, y = area.y + (area.h - size.h) / 2 }
    elseif policy == "Random" then
        rect = { x = area.x + math.random(0, math.floor(area.w - size.w)),
                 y = area.y + math.random(0, math.floor(area.h - size.h)) }
    elseif policy == "ZeroCornered" then
        rect = { x = area.x, y = area.y }
    elseif policy == "UnderMouse" then
        local pos = hl.get_cursor_pos()
        rect = { x = clamp(pos.x - size.w / 2, area.x, area.x + area.w - size.w),
                 y = clamp(pos.y - size.h / 2, area.y, area.y + area.h - size.h) }
    elseif policy == "Maximizing" then
        hl.dispatch(hl.dsp.window.fullscreen({ window = window, mode = 1, action = "set" }))
        return
    else
        -- Smart, Default y valores desconocidos: mínimo solapamiento.
        rect = best_position(size, area, others)
    end
    local box = geometry.fit(rect, area, own_border, content)
    geometry.apply(window, box)
    if main then geometry.track(window, state, own_border, area, query,
        function(w, s) return eligible(w, s) and normal(s) end, EDGE_MARGIN, true) end
end

local function on_open(window, attempt, address, pid, stable)
    if not window or window.address ~= address or window.pid ~= pid or window.stable_id ~= stable or window.mapped == false then return end
    local ok, result = pcall(place, window)
    if not ok then print("BWM placement: " .. tostring(result))
    elseif result == false and attempt < 10 and hl.timer then
        hl.timer(function() on_open(window, attempt + 1, address, pid, stable) end, { type = "oneshot", timeout = 30 })
    end
end
hl.on("window.open", function(window) on_open(window, 0, window.address, window.pid, window.stable_id) end)

-- Al recargar/cambiar de skin, tomar baseline sin redimensionar ventanas ya abiertas.
for _, window in ipairs(hl.get_windows and hl.get_windows() or {}) do
    local state = query(window)
    if eligible(window, state) and normal(state) then
        local b = borders(window)
        if b then geometry.track(window, state, b, work_area(window.monitor), query,
            function(w, s) return eligible(w, s) and normal(s) end, EDGE_MARGIN) end
    end
end
