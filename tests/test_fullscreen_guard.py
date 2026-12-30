"""Pantalla completa: windowing/fullscreen.lua con un `hl` simulado, y los guards de Python."""
import importlib.util
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "config/hypr/scripts"
sys.path.insert(0, str(SCRIPTS))
import bwm_windows  # noqa: E402


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Compositor mínimo: apilado (última = la más alta), foco y pantalla completa como en Hyprland 0.56
FAKE = r'''
local handlers, timers, windows, props, calls = {}, {}, {}, {}, {}
local active, under = nil, 2
local function noop(name) return function(a) return { name = name, args = a } end end
local function emit(name, ...) for _, h in ipairs(handlers[name] or {}) do h(...) end end
local function settle()
    while #timers > 0 do local t = table.remove(timers, 1); t() end
end
local function focus(w, reason)
    active = w
    emit("window.active", w, reason or 3)
end
local function fullscreen(w, value)
    if w.fullscreen == value then return end
    w.fullscreen = value
    emit("window.fullscreen", w)
end
hl = {
    version = function() return VERSION end,
    on = function(name, h)
        if name == "input.keyboard.key" and VERSION == "0.55.4" then error("unknown event") end
        handlers[name] = handlers[name] or {}
        table.insert(handlers[name], h)
    end,
    timer = function(fn) table.insert(timers, fn) end,
    config = function(c) under = c.misc.on_focus_under_fullscreen end,
    get_config = function() return under end,
    get_windows = function() return windows end,
    get_active_window = function() return active end,
    get_workspace_windows = function(id)
        local out = {}
        for _, w in ipairs(windows) do if tostring(w.workspace.id) == id then out[#out + 1] = w end end
        return out
    end,
    dsp = { focus = noop("focus"), window = { set_prop = noop("prop"), alter_zorder = noop("z"), fullscreen = noop("fs") } },
    dispatch = function(d)
        local a = d.args
        calls[#calls + 1] = d.name
        if d.name == "prop" then props[a.window.address .. "." .. a.prop] = a.value
        elseif d.name == "focus" then focus(a.window)
        elseif d.name == "fs" then fullscreen(a.window, a.action == "set" and 2 or 0)
        elseif d.name == "z" then
            for i, w in ipairs(windows) do if w == a.window then table.remove(windows, i) break end end
            table.insert(windows, a.mode == "top" and #windows + 1 or 1, a.window)
            a.window.allowed_over_fullscreen = a.mode == "top"
        end
    end,
}
local guard = dofile(MODULE)
local started = {}   -- pid -> segundos en marcha; los demás llevan una hora
local parents, environ = {}, {}
guard.read = function(path)
    if path == "/proc/uptime" then return "10000.00 1.0" end
    local pid = tonumber(path:match("^/proc/(%d+)/"))
    if path:find("environ") then return environ[pid] end
    local ticks = (10000 - (started[pid] or 3600)) * 100
    return pid .. " (app con ) y espacios) S " .. (parents[pid] or 1) .. (" 0"):rep(17) .. " " .. ticks .. " 0"
end
local clock = 1000
os.time = function() return clock end
guard.setup()
local serial = 0
local function make(class, pid, extra)
    serial = serial + 1
    local w = { address = "0x" .. serial, stable_id = serial, pid = pid, class = class, title = class, mapped = true,
        floating = true, fullscreen = 0, workspace = { id = 1 }, tags = {}, allowed_over_fullscreen = true }
    for k, v in pairs(extra or {}) do w[k] = v end
    return w
end
-- Como mapWindow: open_early, foco (salvo no_focus) y open
local function open(w)
    table.insert(windows, w)
    emit("window.open_early", w)
    if props[w.address .. ".no_focus"] ~= "1" then
        if not w.floating and under == 2 then
            for _, o in ipairs(windows) do if o.fullscreen == 2 then fullscreen(o, 0) end end
        end
        focus(w, 16)
    end
    emit("window.open", w)
    settle()
    return w
end
local function game(extra)
    local g = open(make("steam_app_10", 100, extra))
    fullscreen(g, 2)
    settle()
    return g
end
local function above(a, b)
    for _, w in ipairs(windows) do
        if w == a then return false elseif w == b then return true end
    end
end
local function check(ok, what) if not ok then error(what, 2) end end
'''


