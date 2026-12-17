"""Pruebas unitarias para config/hypr/scripts/toggle-float-persistent.py."""

import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "config/hypr/scripts/toggle-float-persistent.py"


def load_module():
    spec = importlib.util.spec_from_file_location("toggle_float_persistent", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


mod = load_module()


class ToggleFloatPersistentTests(unittest.TestCase):
    def test_get_active_window_accepts_windows_without_class(self):
        normal = {"address": "0x1", "class": "kitty", "title": "kitty"}
        misoff = {
            "address": "0x559c0d7b5060",
            "class": "",
            "initialClass": "",
            "title": "Misoff — Alivio Selectivo de Misofonía",
            "initialTitle": "Misoff — Alivio Selectivo de Misofonía",
            "pid": 47078,
            "floating": False,
        }
        empty = {}

        for payload, expected in [(normal, normal), (misoff, misoff), (empty, None)]:
            with mock.patch.object(
                mod.subprocess,
                "run",
                return_value=mock.Mock(stdout=json.dumps(payload)),
            ):
                self.assertEqual(mod.get_active_window(), expected)

    def test_classify_window_normal_and_classless_cases(self):
        # Ventana normal con class
        self.assertEqual(
            mod.classify_window({"class": "kitty", "title": "~"}),
            ("kitty", "kitty", {"class": "^kitty$"}),
        )

        # Ventana sin class/initialClass pero con initialTitle (caso misoff-gui)
        misoff_title = "Misoff — Alivio Selectivo de Misofonía"
        key, desc, match = mod.classify_window(
            {
                "class": "",
                "initialClass": "",
                "title": misoff_title,
                "initialTitle": misoff_title,
            }
        )
        self.assertTrue(key.startswith("noclass_"))
        self.assertEqual(desc, misoff_title)
        self.assertEqual(
            match,
            {
                "class": "^$",
                "initial_title": f"^{re.escape(misoff_title)}$",
            },
        )

        # Ventana sin class/initialClass/initialTitle pero con title
        self.assertEqual(
            mod.classify_window(
                {"class": "", "initialClass": "", "initialTitle": "", "title": "MiApp"}
            ),
            ("noclass_miapp", "MiApp", {"class": "^$", "title": "^MiApp$"}),
        )

        # Ventana sin class pero con initialClass
        self.assertEqual(
            mod.classify_window(
                {"class": "", "initialClass": "org.example.App", "title": "Hola"}
            ),
            (
                "initclass_org_example_app",
                "org.example.App",
                {"initial_class": r"^org\.example\.App$"},
            ),
        )

        # Ventana sin ningún identificador
        self.assertIsNone(
            mod.classify_window(
                {"class": "", "initialClass": "", "initialTitle": "", "title": ""}
            )
        )

        # Ventana sin class cuyo título empieza por "Abrir" o contiene PiP
        self.assertEqual(
            mod.classify_window(
                {"class": "", "initialClass": "", "initialTitle": "Abrir archivo", "title": "Abrir archivo"}
            ),
            (
                "noclass_abrir_archivo",
                "Abrir archivo",
                {"class": "^$", "initial_title": r"^Abrir\ archivo$"},
            ),
        )
        self.assertEqual(
            mod.classify_window(
                {
                    "class": "",
                    "initialClass": "",
                    "initialTitle": "Picture-in-Picture",
                    "title": "Picture-in-Picture",
                }
            ),
            (
                "noclass_picture_in_picture",
                "Picture-in-Picture",
                {"class": "^$", "initial_title": r"^Picture\-in\-Picture$"},
            ),
        )

    def test_slugify_unicode_only_uses_stable_hash(self):
        h1 = mod.slugify("———")
        h2 = mod.slugify("日本語")
        self.assertRegex(h1, r"^[0-9a-f]{8}$")
        self.assertRegex(h2, r"^[0-9a-f]{8}$")
        self.assertNotEqual(h1, h2)
        self.assertEqual(mod.slugify(""), "window")

    def test_main_toggles_and_persists_classless_window_and_skips_unidentified(self):
        misoff_title = "Misoff — Alivio Selectivo de Misofonía"
        misoff_tiled = {
            "address": "0x559c0d7b5060",
            "class": "",
            "initialClass": "",
            "title": misoff_title,
            "initialTitle": misoff_title,
            "pid": 47078,
            "floating": False,
        }
        misoff_floating = dict(misoff_tiled, floating=True)

        with tempfile.TemporaryDirectory() as tmp:
            json_path = Path(tmp) / "persistent_rules.json"
            lua_path = Path(tmp) / "persistent_rules.lua"

            with mock.patch.object(mod, "JSON_PATH", str(json_path)), mock.patch.object(
                mod, "LUA_PATH", str(lua_path)
            ):
                # Primera pulsación: pasa a flotante y guarda regla con class="^$" + initial_title
                with mock.patch.object(mod, "get_active_window", return_value=misoff_tiled), mock.patch.object(
                    mod.subprocess, "run"
                ) as run_mock:
                    mod.main()

                eval_cmd = run_mock.call_args_list[0].args[0]
                self.assertEqual(eval_cmd[:2], ["hyprctl", "eval"])
                self.assertIn("action = 'enable'", eval_cmd[2])
                self.assertIn("address:0x559c0d7b5060", eval_cmd[2])
                self.assertIn("win.pid == 47078", eval_cmd[2])
                self.assertEqual(run_mock.call_args_list[1].args[0], ["hyprctl", "reload"])

                saved = json.loads(json_path.read_text(encoding="utf-8"))
                self.assertEqual(len(saved), 1)
                rule = next(iter(saved.values()))
                self.assertTrue(rule["float"])
                self.assertEqual(rule["match"]["class"], "^$")
                self.assertEqual(rule["match"]["initial_title"], f"^{re.escape(misoff_title)}$")

                lua_text = lua_path.read_text(encoding="utf-8")
                self.assertIn('class = "^$"', lua_text)
                self.assertIn("initial_title =", lua_text)

                # Segunda pulsación: pasa a tiling, elimina regla y recarga
                with mock.patch.object(mod, "get_active_window", return_value=misoff_floating), mock.patch.object(
                    mod.subprocess, "run"
                ) as run_mock:
                    mod.main()

                eval_cmd_2 = run_mock.call_args_list[0].args[0]
                self.assertEqual(eval_cmd_2[:2], ["hyprctl", "eval"])
                self.assertIn("action = 'disable'", eval_cmd_2[2])
                self.assertEqual(run_mock.call_args_list[1].args[0], ["hyprctl", "reload"])
                self.assertEqual(json.loads(json_path.read_text(encoding="utf-8")), {})

                # Ventana sin ningún identificador: solo alterna en vivo, no escribe JSON/Lua ni recarga
                json_before = json_path.read_text(encoding="utf-8")
                lua_before = lua_path.read_text(encoding="utf-8")
                unidentified = {
                    "address": "0x999",
                    "class": "",
                    "initialClass": "",
                    "initialTitle": "",
                    "title": "",
                    "pid": 1234,
                    "floating": False,
                }
                with mock.patch.object(mod, "get_active_window", return_value=unidentified), mock.patch.object(
                    mod.subprocess, "run"
                ) as run_mock:
                    mod.main()

                self.assertEqual(run_mock.call_count, 1)
                self.assertIn("action = 'enable'", run_mock.call_args_list[0].args[0][2])
                self.assertEqual(json_path.read_text(encoding="utf-8"), json_before)
                self.assertEqual(lua_path.read_text(encoding="utf-8"), lua_before)

    def test_generate_lua_escapes_special_chars_and_keeps_exclude_skins(self):
        lua = shutil.which("lua") or shutil.which("luajit")
        with tempfile.TemporaryDirectory() as tmp:
            lua_path = Path(tmp) / "rules.lua"
            rules = {
                "weird": {
                    "name": "persist_weird",
                    "description": "Weird",
                    "match": {
                        "class": "^$",
                        "initial_title": '^Foo "Bar"\\Baz\nLine2\r$',
                    },
                    "float": True,
                    "excludeSkins": ["retro"],
                }
            }
            with mock.patch.object(mod, "LUA_PATH", str(lua_path)):
                mod.generate_lua(rules)

            content = lua_path.read_text(encoding="utf-8")
            self.assertIn('require("modules.theme").name ~= "retro"', content)
            self.assertIn(r'\"Bar\"', content)
            self.assertIn(r"\nLine2\r", content)

            if lua:
                code = (
                    'package.preload["modules.theme"]=function() return {name="default"} end; '
                    'local captured={}; hl={window_rule=function(r) table.insert(captured, r) end}; '
                    f'dofile({json.dumps(str(lua_path))}); '
                    'assert(#captured == 1); '
                    'assert(captured[1].match.class == "^$")'
                )
                subprocess.run([lua, "-e", code], check=True, capture_output=True, text=True)


if __name__ == "__main__":
    unittest.main()
