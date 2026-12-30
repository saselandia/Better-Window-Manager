-- SPDX-License-Identifier: GPL-2.0-or-later
-- Protección de la pantalla completa, común a todas las skins (la carga modules/fullscreen.lua).
--
-- Hyprland pone toda ventana flotante nueva encima de la que está a pantalla completa y le da el
-- foco; una en mosaico la saca de pantalla completa. Muchos juegos (Wine/Proton, SDL) piden
-- minimizarse al perder el foco, así que un aviso de Steam o Discord bastaba para tapar el juego o
-- hacerlo desaparecer. Aquí, como KWin (capa activa y prevención de robo de foco):
--   * una ventana que nadie ha pedido se abre detrás, sin foco, y sale al frente al terminar la
--     pantalla completa;
--   * una app en segundo plano que pide activarse sólo queda marcada como urgente;
--   * al volver a la ventana a pantalla completa, las flotantes ajenas pasan detrás;
--   * un juego al que se le quitó la pantalla completa para enfocar otra ventana la recupera al volver.
-- Lo que abre el usuario (lanzador, atajo, app recién arrancada), los diálogos de la propia app y las
-- ventanas fijadas se comportan como siempre. Excepción para una app: etiqueta `bwm-over-fullscreen`.
-- Sólo eventos, sin sondeo. Causas y pruebas: BWM_CONTEXT.md §3.471
local M = {}

local OPT_OUT = "bwm-over-fullscreen"
local FULLSCREEN = 2          -- 1 es maximizada: no se protege
local FOLLOW_MOUSE = 1        -- Desktop::FOCUS_REASON_FFM: el puntero pasó por encima, no es una elección
local USER_SECONDS = 5        -- margen desde el último atajo o lanzador hasta que aparece la ventana
local FRESH_SECONDS = 20      -- una app recién arrancada la ha abierto alguien ahora

-- Mismo criterio que la regla games-main-monitor (rules.lua) y bwm_windows.is_game
local GAME_CLASSES = { "^steam_app_%d+$", "^steam_proton$", "^gamescope$", "%.exe$" }
local GAME_ENV = { "SteamAppId", "SteamGameId", "LUTRIS_GAME_UUID", "HEROIC_APP_NAME" }
-- Métodos de entrada y piezas de BWM: tienen que verse siempre
local ALWAYS_OVER = { "^fcitx", "^ibus", "^org%.bwm%.", "^hyprland%-dialog$" }
-- Capas desde las que el usuario abre cosas; no los avisos ni el OSD, que se cierran solos
local LAUNCHERS = { "^rofi", "^krunner", "^bwm%-r4%-popup$", "^bwm%-r4%-tray%-menu$", "^bwm%-plasma%-overview$",
    "^omarchy%-menu$", "^omarchy%-dock", "^omarchy%-keyboard%-panel", "^quickshell:overview$",
    "^quickshell:sidebar", "^quickshell:dock$", "^quickshell:popup$", "^quickshell:plasmaMenu$",
    "^quickshell:wStartMenu$", "^quickshell:overlay$" }

local function matches(value, patterns)
    value = value or ""
    for _, pattern in ipairs(patterns) do
        if value:find(pattern) then return true end
    end
    return false
end

local function identity(w)
    return tostring(w.address) .. ":" .. tostring(w.pid) .. ":" .. tostring(w.stable_id)
end

local function has_tag(w, name)
    for _, tag in ipairs(w.tags or {}) do
        if tag:gsub("%*$", "") == name then return true end
    end
    return false
end

local function is_fullscreen(w)
    return w ~= nil and w.mapped ~= false and (w.fullscreen or 0) >= FULLSCREEN
end

local function dispatch(action) return pcall(hl.dispatch, action) end
local function set_prop(w, prop, value) dispatch(hl.dsp.window.set_prop({ prop = prop, value = value, window = w })) end
local function zorder(w, mode) dispatch(hl.dsp.window.alter_zorder({ mode = mode, window = w })) end

-- El evento llega a mitad del cambio de foco o de estado: se actúa cuando ha terminado
local function later(fn, delay)
    hl.timer(fn, { type = "oneshot", timeout = delay or 1 })
end

-- /proc: sólo al abrirse o activarse una ventana habiendo otra a pantalla completa ------------------

local function read(path)
    local file = io.open(path, "r")
    if not file then return nil end
    local text = file:read("a")
    file:close()
    return text
end