@unittest.skipUnless(shutil.which("lua"), "lua no está instalado")
class PolicyTests(unittest.TestCase):
    def lua(self, body, version="0.56.2"):
        code = f'MODULE = "{ROOT}/config/hypr/windowing/fullscreen.lua"\nVERSION = "{version}"\n{FAKE}\n{body}'
        out = subprocess.run(["lua", "-"], input=code, text=True, capture_output=True, timeout=10)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertNotIn("BWM fullscreen", out.stdout)

    def test_unrequested_window_opens_behind_without_focus(self):
        for floating in ("true", "false"):
            with self.subTest(floating=floating):
                self.lua(f'''
                    local g = game()
                    local w = open(make("discord", 200, {{ floating = {floating} }}))
                    check(active == g and g.fullscreen == 2, "el juego pierde el foco o la pantalla completa")
                    check(not w.floating or above(g, w), "queda encima")
                    check(under == 2 and props[w.address .. ".no_focus"] == "unset", "ajustes sin reponer")
                    emit("window.close", g); g.mapped = false; g.fullscreen = 0; active = nil; settle()
                    check(not w.floating or windows[#windows] == w, "no reaparece al terminar")''')

    def test_requested_and_related_windows_come_to_front(self):
        for name, setup in {
            "misma app": 'local w = open(make("otra", 100))',
            "misma clase": 'local w = open(make("steam_app_10", 300))',
            "hija del juego": 'parents[300] = 100; local w = open(make("otra", 300))',
            "recién arrancada": 'started[300] = 3; local w = open(make("firefox", 300))',
            "tras el lanzador": 'emit("layer.closed", { namespace = "krunner" }); local w = open(make("firefox", 300))',
            "tras un atajo": 'emit("input.keyboard.key", 133, 0, 1); local w = open(make("firefox", 300))',
            "etiqueta": 'local w = open(make("otra", 300, { tags = { "bwm-over-fullscreen*" } }))',
            "fijada": 'local w = open(make("pip", 300, { pinned = true }))',
        }.items():
            with self.subTest(name):
                self.lua(f'local g = game()\n{setup}\ncheck(active == w and above(w, g), "no sale delante")')

    def test_old_user_action_and_notifications_do_not_count(self):
        self.lua('''local g = game()
            emit("input.keyboard.key", 133, 0, 1); emit("input.keyboard.key", 133, 0, 0); clock = clock + 10
            emit("layer.closed", { namespace = "notifications" })
            emit("input.keyboard.key", 37, 0, 1) -- Ctrl: agacharse
            open(make("discord", 200)); check(active == g, "roba el foco")''')

    def test_other_workspace_is_untouched(self):
        self.lua('''game(); local w = open(make("discord", 200, { workspace = { id = 2 } }))
            check(active == w and props[w.address .. ".no_focus"] == nil, "afecta a otro workspace")''')

    def test_window_that_goes_fullscreen_takes_over(self):
        self.lua('''game(); local w = make("mpv", 200)
            table.insert(windows, w); emit("window.open_early", w); w.fullscreen = 2; emit("window.open", w); settle()
            check(active == w, "a pantalla completa y sin foco")''')

    def test_background_activation_is_blocked_only_once(self):
        self.lua('''local w = open(make("discord", 200)); game()
            emit("window.urgent", w)
            check(props[w.address .. ".focus_on_activate"] == "0", "puede robar el foco")
            settle(); check(props[w.address .. ".focus_on_activate"] == "unset", "bloqueo permanente")''')

    def test_returning_to_fullscreen_hides_unrelated_windows(self):
        self.lua('''local a = open(make("discord", 200)); local b = open(make("spotify", 201)); local g = game()
            local dialog = open(make("steam_app_10", 100)); local pip = open(make("pip", 300, { pinned = true }))
            for _, w in ipairs({ a, b }) do hl.dispatch(hl.dsp.window.alter_zorder({ mode = "top", window = w })) end
            focus(g, 1); settle(); check(above(b, g), "pasar el puntero no es elegir")
            focus(g, 3); settle()
            check(above(g, a) and above(g, b) and above(b, a), "siguen delante o cambian de orden")
            check(above(dialog, g) and above(pip, g), "oculta ventanas propias o fijadas")''')

    def test_game_recovers_fullscreen_only_when_chosen_again(self):
        self.lua('''local w = open(make("kitty", 200, { floating = false })); local g = game({ floating = false })
            fullscreen(g, 0); focus(w, 3); settle(); check(g.fullscreen == 0)
            focus(g, 1); settle(); check(g.fullscreen == 0, "con sólo pasar el puntero")
            focus(w, 1); focus(g, 5); settle(); check(g.fullscreen == 2, "no la recupera")
            fullscreen(g, 0); settle(); focus(w, 3); focus(g, 3); settle()
            check(g.fullscreen == 0, "la dejó el juego: no se fuerza")''')

    def test_replayed_xwayland_request_does_not_cover_the_chosen_window(self):
        self.lua('''local w = open(make("kitty", 200, { floating = false })); local g = game({ floating = false })
            fullscreen(g, 0); focus(w, 3); fullscreen(g, 2); active = nil; settle()
            check(g.fullscreen == 0 and active == w, "el juego tapa la ventana elegida")
            focus(g, 3); settle(); check(g.fullscreen == 2, "ya no la recupera")''')

    def test_hyprland_055_has_no_key_event(self):
        self.lua('local g = game(); open(make("discord", 200)); check(active == g)', "0.55.4")


