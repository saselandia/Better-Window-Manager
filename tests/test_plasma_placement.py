import json
import shutil
import subprocess
import unittest
from pathlib import Path

PLACEMENT = Path(__file__).resolve().parents[1] / "config/hypr/skins/plasma/hypr/placement.lua"

# Runs placement.lua with a fake hl: a 1920x1080 monitor with a 24 px bar on top, the windows
# already on the workspace and the new one; prints where the new window was moved (or null).
HARNESS = r"""
local others, new, policy = ...
package.loaded["skins.plasma.hypr.kwin"] = { placement = policy }
local moved = "null"
package.path = ROOT .. "/config/hypr/?.lua;" .. package.path
local monitor = { name = "test", id=0, x = 0, y = 0, width = 1920, height = 1080, scale = 1, transform = 0,
                  reserved = { left = 0, top = 24, right = 0, bottom = 0 } }
local records, timers = {}, {}
local function window(spec, address)
    local object = { address = address, pid = spec.pid or 100, class = spec.class or "app", title = spec.title or "",
             floating = true, fullscreen = 0, pinned = false, mapped = true, hidden = false,
             at = { x = spec.x, y = spec.y }, size = { x = spec.w, y = spec.h },
             workspace = { id = 1 }, monitor = monitor }
    records[address] = { object = object, spec = spec, queries = 0 }
    return object
end
local list = {}
for i, spec in ipairs(others) do list[i] = window(spec, "0x" .. i) end
local handler
hl = {
    on = function(event, f) if event=="window.open" then handler = f end end,
    window_rule = function() end,
    timer = function(fn) table.insert(timers, fn) end,
    plugin = { breezebars = { decoration = function(address, pid)
        local r = records[address]
        if not r or r.object.pid ~= pid then return nil end
        r.queries = r.queries + 1
        return { visible = r.spec.visible ~= false, ready = not r.spec.pending or r.queries > 2,
                 geometry = not new.legacy and {normal = true} or nil,
                 borders = { left = r.spec.left or 0, top = r.spec.bar or 30,
                             right = r.spec.right or 0, bottom = r.spec.bottom or 0 } }
    end } },
    get_workspace_windows = function() return list end,
    dispatch = function(d)
        if d.kind == "tag" then return end
        if d.kind == "resize" then d.window.size = {x=d.x,y=d.y}
        else d.window.at={x=d.x,y=d.y}; moved = string.format('{"x": %d, "y": %d}', d.x, d.y) end
    end,
    dsp = { window = { move = function(args) return args end,
                      resize = function(args) args.kind="resize";return args end,
                      tag = function(args) args.kind="tag";return args end } },
}
dofile(PLACEMENT)
if new.pid == nil then new.pid = 200 end
if new.noPlugin then hl.plugin = nil end
local opening = window(new, "0xnew")
handler(opening)
if new.reuse then opening.pid = opening.pid + 1 end
local iterations = 0
while #timers > 0 and iterations < 20 do
    iterations = iterations + 1
    local callback = table.remove(timers, 1)
    callback()
end
print(moved)
"""


def place(others, new, policy="Smart"):
    script = "ROOT = " + json.dumps(str(PLACEMENT.parents[5])) + "\nPLACEMENT = " + json.dumps(str(PLACEMENT)) + "\n" + HARNESS
    lua_table = lambda d: "{" + ", ".join(f"{k} = {json.dumps(v)}" for k, v in d.items()) + "}"
    call = "local f = load(" + json.dumps(script) + ")\nf({" + ", ".join(map(lua_table, others)) + "}, " + lua_table(new) + ", " + json.dumps(policy) + ")"
    out = subprocess.run(["lua", "-e", call], capture_output=True, text=True, check=True).stdout.strip()
    return json.loads(out)