-- Padre y arranque (tics desde el inicio del equipo); el nombre del proceso puede llevar espacios
function M.parse_stat(text)
    local rest = text and text:match("^.*%)%s+(.*)$")
    if not rest then return nil end
    local fields = {}
    for field in rest:gmatch("%S+") do fields[#fields + 1] = field end
    return tonumber(fields[2]), tonumber(fields[20])
end

local function process(pid)
    if type(pid) ~= "number" or pid <= 1 then return nil end
    return M.parse_stat(M.read("/proc/" .. math.floor(pid) .. "/stat"))
end

local function just_started(pid)
    local _, start = process(pid)
    local uptime = tonumber((M.read("/proc/uptime") or ""):match("^[%d.]+"))
    return start ~= nil and uptime ~= nil and uptime - start / 100 < FRESH_SECONDS
end

local function descends_from(pid, ancestor)
    for _ = 1, 16 do
        if not pid or pid <= 1 then return false end
        if pid == ancestor then return true end
        pid = process(pid)
    end
    return false
end

local function is_game(w)
    if matches((w.class or ""):lower(), GAME_CLASSES) or w.content_type == "game" then return true end
    if type(w.pid) ~= "number" or w.pid <= 1 then return false end
    local environ = M.read("/proc/" .. math.floor(w.pid) .. "/environ")
    if not environ then return false end
    environ = "\0" .. environ
    for _, name in ipairs(GAME_ENV) do
        if environ:find("\0" .. name .. "=", 1, true) then return true end
    end
    return false
end

-- Decisiones -----------------------------------------------------------------------------------------

local user_at = -math.huge
local function user_action() user_at = os.time() end
local function user_recently() return os.time() - user_at <= USER_SECONDS end

local function workspace_windows(ws)
    if not ws or not ws.id or ws.id < 1 then return {} end -- especiales y minimizadas, aparte
    return hl.get_workspace_windows(tostring(ws.id)) or {}
end

local function fullscreen_on(ws, except)
    for _, w in ipairs(workspace_windows(ws)) do
        if is_fullscreen(w) and w.address ~= except.address then return w end
    end
    return nil
end

-- Diálogos y ventanas de la propia app, o del juego que ella misma lanza
local function related(w, full)
    if w.pid == full.pid then return true end
    if (w.class or "") ~= "" and w.class == full.class then return true end
    return descends_from(w.pid, full.pid)
end

-- ¿Puede `w` ponerse delante de `full`?
local function may_cover(w, full)
    return w.pinned or has_tag(w, OPT_OUT) or matches(w.class, ALWAYS_OVER) or related(w, full)
        or user_recently() or just_started(w.pid) or is_game(w)
end

-- Ventanas abiertas detrás -----------------------------------------------------------------------------

local quiet = {}      -- identidad -> valor de on_focus_under_fullscreen que hay que reponer
local waiting = {}    -- identidad -> { window, workspace }
local full = {}       -- identidad de las que están a pantalla completa
local displaced = {}  -- las que la perdieron porque se enfocó otra ventana -> esa otra
local leaving = nil   -- la que acaba de dejarla, hasta saber si fue por eso

local function set_under(value)
    pcall(hl.config, { misc = { on_focus_under_fullscreen = value } })
end

local function end_quiet(key)
    local previous = quiet[key]
    if previous == nil then return false end
    quiet[key] = nil
    if next(quiet) == nil then set_under(previous) end
    return true
end

-- Antes de que Hyprland la coloque y le dé el foco
local function on_open_early(w)
    local covered = fullscreen_on(w.workspace, w)
    if not covered or may_cover(w, covered) then return end
    local _, previous = next(quiet)
    if previous == nil then
        previous = tonumber(hl.get_config and hl.get_config("misc.on_focus_under_fullscreen")) or 2
    end
    quiet[identity(w)] = previous
    set_prop(w, "no_focus", "1")
    set_under(0) -- una ventana en mosaico no saca a la otra de pantalla completa
end

local function on_open(w)
    local key = identity(w)
    if not end_quiet(key) then return end
    set_prop(w, "no_focus", "unset")
    if is_fullscreen(w) then
        -- Pidió ella misma la pantalla completa: ha relevado a la otra, así que lleva el foco
        dispatch(hl.dsp.focus({ window = w }))
        return
    end
    if w.floating then zorder(w, "bottom") end
    waiting[key] = { window = w, workspace = w.workspace and w.workspace.id }
end

-- Una app pide atención. Hyprland emite el evento justo antes de decidir si le da el foco
local function on_urgent(w)
    local active = hl.get_active_window()
    if not is_fullscreen(active) or active.address == w.address or may_cover(w, active) then return end
    set_prop(w, "focus_on_activate", "0")
    local key = identity(w)
    later(function()
        if w.mapped ~= false and identity(w) == key then set_prop(w, "focus_on_activate", "unset") end
    end)
end

-- Deja `w`, a pantalla completa, por delante de las flotantes ajenas. También la llama
-- bwm_windows.focus_body_lua (Alt+Tab, paneles, dock) cuando `w` ya tenía el foco.
function M.front(w)
    if not is_fullscreen(w) then return end
    local windows = workspace_windows(w.workspace)
    for i = #windows, 1, -1 do -- de la más alta a la más baja: conservan su orden
        local other = windows[i]
        if other.address ~= w.address and other.floating and not other.pinned and other.allowed_over_fullscreen ~= false
            and not is_fullscreen(other) and not has_tag(other, OPT_OUT)
            and not matches(other.class, ALWAYS_OVER) and not related(other, w) then
            zorder(other, "bottom")
        end
    end
end

local function on_active(w, reason)
    if not w then return end
    local key = identity(w)
    if leaving and leaving.key ~= key and w.workspace and w.workspace.id == leaving.workspace then
        displaced[leaving.key] = w -- Hyprland la sacó de pantalla completa para enfocar `w`
        leaving = nil
    end
    if reason == FOLLOW_MOUSE then return end
    if displaced[key] then
        displaced[key] = nil
        later(function()
            local active = hl.get_active_window()
            if active and identity(active) == key and not is_fullscreen(active) and is_game(active) then
                dispatch(hl.dsp.window.fullscreen({ mode = "fullscreen", action = "set", window = active }))
            end
        end)
    elseif is_fullscreen(w) then
        later(function()
            local active = hl.get_active_window()
            if active and identity(active) == key then M.front(active) end
        end)
    end
end

-- Terminó la pantalla completa del workspace: lo que esperaba detrás sale, sin quitar el foco
local function release(id)
    local shown = false
    for key, entry in pairs(waiting) do
        local w = entry.window
        if w.mapped == false or identity(w) ~= key then
            waiting[key] = nil
        elseif w.workspace and w.workspace.id == id and not fullscreen_on(w.workspace, w) then
            waiting[key] = nil
            if w.floating then
                zorder(w, "top")
                shown = true
            end
        end
    end
    local active = shown and hl.get_active_window()
    if active and active.floating then zorder(active, "top") end
end

-- XWayland conserva la última petición de pantalla completa del cliente y Hyprland la repite con
-- cualquier otra, como la de minimizarse al perder el foco: el juego volvía a taparlo todo y la
-- ventana elegida se quedaba con el foco detrás, sin recibir teclas.
local function undo_replay(w, key)
    later(function()
        local chosen = displaced[key]
        local active = hl.get_active_window()
        if not chosen or not is_fullscreen(w) or identity(w) ~= key or (active and identity(active) == key) then return end
        dispatch(hl.dsp.window.fullscreen({ mode = "fullscreen", action = "unset", window = w }))
        if chosen.mapped ~= false then dispatch(hl.dsp.focus({ window = chosen })) end
        displaced[key] = chosen
    end)
end

local function on_fullscreen(w)
    local key = identity(w)
    if is_fullscreen(w) then
        full[key] = true
        if displaced[key] then undo_replay(w, key) end
        return
    end
    if not full[key] then return end
    full[key] = nil
    local id = w.workspace and w.workspace.id
    leaving = { key = key, workspace = id }
    later(function()
        if leaving and leaving.key == key then leaving = nil end
        release(id)
    end)
end

local function on_close(w)
    local key = identity(w)
    end_quiet(key)
    waiting[key], displaced[key] = nil, nil
    if full[key] then
        full[key] = nil
        local id = w.workspace and w.workspace.id
        later(function() release(id) end)
    end
end

-- Super y Alt (evdev + 8), solos o en combinación. Ctrl no: los juegos lo usan sin parar
local MODIFIERS = { [64] = true, [133] = true, [134] = true }
local SUPER = { [133] = true, [134] = true }
local held = {}
local function on_key(code, _, state)
    if MODIFIERS[code] then
        held[code] = state == 1 or nil
        if SUPER[code] then user_action() end
    elseif state == 1 and next(held) then
        user_action()
    end
end

local function on(name, handler)
    hl.on(name, function(...)
        local ok, err = pcall(handler, ...)
        if not ok then print("BWM fullscreen " .. name .. ": " .. tostring(err)) end
    end)
end

M.read = read
M.is_game = is_game

-- Hyprland 0.55 no lo tiene y pedirlo saldría como error de configuración: allí cuentan los
-- lanzadores y las apps recién arrancadas
function M.has_key_event()
    local major, minor = tostring(hl.version and hl.version() or ""):match("(%d+)%.(%d+)")
    return major ~= nil and (tonumber(major) > 0 or tonumber(minor) >= 56)
end

function M.setup()
    on("window.open_early", on_open_early)
    on("window.open", on_open)
    on("window.urgent", on_urgent)
    on("window.active", on_active)
    on("window.fullscreen", on_fullscreen)
    on("window.close", on_close)
    if M.has_key_event() then on("input.keyboard.key", on_key) end
    on("layer.closed", function(layer)
        if matches(layer.namespace, LAUNCHERS) then user_action() end
    end)
    for _, w in ipairs(hl.get_windows and hl.get_windows() or {}) do
        if is_fullscreen(w) then full[identity(w)] = true end
    end
end

return M
