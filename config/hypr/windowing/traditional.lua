-- SPDX-License-Identifier: GPL-2.0-or-later
-- Política común de geometría para skins de escritorio tradicional. Sin IPC ni procesos.
local M = {}
local function clamp(v, lo, hi) return math.max(lo, math.min(v, hi)) end
M.clamp = clamp

function M.area(monitor, margin)
    for _, key in ipairs({"width", "height", "scale", "x", "y"}) do
        local n = monitor[key]
        if type(n) ~= "number" or n ~= n or math.abs(n) == math.huge then return nil end
    end
    if monitor.width <= 0 or monitor.height <= 0 or monitor.scale <= 0 then return nil end
    local w = math.floor(monitor.width / monitor.scale + .5)
    local h = math.floor(monitor.height / monitor.scale + .5)
    if (monitor.transform or 0) % 2 == 1 then w, h = h, w end
    local r = monitor.reserved or {}
    local l, t, right, b = r.left or r[1] or 0, r.top or r[2] or 0,
                            r.right or r[3] or 0, r.bottom or r[4] or 0
    w, h = w - l - right - 2 * margin, h - t - b - 2 * margin
    if w <= 0 or h <= 0 then return nil end -- monitor aún sin modo / reserva transitoria completa
    return { x = monitor.x + l + margin, y = monitor.y + t + margin, w = w, h = h }
end

-- Los límites de protocolo son de contenido; la política y reserved son del marco completo.
function M.size(size, area, border, hints, options)
    hints, options = hints or {}, options or {}
    local function axis(value, extent, padding, lo, hi, defaultMinimum, fraction)
        local maximum = math.max(1, extent * (options.maximum or 1) - padding)
        lo, hi = math.max(1, lo or 1), hi or math.huge
        maximum = math.min(hi, math.max(lo, maximum))
        -- Un único valor inicial para toda ventana normal redimensionable. Acotado en pantallas
        -- pequeñas, sin convertir la resolución de una pantalla grande en un mínimo enorme.
        local wanted = options.initial and math.max(value, math.min(defaultMinimum, extent * fraction - padding)) or value
        return math.floor(clamp(wanted, math.min(lo, hi), maximum) + .5)
    end
    return {
        w = axis(size.w, area.w, border.left + border.right, hints.minWidth, hints.maxWidth, 800, .5),
        h = axis(size.h, area.h, border.top + border.bottom, hints.minHeight, hints.maxHeight, 500, .55),
    }
end

function M.fit(rect, area, border, size)
    local fw, fh = size.w + border.left + border.right, size.h + border.top + border.bottom
    return { x = math.floor(clamp(rect.x, area.x, area.x + area.w - fw) + border.left),
             y = math.floor(clamp(rect.y, area.y, area.y + area.h - fh) + border.top),
             w = size.w, h = size.h }
end

-- Ajustes automáticos instantáneos por una etiqueta propia: no pisa overrides set_prop del
-- usuario. La etiqueta dura dos fotogramas incluso en pantallas de 60 Hz y se retira por identidad.
local fitting = {}
function M.apply(window, box)
    local resize = box.w ~= window.size.x or box.h ~= window.size.y
    local move = box.x ~= window.at.x or box.y ~= window.at.y
    if not resize and not move then return end
    local address, pid, stable = window.address, window.pid, window.stable_id
    local key = tostring(address)..":"..tostring(pid)..":"..tostring(stable)
    local token = {}
    fitting[key] = token
    hl.dispatch(hl.dsp.window.tag({tag="+bwm-fitting",window=window}))
    if resize then hl.dispatch(hl.dsp.window.resize({x=box.w,y=box.h,relative=false,window=window})) end
    if move then hl.dispatch(hl.dsp.window.move({x=box.x,y=box.y,relative=false,window=window})) end
    hl.timer(function()
        if fitting[key] ~= token then return end
        fitting[key] = nil
        if window.address == address and window.pid == pid and window.stable_id == stable and window.mapped then
            hl.dispatch(hl.dsp.window.tag({tag="-bwm-fitting",window=window}))
        end
    end, {type="oneshot",timeout=50})
