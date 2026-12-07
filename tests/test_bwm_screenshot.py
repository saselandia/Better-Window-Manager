#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 BWM contributors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Pruebas de integración de Spectacle y bwm-screenshot (org.kde.KWin.ScreenShot2) en Breeze."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
KEYBINDS_JSON = REPO / "config/hypr/keybinds.json"
KEYBINDS_MGR = REPO / "config/hypr/scripts/keybinds-manager.py"
NATIVE_SETTINGS = REPO / "config/hypr/skins/plasma/scripts/native-settings.py"
CATALOG_JS = REPO / "config/quickshell/ii/modules/plasma/settings/Catalog.js"
SETTINGS_PROFILE = REPO / "config/hypr/skins/plasma/settings-profile/kdeglobals"
KDE_SCREENSHOT = REPO / "config/hypr/skins/plasma/scripts/kde-screenshot.py"
SRC_DIR = REPO / "src/bwm-screenshot"
BUILD_DIR = REPO / "build/bwm-screenshot"


class BwmScreenshotUnitAndIntegrationTest(unittest.TestCase):
    def test_ctest_capture_math(self) -> None:
        r = subprocess.run(
            ["cmake", "-S", str(SRC_DIR), "-B", str(BUILD_DIR), "-DCMAKE_BUILD_TYPE=RelWithDebInfo", "-DBUILD_TESTING=ON"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = subprocess.run(["cmake", "--build", str(BUILD_DIR), f"-j{os.cpu_count() or 4}"],
                           capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = subprocess.run(["ctest", "--test-dir", str(BUILD_DIR), "--output-on-failure"],
                           capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_keybinds_exclude_plasma_and_keep_other_skins(self) -> None:
        binds = json.loads(KEYBINDS_JSON.read_text())
        by_id = {b["id"]: b for b in binds}
        for bid in ("screenshot_print", "screenshot_super"):
            self.assertIn(bid, by_id)
            self.assertIn("plasma", by_id[bid].get("skins_except") or [])

        # Verify generated Lua gates Print and Super+Shift+S with active_skin ~= "plasma"
        sys.path.insert(0, str(KEYBINDS_MGR.parent))
        import importlib.util
        spec = importlib.util.spec_from_file_location("km", KEYBINDS_MGR)
        km = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(km)
        lua = km.generate_lua(binds)
        self.assertIn('if active_skin ~= "plasma" then hl.bind("Print"', lua)
        self.assertIn('if active_skin ~= "plasma" then hl.bind("SUPER + SHIFT + S"', lua)

    def test_system_settings_integration(self) -> None:
        # kcm_keys and kcm_notifications must not be restricted in Breeze System Settings
        profile = SETTINGS_PROFILE.read_text()
        self.assertNotIn("kcm_keys=false", profile)
        self.assertNotIn("kcm_notifications=false", profile)

        # Fallback Catalog.js exposes kcm_keys and kcm_notifications
        catalog = CATALOG_JS.read_text()
        self.assertIn('"kcm_keys"', catalog)
        self.assertIn('"kcm_notifications"', catalog)

        # kcm_bwm_shortcuts must not list binds excluded from plasma
        r = subprocess.run([sys.executable, str(NATIVE_SETTINGS), "shortcuts", "load"],
                           capture_output=True, text=True, check=True)
        fields = json.loads(r.stdout).get("fields", [])
        keys = {f["key"] for f in fields}
        self.assertNotIn("screenshot_print", keys)
        self.assertNotIn("screenshot_super", keys)
        self.assertGreater(len(keys), 10)

        rules_lua = (REPO / "config/hypr/skins/plasma/hypr/rules.lua").read_text(encoding="utf-8")
        self.assertIn("breeze-spectacle-region-editor", rules_lua)
        self.assertIn('xdg_tag = "region-editor"', rules_lua)
        self.assertIn('fullscreen_state = "2 2"', rules_lua)
        self.assertIn('suppress_event = "fullscreen"', rules_lua)

    def test_dbus_screenshot2_and_spectacle_modes_when_running(self) -> None:
        if not shutil.which("spectacle"):
            self.skipTest("spectacle not installed")
        r = subprocess.run([sys.executable, str(KDE_SCREENSHOT), "status"],
                           capture_output=True, text=True, check=True)
        st = json.loads(r.stdout)
        if not st.get("running"):
            self.skipTest("bwm-screenshot daemon not running in this environment")
        self.assertEqual(st["daemon"]["version"], 5)
        self.assertTrue(st["daemon"]["outputCaptureReady"])

        # Introspect D-Bus interface and verify Version property + all 7 methods
        intro = subprocess.run(
            ["busctl", "--user", "introspect", "org.kde.KWin.ScreenShot2", "/org/kde/KWin/ScreenShot2"],
            capture_output=True, text=True, check=True,
        ).stdout
        for method in (
            "CaptureWorkspace", "CaptureScreen", "CaptureActiveScreen",
            "CaptureArea", "CaptureActiveWindow", "CaptureWindow", "CaptureInteractive",
        ):
            self.assertIn(method, intro)
        ver = subprocess.run(
            ["busctl", "--user", "get-property", "org.kde.KWin.ScreenShot2",
             "/org/kde/KWin/ScreenShot2", "org.kde.KWin.ScreenShot2", "Version"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        self.assertEqual(ver, "u 5")

        # Exercise multi-monitor (-f --scaled) and current-monitor (-m) real Spectacle captures
        from PIL import Image
        with tempfile.TemporaryDirectory(prefix="bwm-spec-ut-") as td:
            ws_out = Path(td) / "ws.png"
            mon_out = Path(td) / "mon.png"
            for flag, out in (("-f", ws_out), ("-m", mon_out)):
                cmd = ["spectacle", "-b", "-n", flag, "-o", str(out)]
                if flag == "-f":
                    cmd.insert(4, "--scaled")
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertTrue(out.is_file() and out.stat().st_size > 0)
                with Image.open(out) as im:
                    self.assertGreater(im.width, 0)
                    self.assertGreater(im.height, 0)


if __name__ == "__main__":
    unittest.main()
