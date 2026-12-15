"""Catálogos y ajustes de la ventana autónoma de BWMenu."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
MENU = ROOT / "config/quickshell/bwmenu"
CATALOG = MENU / "translations"
WELCOME_CATALOG = MENU / "welcome-translations"
WELCOME_QML = ROOT / "config/quickshell/ii/bwmWelcome.qml"


class MenuTranslationsTest(unittest.TestCase):
    def test_catalogs_match_source_and_keep_substitutions(self):
        source = json.loads((CATALOG / "en_US.json").read_text())
        for path in CATALOG.glob("*.json"):
            with self.subTest(locale=path.stem):
                translation = json.loads(path.read_text())
                self.assertEqual(source.keys(), translation.keys())
                for key, value in translation.items():
                    self.assertTrue(value.strip(), key)
                    self.assertEqual(re.findall(r"%\d+", key), re.findall(r"%\d+", value), key)
                    if key.endswith(" "):
                        self.assertTrue(value.endswith(" "), key)
                    if "bwm menu" in key:
                        for cmd in ("bwm menu --open --tui", "bwm menu --tui"):
                            self.assertIn(cmd, value)

    def test_welcome_catalogs_cover_all_locales_and_qml_keys(self):
        welcome_text = WELCOME_QML.read_text()
        self.assertIn("id: welcomeLanguage", welcome_text)
        self.assertNotIn('import "../bwmenu"', welcome_text)
        menu_locales = {p.stem for p in CATALOG.glob("*.json")}
        welcome_locales = {p.stem for p in WELCOME_CATALOG.glob("*.json")}
        self.assertEqual(menu_locales, welcome_locales)
        qml_keys = {json.loads('"' + m.group(1) + '"')
                    for m in re.finditer(r'welcomeLanguage\.tr\(\s*"((?:[^"\\]|\\.)*)"', WELCOME_QML.read_text())}
        source = json.loads((WELCOME_CATALOG / "en_US.json").read_text())
        self.assertTrue(qml_keys <= set(source.keys()), f"Faltan claves en welcome-translations: {sorted(qml_keys - set(source.keys()))}")
        for path in WELCOME_CATALOG.glob("*.json"):
            with self.subTest(locale=path.stem):
                translation = json.loads(path.read_text())
                self.assertEqual(source.keys(), translation.keys())
                for key, value in translation.items():
                    self.assertTrue(value.strip(), key)
                    self.assertEqual(re.findall(r"%\d+", key), re.findall(r"%\d+", value), key)
                    if key.endswith(" "):
                        self.assertTrue(value.endswith(" "), key)

    @unittest.skipUnless(shutil.which("qs"), "Requiere Quickshell")
    def test_settings_follow_the_shared_configuration_without_reopening(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            runtime = work / "run"
            runtime.mkdir(mode=0o700)
            config = work / "config"
            pref = config / "illogical-impulse/config.json"
            pref.parent.mkdir(parents=True)
            pref.write_text('{"language":{"ui":"en_US"}}')
            preview = work / "preview.json"
            preview.write_text(json.dumps({
                "background": "#202326", "surface": "#31363b", "foreground": "#fafafa",
                "accent": "#3daee9", "onAccent": "#101010", "muted": "#bbbbbb",
                "selection": "#26404f", "border": "#444444", "error": "#da4453",
                "font": "sans-serif", "radius": 4, "buttonRadius": 4,
                "skin": "default", "skinName": "default (end-4)", "themeName": "",
                "skins": [],
            }))
            env = dict(os.environ, XDG_CONFIG_HOME=str(config), XDG_RUNTIME_DIR=str(runtime),
                       XDG_STATE_HOME=str(work / "state"), XDG_CACHE_HOME=str(work / "cache"),
                       BWM_MENU_PREVIEW=str(preview), QT_QPA_PLATFORM="offscreen",
                       QT_QUICK_BACKEND="software", DBUS_SESSION_BUS_ADDRESS="unix:path=/nonexistent")
            for key in ("WAYLAND_DISPLAY", "DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE"):
                env.pop(key, None)
            command = ["qs", "-p", str(MENU / "shell.qml")]
            with (work / "log").open("w+") as log:
                process = subprocess.Popen(command, env=env, stdout=log, stderr=subprocess.STDOUT)
                try:
                    def wait_page(title):
                        end = time.monotonic() + 10
                        while time.monotonic() < end and process.poll() is None:
                            ipc = [*command, "ipc", "call", "bwmenu"]
                            subprocess.run([*ipc, "navigate", "Ajustes"], env=env, capture_output=True, timeout=3)
                            result = subprocess.run([*ipc, "inspect"], env=env, capture_output=True, timeout=3)
                            if result.returncode == 0:
                                page = json.loads(result.stdout)
                                if (page["pageTitle"] == title and page["languageCount"] > 2
                                        and page["startup"] == "on" and page["files"] == "per-skin"):
                                    return page
                            time.sleep(0.1)
                        log.seek(0)
                        self.fail(f"No se cargaron los ajustes en {title}: {log.read()}")

                    self.assertEqual(wait_page("Settings")["language"], "en_US")
                    for code, title in [("de_DE", "Einstellungen"), ("fr_FR", "Paramètres"), ("es_MX", "Ajustes")]:
                        tmp = pref.with_suffix(".tmp")
                        tmp.write_text(json.dumps({"language": {"ui": code}}))
                        tmp.replace(pref)
                        self.assertEqual(wait_page(title)["language"], code)
                finally:
                    process.terminate()
                    process.wait(timeout=5)

    def test_shared_settings_uses_indexed_choice_and_keyboard_navigation(self):
        shared = (MENU / "SharedSettings.qml").read_text()
        self.assertIn("signal picked(string id, string name)", shared)
        self.assertIn("onActivated: idx =>", shared)
        self.assertNotIn("currentValue", shared)
        for sz in ('"20"', '"24"', '"28"', '"32"', '"36"', '"48"', '"64"'):
            self.assertIn(sz, shared)
        shell = (MENU / "shell.qml").read_text()
        for fn in ("function focusCurrentPage()", "function focusSidebarItem(", "function focusSkinCard(", "function cyclePage("):
            self.assertIn(fn, shell)


if __name__ == "__main__":
    unittest.main()