end

-- Eventos de workspace/monitor/capas, sin sondeo permanente ni tamaños proporcionales. Sólo
-- se espera activamente si hay un traslado pendiente o durante los 2 s iniciales del cliente.
local records = {}
local function identity(w) return tostring(w.address)..":"..tostring(w.pid)..":"..tostring(w.stable_id) end
local function signature(a, mon)
    return table.concat({(mon.description and mon.description ~= "" and mon.description) or mon.name or mon.id,
                         a.x,a.y,a.w,a.h}, ":")
end
local schedule
local function check(r)
    local w = r.window
    if not w.mapped or identity(w) ~= r.key then records[r.key] = nil; return end
    local state, mon = r.query(w), w.monitor
    local area = mon and M.area(mon, r.margin)
    if not state or state.ready == false or not state.geometry or not area then
        r.retries = r.retries + 1
        if r.retries < 60 then schedule(r,32) end
        return
    end
    local g = state.geometry
    if g.interactive then
        r.grace = 0 -- el tamaño del usuario manda desde su primera interacción
        if g.liveFit then
            -- El plugin corrige dentro del movimiento, por el monitor del puntero. Tomar
            -- baseline impide repetir una corrección al soltar desde esta cola Lua.
            r.area=signature(area,mon)
            r.last={w=w.size.x,h=w.size.y}
        else schedule(r,16) end
        return
    end
    local now = signature(area, mon)
    if r.allowed(w,state) then
        local b = state.visible and state.borders or {left=0,top=0,right=0,bottom=0}
        local changed = now ~= r.area
        local grew = w.size.x ~= r.last.w or w.size.y ~= r.last.h
        local tooLarge = w.size.x+b.left+b.right > area.w or w.size.y+b.top+b.bottom > area.h
        if (changed and tooLarge) or (r.grace > 0 and grew) then
            local size = M.size({w=w.size.x,h=w.size.y},area,b,g,{maximum=changed and .90 or .85})
            -- Una ventana que cabe conserva tamaño Y posición elegidos al soltar, aunque
            -- cruce parcialmente la unión. No se agranda al volver a una pantalla mayor.
            if size.w ~= w.size.x or size.h ~= w.size.y then
                M.apply(w,M.fit({x=w.at.x-b.left,y=w.at.y-b.top},area,b,size))
            end
        end
    end
    r.area = now
    r.last = {w=w.size.x,h=w.size.y}
    r.retries = 0
    if r.grace > 0 then r.grace = r.grace - 1; schedule(r,50) end
end
schedule = function(r, delay)
    if r.scheduled then return end
    r.scheduled = true
    hl.timer(function()
        r.scheduled = false
        if records[r.key] == r then check(r) end
    end, {type="oneshot",timeout=delay})
end
function M.track(window,state,border,area,query,allowed,margin,opening)
    if not state or not state.geometry or not area then return end
    local key = identity(window)
    local r = {key=key,window=window,query=query,allowed=allowed,margin=margin,
               area=signature(area,window.monitor),last={w=window.size.x,h=window.size.y},
               grace=opening and 40 or 0,retries=0}
    records[key] = r
    if state.geometry.liveFit then
        hl.dispatch(hl.dsp.window.tag({tag="+bwm-fit-drag",window=window}))
    end
    if opening then schedule(r,50) end
end
if hl and hl.on then
    hl.on("window.move_to_workspace",function(w)
        local r = records[identity(w)]
        if r then schedule(r,16) end
    end)
    hl.on("window.close",function(w) records[identity(w)] = nil end)
    local function changed()
        for _,r in pairs(records) do schedule(r,16) end
    end
    hl.on("monitor.layout_changed",changed)
    hl.on("layer.opened",changed)
    hl.on("layer.closed",changed)
end
return M
