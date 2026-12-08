"""Unit tests for cursor-manager.py fixes (lua preservation, env propagation, metadata symlinks)."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "config/hypr/scripts/cursor-manager.py"


class CursorManagerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config = self.root / "config"
        self.data = self.root / "data"
        self.cache = self.root / "cache"
        self.env = mock.patch.dict(os.environ, {
            "XDG_CONFIG_HOME": str(self.config),
            "XDG_DATA_HOME": str(self.data),
            "XDG_CACHE_HOME": str(self.cache),
            "BWM_SKIP_SETTINGS_HOOK": "1",
            "BWM_SKIP_HYPR_RELOAD": "1",
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        spec = importlib.util.spec_from_file_location("cursor_manager_test", SCRIPT)
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)

    def test_update_cursor_lua_preserves_hl_config_block(self):
        lua = self.config / "hypr/modules/cursor.lua"
        lua.parent.mkdir(parents=True)
        lua.write_text(
            'hl.env("HYPRCURSOR_THEME", "old")\n'
            'hl.env("HYPRCURSOR_SIZE", "24")\n'
            'hl.env("XCURSOR_THEME", "old")\n'
            'hl.env("XCURSOR_SIZE", "24")\n\n'
            'hl.config({\n    cursor = {\n        no_warps = true,\n    }\n})\n',
            encoding="utf-8",
        )
        self.m._update_cursor_lua(lua, "Sweet-cursors", 48)
        text = lua.read_text(encoding="utf-8")
        self.assertIn('hl.env("HYPRCURSOR_THEME", "Sweet-cursors")', text)
        self.assertIn('hl.env("XCURSOR_SIZE", "48")', text)
        self.assertIn("no_warps = true", text)

    def test_apply_cursor_exports_new_env_to_systemd_and_dbus(self):
        captured = []

        def fake_run(cmd, *args, **kwargs):
            captured.append((cmd, kwargs.get("env")))
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with mock.patch.object(self.m, "ensure_theme_ready", return_value=True), \
             mock.patch.object(self.m, "update_ini_file"), \
             mock.patch.object(self.m.subprocess, "run", side_effect=fake_run):
            self.m.apply_cursor("breeze_cursors", 36)

        env_calls = [c for c in captured if c[0][0] in ("systemctl", "dbus-update-activation-environment")]
        self.assertEqual(len(env_calls), 2)
        for _, env in env_calls:
            self.assertIsNotNone(env)
            self.assertEqual(env["HYPRCURSOR_THEME"], "breeze_cursors")
            self.assertEqual(env["HYPRCURSOR_SIZE"], "36")
            self.assertEqual(env["XCURSOR_THEME"], "breeze_cursors")
            self.assertEqual(env["XCURSOR_SIZE"], "36")

    def test_ensure_theme_ready_symlinks_index_theme_for_readonly_system_theme(self):
        sys_icons = self.root / "sys_icons"
        sys_theme = sys_icons / "breeze_cursors"
        (sys_theme / "cursors").mkdir(parents=True)
        (sys_theme / "index.theme").write_text("[Icon Theme]\nName=Breeze Dark\n", encoding="utf-8")
        (sys_theme / "cursor.theme").write_text("[Icon Theme]\nInherits=breeze_cursors\n", encoding="utf-8")

        self.m.SEARCH_DIRS = [self.data / "icons", sys_icons]
        with mock.patch.object(self.m.os, "access", return_value=False), \
             mock.patch.object(self.m, "convert_xcursor_to_hyprcursor", return_value=True), \
             mock.patch.object(self.m.Path, "home", return_value=self.root / "home"):
            self.assertTrue(self.m.ensure_theme_ready("breeze_cursors"))

        local_theme = self.data / "icons/breeze_cursors"
        self.assertTrue((local_theme / "cursors").is_symlink())
        self.assertTrue((local_theme / "index.theme").is_symlink())
        self.assertTrue((local_theme / "cursor.theme").is_symlink())


if __name__ == "__main__":
    unittest.main()
