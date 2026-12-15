import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "config/hypr/scripts/bwm-language.py"


class LanguageTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.config = Path(temporary.name)
        self.options = self.config / "illogical-impulse/config.json"
        self.options.parent.mkdir()
        self.env = dict(os.environ, XDG_CONFIG_HOME=temporary.name, LANG="es_MX.UTF-8",
                        LANGUAGE="", LC_MESSAGES="", LC_ALL="")
        self.env.pop("OMARCHY_LANGUAGE_FILE", None)

    def cli(self, *args, input=None, check=True):
        return subprocess.run([SCRIPT, *args], env=self.env, input=input, text=True,
                              capture_output=True, check=check)

    def test_auto_and_installer_choice_are_read_only(self):
        self.assertEqual(self.cli("get").stdout.strip(), "es_MX")
        selected = self.cli("choose", input="typo\nfr\n")
        self.assertIn("日本語", selected.stderr)
        self.assertEqual(selected.stdout.strip(), "fr_FR")
        self.assertFalse(self.options.exists())

    def test_every_shipped_and_user_catalog_is_selectable(self):
        extra = self.options.parent / "translations/nl_NL.json"
        extra.parent.mkdir()
        extra.write_text("{}")
        codes = {entry["id"] for entry in json.loads(self.cli("list").stdout)}
        shipped = ROOT / "config/quickshell/ii/translations"
        self.assertEqual(codes, {p.stem for p in shipped.glob("*.json")} | {"nl_NL"})
        self.assertEqual(self.cli("set", "nl").stdout.strip(), "nl_NL")
        self.assertEqual(self.cli("get").stdout.strip(), "nl_NL")
        self.assertEqual((self.config / "omarchy/language").read_text(), "en\n")

    def test_preserves_other_settings_symlinks_and_regions(self):
        target = self.config / "active.json"
        target.write_text('{"language":{"translator":{"engine":"existing"}},"other":true}')
        self.options.symlink_to(target)
        self.assertEqual(self.cli("set", "es-MX").stdout.strip(), "es_MX")
        self.assertTrue(self.options.is_symlink())
        self.assertEqual(json.loads(target.read_text()), {
            "language": {"translator": {"engine": "existing"}, "ui": "es_MX"}, "other": True})
        self.assertEqual((self.config / "omarchy/language").read_text(), "es-MX\n")
        self.cli("set", "en")
        self.assertEqual((self.config / "omarchy/language").read_text(), "en\n")
        self.cli("set", "auto")
        self.assertEqual(json.loads(target.read_text())["language"]["ui"], "auto")
        self.assertEqual(self.cli("get").stdout.strip(), "es_MX")

    def test_syncs_plasma_localerc_preserving_formats(self):
        localerc = self.config / "plasma-localerc"
        localerc.write_text("[Formats]\nLANG=es_ES.UTF-8\n\n[Translations]\n")
        self.cli("set", "fr_FR")
        text = localerc.read_text()
        self.assertIn("[Formats]\nLANG=es_ES.UTF-8", text)
        self.assertIn("LANGUAGE=fr_FR:fr\n", text)
        self.cli("set", "auto")
        text_auto = localerc.read_text()
        self.assertIn("[Formats]\nLANG=es_ES.UTF-8", text_auto)
        self.assertNotIn("LANGUAGE=", text_auto)

    def test_refuses_missing_catalog_or_conflicting_text_override_without_writing(self):
        self.assertNotEqual(self.cli("set", "xxx", check=False).returncode, 0)
        override = self.config / "bwm/user/shell.jsonc"
        override.parent.mkdir(parents=True)
        override.write_text('{"all":{"language":{"ui":"ja_JP"}}}')
        self.assertNotEqual(self.cli("set", "de", check=False).returncode, 0)
        self.assertFalse(self.options.exists())
        self.assertFalse((self.config / "omarchy/language").exists())

    def test_invalid_installer_argument_is_rejected_before_preflight(self):
        run = subprocess.run(["bash", ROOT / "install.sh", "--language", "unknown"], env=self.env,
                             capture_output=True, text=True)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("sin catálogo", run.stderr)
        self.assertFalse(self.options.exists())


if __name__ == "__main__":
    unittest.main()