@unittest.skipUnless(shutil.which("lua"), "lua no está instalado")
class PlasmaPlacementTests(unittest.TestCase):
    def test_alone_keeps_hyprland_position(self):
        self.assertIsNone(place([], {"x": 510, "y": 240, "w": 900, "h": 600}))

    def test_free_center_is_kept(self):
        moved = place([{"x": 10, "y": 74, "w": 300, "h": 300}], {"x": 510, "y": 240, "w": 800, "h": 500})
        self.assertEqual(moved, {"x": 560, "y": 34 + (1036 - 530) // 2 + 30})

    def test_goes_to_free_space_beside_the_other(self):
        moved = place([{"x": 10, "y": 64, "w": 900, "h": 900}], {"x": 510, "y": 240, "w": 900, "h": 600})
        self.assertGreaterEqual(moved["x"], 10 + 900 + 10)
        self.assertEqual(moved["y"], 34 + 30)

    def test_legacy_dialogs_of_the_same_app_are_left_alone(self):
        self.assertIsNone(place([{"x": 10, "y": 64, "w": 900, "h": 900, "pid": 7}],
                                {"x": 510, "y": 240, "w": 400, "h": 300, "pid": 7, "legacy": True}))

    def test_centered_policy_even_for_first_window(self):
        moved = place([], {"x": 10, "y": 64, "w": 800, "h": 500}, "Centered")
        self.assertEqual(moved, {"x": 560, "y": 317})

    def test_top_left_and_no_placement_policies(self):
        new = {"x": 510, "y": 240, "w": 900, "h": 600}
        self.assertEqual(place([], new, "ZeroCornered"), {"x": 10, "y": 64})
        self.assertIsNone(place([], new, "NoPlacement"))

    def test_csd_and_missing_plugin_have_no_phantom_titlebar(self):
        for flags in [{"bar":0},{"visible":False},{"noPlugin":True}]:
            new={"x":10,"y":64,"w":800,"h":500,**flags}
            self.assertEqual(place([],new,"ZeroCornered"),{"x":10,"y":34})
    def test_kde_edges_and_delayed_reply_use_same_frame(self):
        new={"x":10,"y":64,"w":800,"h":500,"left":4,"right":4,"bar":28,"bottom":4}
        self.assertEqual(place([],new,"ZeroCornered"),{"x":14,"y":62})
        self.assertEqual(place([],{**new,"pending":True},"ZeroCornered"),{"x":14,"y":62})
        self.assertIsNone(place([],{**new,"pending":True,"reuse":True},"ZeroCornered"))
    def test_legacy_plugin_keeps_previous_oversized_window_behavior(self):
        self.assertIsNone(place([], {"x":0,"y":0,"w":3840,"h":2160,"legacy":True}))

    def test_main_window_after_same_process_splash_is_adjusted(self):
        self.assertIsNotNone(place([{"x":10,"y":64,"w":400,"h":300,"pid":7}],
                                  {"x":0,"y":0,"w":3840,"h":2160,"pid":7,"class":"vesktop"}))

    def test_first_oversize_window_fits_above_panel(self):
        moved = place([], {"x": 0, "y": 0, "w": 3500, "h": 2100})
        self.assertGreaterEqual(moved["x"],10)
        self.assertGreaterEqual(moved["y"],64)

    def test_games_are_never_resized_or_repositioned(self):
        for cls in ("steam_app_123", "gamescope", "game.exe", "GAME.EXE"):
            self.assertIsNone(place([], {"x":0,"y":0,"w":3840,"h":2160,"class":cls}))

    def test_openai_title_is_not_mistaken_for_a_file_dialog(self):
        self.assertIsNotNone(place([], {"x":0,"y":0,"w":3840,"h":2160,"class":"firefox","title":"OpenAI"}))

    def test_file_dialogs_keep_their_rule(self):
        self.assertIsNone(place([{"x": 10, "y": 64, "w": 900, "h": 900}],
                                {"x": 510, "y": 240, "w": 400, "h": 300, "title": "Abrir archivo"}))


if __name__ == "__main__":
    unittest.main()
