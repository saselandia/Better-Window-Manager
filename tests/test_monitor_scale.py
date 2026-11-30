import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_monitor_mirror import load_module


def hypr_monitor(name, desc, width, height, pw, ph, **extra):
    m = {"id": 0, "name": name, "description": desc, "width": width, "height": height, "refreshRate": 60.0,
         "x": 0, "y": 0, "scale": 1.0, "transform": 0, "disabled": False, "mirrorOf": "none",
         "physicalWidth": pw, "physicalHeight": ph, "availableModes": [f"{width}x{height}@60.00Hz"]}
    m.update(extra)
    return m


class ChooseScaleTests(unittest.TestCase):
    """KWin 6.7.5 OutputConfigurationStore::chooseScale and Hyprland 0.56.2's clean divisor."""

    def setUp(self):
        self.mm = load_module()

    def test_desktop_monitors(self):
        cases = [((3840, 2160, 700, 400), 1.45), ((2560, 1440, 590, 330), 1.0), ((1920, 1080, 530, 300), 1.0),
                 ((1280, 720, 0, 0), 1.0), ((3840, 2160, 600, 340), 1.7), ((2560, 1440, 330, 190), 1.8)]
        for args, expected in cases:
            self.assertAlmostEqual(self.mm.choose_scale(*args), expected, places=6, msg=args)

    def test_tv_laptop_and_integer_snap(self):
        self.assertAlmostEqual(self.mm.choose_scale(3840, 2160, 1700, 960), 1.85)  # TV heuristic
        self.assertEqual(self.mm.choose_scale(2880, 1800, 300, 190, internal=True, has_lid=True), 2.0)
        self.assertAlmostEqual(self.mm.choose_scale(1920, 1200, 300, 190, internal=True, has_lid=True), 1.3)
        self.assertEqual(self.mm.choose_scale(1920, 1080, 2, 2), 1.0)  # mis-reported size

    def test_hyprland_clean_divisor(self):
        self.assertEqual(self.mm.hyprland_scale(3840, 2160, 1.45), 1.5)
        self.assertEqual(self.mm.hyprland_scale(2560, 1440, 1.0), 1.0)
        self.assertAlmostEqual(self.mm.hyprland_scale(1920, 1200, 1.3), 4 / 3)
        for w, h, s in [(3840, 2160, 1.7), (2560, 1440, 1.8), (1920, 1200, 1.3)]:
            fixed = self.mm.hyprland_scale(w, h, s)
            self.assertEqual(w / fixed, round(w / fixed))
            self.assertEqual(h / fixed, round(h / fixed))


class AdoptNewMonitorTests(unittest.TestCase):
    def setUp(self):
        self.mm = load_module()
        tmp = tempfile.TemporaryDirectory(prefix="bwm-scale-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.mm.CONFIG_PATH = str(self.root / "monitors.lua")
        self.mm.WORKSPACE_RULES_PATH = str(self.root / "workspace_rules.json")
        self.mm.LAYOUT_PATH = str(self.root / "monitors_layout.json")
        patcher = mock.patch.object(self.mm.subprocess, "run")
        patcher.start()
        self.addCleanup(patcher.stop)

    def adopt(self, data):
        with mock.patch.object(self.mm.subprocess, "check_output", return_value=json.dumps(data).encode()), \
             mock.patch.object(self.mm, "_has_lid_switch", return_value=False):
            return self.mm.adopt_new_monitors()

    def test_new_monitor_gets_kde_scale_and_saved_ones_are_kept(self):
        known = hypr_monitor("DP-2", "Maker Main 1", 2560, 1440, 330, 190, scale=1.0)
        Path(self.mm.LAYOUT_PATH).write_text(json.dumps({"desc:Maker Main 1": {"name": "DP-2", "scale": 1.0}}))
        new = hypr_monitor("DP-1", "Maker Dense 4K", 3840, 2160, 700, 400, x=2560)
        adopted = self.adopt([known, new])
        self.assertEqual(adopted, [{"monitor": "DP-1", "scale": 1.5}])
        lua = Path(self.mm.CONFIG_PATH).read_text()
        self.assertIn('output   = "desc:Maker Dense 4K",\n    mode     = "3840x2160@60.0",\n    position = "2560x0",\n    scale    = "1.5"', lua)
        self.assertIn('output   = "desc:Maker Main 1",\n    mode     = "2560x1440@60.0",\n    position = "0x0",\n    scale    = "1.0"', lua)
        layout = json.loads(Path(self.mm.LAYOUT_PATH).read_text())
        self.assertEqual(layout["desc:Maker Dense 4K"]["scale"], 1.5)

    def test_nothing_new_writes_nothing(self):
        Path(self.mm.LAYOUT_PATH).write_text(json.dumps({"desc:Maker Main 1": {"name": "DP-2", "scale": 1.0}}))
        self.assertEqual(self.adopt([hypr_monitor("DP-2", "Maker Main 1", 3840, 2160, 600, 340)]), [])
        self.assertFalse(Path(self.mm.CONFIG_PATH).exists())

    def test_disabled_and_fresh_install(self):
        data = [hypr_monitor("DP-3", "Off 1", 3840, 2160, 600, 340, disabled=True),
                hypr_monitor("eDP-1", "Panel 1", 2880, 1800, 300, 190)]
        with mock.patch.object(self.mm, "_has_lid_switch", return_value=True), \
             mock.patch.object(self.mm.subprocess, "check_output", return_value=json.dumps(data).encode()):
            adopted = self.mm.adopt_new_monitors()
        self.assertEqual(adopted, [{"monitor": "eDP-1", "scale": 2.0}])


if __name__ == "__main__":
    unittest.main()
