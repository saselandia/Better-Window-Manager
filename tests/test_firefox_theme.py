"""Firefox native skin policy, delayed hooks and non-destructive CSS migration."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / 'config/hypr/scripts'
sys.path.insert(0, str(SCRIPTS))
import bwm_firefox as ff


class FirefoxThemeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        for name, value in [('HOME', self.home), ('CONFIG', self.home / '.config'),
                            ('STATE', self.home / 'state/theme.json')]:
            patcher = patch.object(ff, name, value)
            patcher.start(); self.addCleanup(patcher.stop)

    def config(self, skin):
        path = ff.CONFIG / 'illogical-impulse/config.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({'appearance': {'bwmTheme': skin}}))

    def test_breeze_has_no_css_and_delayed_pywal_hook_is_suppressed(self):
        self.config('plasma')
        with patch.object(ff.subprocess, 'run') as run:
            ff.main(['update'])
        run.assert_not_called()
        state = json.loads(ff.STATE.read_text())
        self.assertTrue(state['native'])
        self.assertEqual(state['css'], '')

    def test_bwm_returns_with_current_palette_without_restart(self):
        self.config('default')
        palette = self.home / '.cache/material-you-firefox.css'
        palette.parent.mkdir(); palette.write_text(':root { --mat-primary: #123456; }')
        state = ff.publish()
        self.assertFalse(state['native'])
        self.assertTrue(state['css'].startswith('@-moz-document url("chrome://browser/content/browser.xhtml")'))
        self.assertIn('#123456', state['css'])
        self.assertIn('#navigator-toolbox', state['css'])
        self.assertNotIn('@import "material-you.css"', state['css'])
        self.assertEqual(state, ff.publish())
        self.config('plasma'); self.assertEqual(ff.publish()['css'], '')
        self.config('retro'); self.assertFalse(ff.publish()['native'])

    def test_migration_backs_up_bwm_and_preserves_personal_css(self):
        root = self.home / 'profiles'
        for name, css in [('bwm', ff.ASSETS.joinpath('bwmChrome.css').read_text()),
                          ('personal', '#nav-bar { color: red; }'),
                          ('modified-bwm', ff.ASSETS.joinpath('bwmChrome.css').read_text() + '\n/* personal */')]:
            profile = root / name
            (profile / 'chrome').mkdir(parents=True)
            (profile / 'prefs.js').touch()
            (profile / 'chrome/userChrome.css').write_text(css)
        self.assertEqual(ff.prepare_profiles(root), 1)
        self.assertIn('estilos se cargan en vivo', (root / 'bwm/chrome/userChrome.css').read_text())
        self.assertTrue((root / 'bwm/chrome/userChrome.css.bwm-before-live').exists())
        self.assertEqual((root / 'personal/chrome/userChrome.css').read_text(), '#nav-bar { color: red; }')
        self.assertIn('/* personal */', (root / 'modified-bwm/chrome/userChrome.css').read_text())
        self.assertEqual(ff.prepare_profiles(root), 0)


if __name__ == '__main__': unittest.main()
