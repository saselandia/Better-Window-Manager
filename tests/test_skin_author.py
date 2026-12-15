"""Flujo público del autor en una carpeta desechable, sin usar la sesión gráfica."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "config/hypr/scripts"


class SkinAuthorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        self.folder = self.data / "bwm/skins/luna"
        self.manifest = self.folder / "skin.json"

    def cli(self, *args):
        return subprocess.run([SCRIPTS / "bwm", *args], text=True, capture_output=True,
                              env={**os.environ, "XDG_DATA_HOME": str(self.data)})

    def test_create_validate_discover_and_keep_existing_work(self):
        self.assertEqual(self.cli("skin-new", self.folder, "--name", "Luna").returncode, 0)
        data = json.loads(self.manifest.read_text())
        self.assertEqual(data["name"], "Luna")
        self.assertNotIn("traditional", data)
        data["preview"] = "preview.png"
        (self.folder / "preview.png").touch()
        self.manifest.write_text(json.dumps(data))
        self.assertEqual(self.cli("skin-validate", self.folder).returncode, 0)
        self.assertNotEqual(self.cli("skin-new", self.folder).returncode, 0)
        self.assertEqual(data, json.loads(self.manifest.read_text()))
        listing = subprocess.check_output([SCRIPTS / "bwm-skin-list.py", "list"], text=True,
                                         env={**os.environ, "XDG_DATA_HOME": str(self.data)})
        entry = next(s for s in json.loads(listing)["items"] if s["id"] == "luna")
        self.assertEqual(entry["preview"], str(self.folder / "preview.png"))

    def test_traditional_and_author_diagnostics(self):
        self.assertEqual(self.cli("skin-new", self.folder, "--windows", "traditional").returncode, 0)
        self.assertEqual(self.cli("skin-validate", self.folder).returncode, 0)
        data = json.loads(self.manifest.read_text())
        for field, value in (("parts", {"scripts": ["missing"]}), ("requires", ["unknown"]),
                             ("traditional", {}), ("id", "nube"), ("look", {"gapsOut": "oops"})):
            with self.subTest(field=field):
                self.manifest.write_text(json.dumps({**data, field: value}))
                result = self.cli("skin-validate", self.folder)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(field, result.stderr)
        self.assertNotEqual(self.cli("skin-new", self.folder.parent / "retro").returncode, 0)

    def test_external_profile_load_and_save_leave_default_intact(self):
        spec = importlib.util.spec_from_file_location("manager", SCRIPTS / "bwm-theme-manager.py")
        manager = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(manager)
        default = self.data / "config-default.json"
        default.write_text('{"bar":{"height":11}}')
        active = self.data / "config.json"
        active.write_text('{"appearance":{"fonts":{"main":"Ajena"}},"idle":{"screen":300}}')
        self.assertEqual(self.cli("skin-new", self.folder).returncode, 0)
        with patch.object(manager.bwm_skins, "USER_SKINS_DIR", self.folder.parent):
            cfg = manager.bwm_skins.theme_table(self.data)["luna"]
        with patch.object(manager, "II_CONFIG_JSON", active), patch.object(manager, "REPO_II_CONFIG_JSON", active), \
             patch.object(manager, "get_theme_wallpaper", return_value=""), patch.object(manager, "user_config"), \
             patch.object(manager, "installed_font_families", return_value=set()), patch.object(Path, "home", return_value=self.data):
            manager.load_theme_config("luna", cfg)
            manager.save_current_theme_config("luna")
        result = json.loads((self.data / "config-luna.json").read_text())
        self.assertEqual(result["idle"], {"screen": 300})
        self.assertEqual(result["appearance"]["fonts"], cfg["fonts"])
        self.assertEqual(default.read_text(), '{"bar":{"height":11}}')

    def test_community_skin_works_with_polkit_matugen_spotify_and_menu(self):
        self.assertEqual(self.cli("skin-new", self.folder, "--name", "Luna").returncode, 0)
        import sys
        sys.path.insert(0, str(SCRIPTS))
        import bwm_menu_appearance
        import bwm_polkit
        import bwm_skins
        import bwm_spotify

        with patch.object(bwm_skins, "USER_SKINS_DIR", self.folder.parent):
            # polkit reads manifest from external folder without FileNotFoundError
            with patch.object(bwm_polkit.shutil, "which", return_value="/usr/libexec/hyprpolkitagent"):
                self.assertEqual(bwm_polkit.executable("luna"), "/usr/libexec/hyprpolkitagent")

            # empty preview stays empty instead of resolving to repo directory
            cfg = self.data / "cfg"
            state = self.data / "st"
            (cfg / "illogical-impulse").mkdir(parents=True)
            (cfg / "illogical-impulse/config.json").write_text('{"appearance":{"bwmTheme":"luna"}}')
            app = bwm_menu_appearance.appearance(config=cfg, state=state)
            luna_card = next(c for c in app["skins"] if c["id"] == "luna")
            self.assertEqual(luna_card["preview"], "")

            # spotify maps community matugen skin cleanly to default style
            self.assertEqual(bwm_spotify.detect_skin("luna"), "default")

            # matugen-fast accepts community skins with palette=matugen
            spec = importlib.util.spec_from_file_location("matugen_fast", ROOT / "config/hypr/skins/default/scripts/matugen-fast.py")
            mf = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mf)
            req = state / "default-colors"
            req.mkdir(parents=True)
            (req / "request").write_text("tok123")
            with patch.object(mf, "CONFIG", cfg), patch.object(mf, "STATE", req):
                self.assertTrue(mf.current("tok123"))


if __name__ == "__main__":
    unittest.main()