class PythonGuardTests(unittest.TestCase):
    def test_client_minimize_requests(self):
        ignore = load("toggle-minimize").ignore_client_minimize
        game = {"address": "0x1", "class": "steam_app_10", "fullscreen": 0}
        app = {"address": "0x2", "class": "firefox", "fullscreen": 0}
        self.assertTrue(ignore(dict(game, fullscreen=2), "0x1"))
        self.assertTrue(ignore(dict(app, fullscreen=2), "0x2"))
        self.assertTrue(ignore(game, "0x2"))
        self.assertFalse(ignore(game, "0x1"))
        self.assertFalse(ignore(app, "0x1"))
        self.assertFalse(ignore(dict(app, fullscreen=1), "0x2"))

    def test_game_criterion(self):
        for name in ("steam_app_1", "Juego.EXE", "gamescope", "steam_proton"):
            self.assertTrue(bwm_windows.is_game({"class": name}), name)
        for name in ("steam", "firefox", "gamescope-helper", ""):
            self.assertFalse(bwm_windows.is_game({"class": name}), name)
        with mock.patch("builtins.open", mock.mock_open(read_data=b"A=1\0SteamAppId=5\0")):
            self.assertTrue(bwm_windows.is_game({"class": "x", "pid": 50}))
        with mock.patch("builtins.open", mock.mock_open(read_data=b"NoSteamAppId=5\0")):
            self.assertFalse(bwm_windows.is_game({"class": "x", "pid": 50}))

    def test_offscreen_helpers_are_not_centred_over_fullscreen(self):
        wg = load("window-guard")
        helper = {"address": "0x2", "pid": 9, "mapped": True, "floating": True, "fullscreen": 0, "monitor": 0,
                  "at": [-5000, 0], "size": [300, 100], "workspace": {"id": 1, "name": "1"}}
        monitor = {"id": 0, "x": 0, "y": 0, "width": 1920, "height": 1080, "scale": 1, "transform": 0,
                   "activeWorkspace": {"id": 1}}
        for fullscreen, workspace, moved in ((2, 1, False), (2, 2, True), (1, 1, True)):
            full = {"address": "0x1", "fullscreen": fullscreen, "workspace": {"id": workspace, "name": str(workspace)}}
            with self.subTest(fullscreen=fullscreen, workspace=workspace), \
                 mock.patch.object(wg, "hyprctl_json", side_effect=lambda q: [full, helper] if q == "clients" else [monitor]), \
                 mock.patch.object(wg, "dispatch") as dispatch:
                wg.check_window("0x2")
                self.assertEqual(dispatch.called, moved)

    def test_focus_from_alttab_and_dock_uses_the_same_policy(self):
        self.assertIn('package.loaded["windowing.fullscreen"]', bwm_windows.focus_body_lua())


if __name__ == "__main__":
    unittest.main()
