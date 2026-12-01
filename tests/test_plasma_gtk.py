"""GTK original de Plasma: recarga de colores sin perder elección, cursores ni formato nativo."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]

def load():
    spec=importlib.util.spec_from_file_location('plasma_gtk',ROOT/'config/hypr/skins/plasma/scripts/gtk-theme.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

class GtkPolicy(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.module=load();self.g=self.module.common
        self.g.THEMES=self.root/'themes';self.g.GTK3=self.root/'gtk-3.0';self.g.GTK3.mkdir()
        self.g.VARIANT=self.root/'variant';self.module.STATE=self.root/'state'
        self.base=self.root/'Breeze';(self.base/'gtk-3.0').mkdir(parents=True)
        (self.base/'gtk-3.0/gtk.css').write_text('/* original */')
        (self.base/'gtk-4.0').mkdir(parents=True)
        (self.base/'gtk-4.0/gtk.css').write_text('/* original gtk4 */')
        self.settings=self.g.GTK3/'settings.ini';self.settings.write_text('[Settings]\ngtk-theme-name=BWM-1\ngtk-cursor-theme-name=mine\ngtk-cursor-theme-size=48\n')
        self.values={'gtk-theme':'BWM-1'}
        def setting(key,value=None):
            if value is not None:self.values[key]=value
            return self.values.get(key,'')
        for p in (patch.object(self.g,'gsetting',setting),patch.object(self.module,'native_base',return_value=self.base),
                  patch.object(self.module.subprocess,'run',return_value=subprocess.CompletedProcess([],0,'@define-color theme_bg_color_breeze #161925;\n',''))):
            p.start();self.addCleanup(p.stop)

    def test_native_base_and_live_palette_reload_preserve_cursor(self):
        self.module.apply(['set','dark']);first=self.values['gtk-theme']
        self.assertIn(first,self.module.NAMES)
        css=(self.g.THEMES/first/'gtk-3.0/gtk.css').read_text()
        self.assertIn((self.base/'gtk-3.0/gtk.css').as_uri(),css);self.assertNotIn('adw-',css)
        css4=(self.g.THEMES/first/'gtk-4.0/gtk.css').read_text()
        self.assertIn((self.base/'gtk-4.0/gtk.css').as_uri(),css4)
        self.assertIn((self.module.STATE/'gtk-colors.css').as_uri(),css4)
        self.assertNotIn('.config/gtk-4.0/gtk.css',css4)
        self.assertIn('gtk-cursor-theme-name=mine',self.settings.read_text())
        self.assertIn('gtk-cursor-theme-size=48',self.settings.read_text())
        self.module.apply(['set','dark']);self.assertEqual(self.values['gtk-theme'],first)
        self.module.subprocess.run.return_value.stdout='@define-color theme_bg_color_breeze #121314;\n'
        self.module.apply(['set','dark']);self.assertNotEqual(self.values['gtk-theme'],first)
        self.assertIn('#121314',(self.module.STATE/'gtk-colors.css').read_text())

    def test_explicit_native_gtk_theme_is_authoritative(self):
        self.values['gtk-theme']='MyDownloadedGTKTheme'
        self.assertEqual(self.module.apply(['reload'])['status'],'user-theme')
        self.assertEqual(self.values['gtk-theme'],'MyDownloadedGTKTheme')
        self.module.subprocess.run.assert_not_called();self.assertFalse(self.module.STATE.exists())

    def test_missing_breeze_never_silently_substitutes_adwaita(self):
        self.module.native_base.return_value=None
        with self.assertRaises(FileNotFoundError):self.module.apply(['set','dark'])
        self.assertEqual(self.values['gtk-theme'],'BWM-1')

    def test_bad_palette_does_not_change_live_theme(self):
        self.module.subprocess.run.return_value.stdout='not CSS'
        with self.assertRaises(ValueError):self.module.apply(['reload'])
        self.assertEqual(self.values['gtk-theme'],'BWM-1')

    def test_generic_dispatch_uses_only_the_active_skin_hook(self):
        import bwm_skins
        config=self.root/'config';(config/'illogical-impulse').mkdir(parents=True)
        (config/'illogical-impulse/config.json').write_text('{"appearance":{"bwmTheme":"plasma"}}')
        directory=self.root/'skin'
        with patch.dict(os.environ,{'XDG_CONFIG_HOME':str(config)}),patch.object(bwm_skins,'skin',return_value={'dir':str(directory),'hooks':{'gtkTheme':'scripts/gtk-theme.py'}}):
            self.assertEqual(self.g.delegate(['set','dark']),0)
        self.module.subprocess.run.assert_called_once()
        self.assertEqual(self.module.subprocess.run.call_args.args[0][-3:],[str(directory/'scripts/gtk-theme.py'),'set','dark'])

    def test_common_path_remains_available_without_skin_hook(self):
        import bwm_skins
        config=self.root/'config';(config/'illogical-impulse').mkdir(parents=True)
        (config/'illogical-impulse/config.json').write_text('{"appearance":{"bwmTheme":"retro"}}')
        with patch.dict(os.environ,{'XDG_CONFIG_HOME':str(config)}),patch.object(bwm_skins,'skin',return_value={'hooks':{}}):
            self.assertIsNone(self.g.delegate(['reload']))
        self.module.subprocess.run.assert_not_called()

class NativeColors(unittest.TestCase):
    @unittest.skipUnless((ROOT/'build/bwm-gtk-colors/bwm-gtk-colors').is_file(),'build the native color exporter first')
    def test_effective_kde_colors_are_exported_without_writes(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);config=root/'config';config.mkdir()
            source='[Colors:Window]\nBackgroundNormal=12,34,56\nForegroundNormal=231,232,233\n'
            (config/'kdeglobals').write_text(source)
            env=dict(os.environ,XDG_CONFIG_HOME=str(config),XDG_CONFIG_DIRS=str(root/'defaults'),XDG_CACHE_HOME=str(root/'cache'))
            result=subprocess.run([ROOT/'build/bwm-gtk-colors/bwm-gtk-colors'],env=env,capture_output=True,text=True,check=True)
            self.assertIn('@define-color theme_bg_color_breeze #0c2238;',result.stdout)
            self.assertIn('@define-color theme_fg_color_breeze #e7e8e9;',result.stdout)
            self.assertEqual((config/'kdeglobals').read_text(),source)
            self.assertEqual(sorted(p.name for p in config.iterdir()),['kdeglobals'])

if __name__=='__main__':unittest.main()
