"""Bridge authority, lossless updates, conflicts, atomic saves and watcher behaviour."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "config/hypr/skins/plasma/scripts/kde-config-bridge.py"


class BridgeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config = self.root / "config"
        self.state = self.root / "state/bwm/plasma"
        self.env = mock.patch.dict(os.environ, {
            "XDG_CONFIG_HOME": str(self.config), "XDG_STATE_HOME": str(self.root / "state"),
            "XDG_DATA_HOME": str(self.root / "data"), "XDG_CONFIG_DIRS": str(self.root / "system"),
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        spec = importlib.util.spec_from_file_location("kde_bridge_test", SCRIPT)
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)
        self.options = self.config / "illogical-impulse/config.json"
        self.write(self.options, json.dumps({
            "appearance": {"bwmTheme": "plasma", "fonts": {"main": "BWM Sans", "title": "BWM Title"}},
            "bar": {"workspaces": {"shown": 6}}, "language": {"ui": "es_ES"},
            "apps": {"terminal": "kitty -1"}, "unknown": {"keep": 42},
        }))
        self.write(self.config / "hypr/modules/cursor.lua",
                   'hl.env("XCURSOR_THEME", "User-Cursor")\nhl.env("XCURSOR_SIZE", "32")\n')
        self.run = mock.patch.object(self.m, "run", return_value=subprocess.CompletedProcess([], 0, "", ""))
        self.calls = self.run.start()
        self.addCleanup(self.run.stop)

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def kde(self, file):
        return self.m.ini(self.m.read(self.config / file))

    def test_round_trip_shared_settings_preserves_foreign_keys(self):
        foreign = "# A comment\n[Mouse]\ncursorTheme=Before\nForeign=untouched\n\n[Other][Nested]\nK[$e]=value\n"
        self.write(self.config / "kcminputrc", foreign)
        self.m.enter()
        self.assertEqual(self.kde("kcminputrc")["Mouse"]["cursorTheme"], "User-Cursor")
        self.assertEqual(self.kde("kcminputrc")["Mouse"]["cursorSize"], "32")
        self.assertEqual(self.kde("kwinrc")["Desktops"]["Number"], "6")
        self.assertEqual(self.kde("plasma-localerc")["Translations"]["LANGUAGE"], "es_ES")
        # A shared KDE edit loses to BWM; its unknown neighbours survive.
        self.write(self.config / "kcminputrc", self.m.read(self.config / "kcminputrc").replace("User-Cursor", "KDE-Cursor") + "\n[Extra]\nX=Y\n")
        self.m.reconcile()
        self.assertEqual(self.kde("kcminputrc")["Mouse"]["cursorTheme"], "User-Cursor")
        self.m.leave()
        restored = self.m.read(self.config / "kcminputrc")
        self.assertIn("# A comment", restored)
        self.assertIn("K[$e]=value", restored)
        self.assertEqual(self.kde("kcminputrc")["Mouse"]["cursorTheme"], "Before")
        self.assertNotIn("cursorSize", self.kde("kcminputrc")["Mouse"])
        self.assertEqual(self.kde("kcminputrc")["Extra"]["X"], "Y")

    def test_leave_does_not_undo_concurrent_foreign_edit(self):
        self.write(self.config / "kcminputrc", "[Mouse]\ncursorTheme=Before\n")
        self.m.enter()
        self.write(self.config / "kcminputrc", self.m.read(self.config / "kcminputrc").replace("User-Cursor", "NewExternalValue"))
        self.m.leave()
        self.assertEqual(self.kde("kcminputrc")["Mouse"]["cursorTheme"], "NewExternalValue")

    def test_atomic_rejects_stale_input_and_preserves_symlink(self):
        target = self.root / "real/foreign.ini"
        self.write(target, "newer")
        link = self.config / "foreign.ini"
        link.symlink_to(target)
        with self.assertRaises(self.m.Conflict):
            self.m.atomic(link, "overwrite", expected="stale")
        self.assertEqual(target.read_text(), "newer")
        self.m.atomic(link, "updated", expected="newer")
        self.assertTrue(link.is_symlink())
        protected = self.config / "bwm/user/shell.jsonc"
        with self.assertRaises(ValueError):
            self.m.atomic(protected, "forbidden")

    def test_import_only_breeze_appearance_user_wins_and_file_untouched(self):
        user = self.config / "bwm/user/shell.jsonc"
        text = '{"all":{"bar":{"workspaces":{"shown":9}}},"skins":{"plasma":{"appearance":{"fonts":{"main":"My Font"}}}}}'
        self.write(user, text)
        self.write(self.config / "kdeglobals", "[General]\nfont=KDE Font,12,-1,5,50,0\n[WM]\nactiveFont=Title Font,11\n[Icons]\nTheme=ThirdParty\n")
        self.write(self.config / "kwinrc", "[NightColor]\nNightTemperature=2000\n[Windows]\nFocusPolicy=FocusFollowsMouse\nBorderSnapZone=17\n")
        self.m.enter()
        cfg = self.m.load_json(self.options)
        self.assertEqual(cfg["appearance"]["fonts"]["main"], "My Font")
        self.assertEqual(cfg["appearance"]["fonts"]["title"], "Title Font")
        self.assertEqual(cfg["bar"]["workspaces"]["shown"], 9)
        self.assertEqual(cfg["unknown"], {"keep": 42})
        self.assertEqual(self.kde("kdeglobals")["General"]["font"], "My Font,12,-1,5,50,0")
        self.assertEqual(self.kde("kdeglobals")["Icons"]["Theme"], "ThirdParty")
        self.assertEqual(self.kde("kwinrc")["NightColor"]["NightTemperature"], "4000")
        self.assertIn('focus = "FocusFollowsMouse"', self.m.KWIN_STATE.read_text())
        self.assertEqual(user.read_text(), text)

    def test_font_changes_in_both_directions_and_simultaneous_conflict(self):
        self.write(self.config / "kdeglobals", "[General]\nfont=First,10\n")
        self.m.enter()
        cfg = self.m.load_json(self.options)
        cfg["appearance"]["fonts"]["main"] = "BWM Changed"
        self.write(self.options, json.dumps(cfg))
        self.m.reconcile()
        self.assertEqual(self.kde("kdeglobals")["General"]["font"], "BWM Changed,10")
        cfg["appearance"]["fonts"]["main"] = "BWM Simultaneous"
        self.write(self.options, json.dumps(cfg))
        text = self.m.read(self.config / "kdeglobals").replace("BWM Changed,10", "KDE Simultaneous,12")
        self.write(self.config / "kdeglobals", text)
        self.m.reconcile()
        self.assertEqual(self.m.load_json(self.options)["appearance"]["fonts"]["main"], "KDE Simultaneous")

    def test_reconcile_is_idempotent_and_reloads_once_for_kwin_change(self):
        self.m.enter()
        initial = {str(p): p.stat().st_mtime_ns for p in self.config.glob("*rc")}
        self.calls.reset_mock()
        self.m.reconcile()
        self.m.reconcile()
        self.assertFalse(any(c.args[0] == ["hyprctl", "reload"] for c in self.calls.call_args_list))
        self.assertEqual(initial, {str(p): p.stat().st_mtime_ns for p in self.config.glob("*rc")})
        self.write(self.config / "kwinrc", self.m.read(self.config / "kwinrc") + "\n[Windows]\nFocusPolicy=FocusFollowsMouse\n")
        self.m.reconcile()
        self.m.reconcile()
        self.assertEqual(sum(c.args[0] == ["hyprctl", "reload"] for c in self.calls.call_args_list), 1)

    def test_native_count_follows_common_user_authority_and_reentry_without_reload(self):
        # Loaded in THIS session by native-desktops.py startup (§255): runtime marker.
        runtime = self.root / "runtime";runtime.mkdir(mode=0o700)
        self.write(runtime / "bwm-native-desktops.json", json.dumps({"version": 1, "instance": "bridge-fixture", "loaded": True}))
        session = mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(runtime), "HYPRLAND_INSTANCE_SIGNATURE": "bridge-fixture"})
        session.start();self.addCleanup(session.stop)
        def ipc(argv, **kwargs):
            value = {"version": 1, "accepted": True, "configuredCount": int(argv[-1]), "revision": 1} if argv[:2] == ["hyprctl", "bwm-plasma-desktops-count"] else None
            return subprocess.CompletedProcess(argv, 0, json.dumps(value) if value else "", "")
        self.calls.side_effect = ipc
        self.m.enter();self.calls.reset_mock()
        options = self.m.load_json(self.options);options["bar"]["workspaces"]["shown"] = 12
        self.write(self.options, json.dumps(options));self.m.reconcile()
        self.assertIn(["hyprctl", "bwm-plasma-desktops-count", "12"], [c.args[0] for c in self.calls.call_args_list])
        self.assertNotIn(["hyprctl", "reload"], [c.args[0] for c in self.calls.call_args_list])
        user = self.config / "bwm/user/shell.jsonc"
        text = '{"all":{"bar":{"workspaces":{"shown":9}}}}'
        self.write(user, text);self.calls.reset_mock();self.m.reconcile()
        self.assertIn(["hyprctl", "bwm-plasma-desktops-count", "9"], [c.args[0] for c in self.calls.call_args_list])
        self.assertEqual(user.read_text(), text)
        options = self.m.load_json(self.options);options["appearance"]["bwmTheme"] = "retro"
        self.write(self.options, json.dumps(options));self.calls.reset_mock()
        self.assertFalse(self.m.reconcile());self.calls.assert_not_called()
        options["appearance"]["bwmTheme"] = "plasma";self.write(self.options, json.dumps(options))
        self.m.reconcile(reload=False)
        self.assertIn(["hyprctl", "bwm-plasma-desktops-count", "9"], [c.args[0] for c in self.calls.call_args_list])
        self.assertEqual(self.m.load_json(self.options)["unknown"], {"keep": 42})
        self.assertEqual(user.read_text(), text)

    def test_failed_application_is_persisted_and_retried(self):
        self.m.enter()
        self.write(self.config / "kwinrc", "[Windows]\nBorderSnapZone=29\n")
        self.calls.return_value = subprocess.CompletedProcess([], 1, "", "IPC denied")
        with self.assertRaisesRegex(RuntimeError, "pendiente"):
            self.m.reconcile()
        self.assertTrue(self.m.load_json(self.m.META)["pendingReload"])
        self.calls.return_value = subprocess.CompletedProcess([], 0, "", "")
        self.calls.reset_mock()
        self.m.reconcile()
        self.assertNotIn("pendingReload", self.m.load_json(self.m.META))
        self.assertEqual(sum(c.args[0] == ["hyprctl", "reload"] for c in self.calls.call_args_list), 1)

    def test_watches_complete_kconfig_cascade(self):
        watched = self.m.watched_files()
        for base in (self.config / "kdedefaults", self.root / "system"):
            for name in ("kxkbrc", "breezerc", "kwinrulesrc", "plasma-localerc"):
                self.assertIn(base / name, watched)
        self.write(self.root / "system/kwinrc", "[Windows]\nBorderSnapZone=11\n")
        self.write(self.config / "kdedefaults/kwinrc", "[Windows]\nBorderSnapZone=22\n")
        self.m.enter()
        self.assertEqual(self.m.kwin_settings()["borderSnap"], 22)
        self.assertIn("BorderSnapZone=22", (self.config / "kdedefaults/kwinrc").read_text())

    def test_no_import_or_export_outside_breeze(self):
        cfg = self.m.load_json(self.options)
        cfg["appearance"]["bwmTheme"] = "retro"
        self.write(self.options, json.dumps(cfg))
        self.assertFalse(self.m.reconcile())
        self.assertFalse((self.config / "kcminputrc").exists())
        self.assertFalse(self.m.KWIN_STATE.exists())

    def test_single_watch_owns_and_closes_area_observer(self):
        watcher=mock.Mock();watcher.wait.return_value=False
        rules=mock.Mock();areas=mock.Mock()
        with mock.patch.object(self.m,'active',side_effect=[True,False]), \
             mock.patch.object(self.m,'Inotify',return_value=watcher), \
             mock.patch.object(self.m.kwin_rules,'Runtime',return_value=rules), \
             mock.patch.object(self.m.kwin_area,'Runtime',return_value=areas), \
             mock.patch.object(self.m.signal,'signal'):
            self.m.watch()
        areas.tick.assert_called_once();areas.close.assert_called_once()
        rules.close.assert_called_once();watcher.close.assert_called_once()

    def test_restart_stops_existing_owner_before_spawning(self):
        sequence=[]
        with mock.patch.object(self.m,'stop',side_effect=lambda:sequence.append('stop')), \
             mock.patch.object(self.m,'start',side_effect=lambda:sequence.append('start')):
            self.m.restart()
        self.assertEqual(sequence,['stop','start'])

    def test_snap_distances_are_lua_integers_and_factor_can_be_fractional(self):
        self.write(self.config / "kwinrc", "[Windows]\nWindowSnapZone=19\nBorderSnapZone=7\n")
        self.write(self.config / "kdeglobals", "[KDE]\nAnimationDurationFactor=0.5\n")
        self.m.enter()
        k = self.m.kwin_settings()
        self.assertIs(type(k["windowSnap"]), int)
        self.assertIs(type(k["borderSnap"]), int)
        self.assertEqual(k["animationFactor"], 0.5)
        self.assertIn("windowSnap = 19,", self.m.KWIN_STATE.read_text())

    def test_inotify_observes_atomic_replacement_and_new_directories(self):
        watcher = self.m.Inotify()
        self.addCleanup(watcher.close)
        watcher.wait(0)
        tmp = self.options.with_suffix(".tmp")
        self.write(tmp, self.options.read_text() + "\n")
        os.replace(tmp, self.options)
        self.assertTrue(watcher.wait(1))
        self.write(self.config / "kdedefaults/kwinrc", "[Windows]\nPlacement=Centered\n")
        self.assertTrue(watcher.wait(1))
        self.assertIn((self.config / "kdedefaults").resolve(), watcher.dirs)

    def test_invalid_json_does_not_overwrite_any_file(self):
        self.m.enter()
        path = self.config / "kcminputrc"
        text = path.read_text()
        self.write(self.options, '{"incomplete":')
        with self.assertRaises(ValueError):
            self.m.reconcile()
        self.assertEqual(path.read_text(), text)

    def test_kded_guards_preserve_other_modules_and_custom_notification_owner(self):
        self.write(self.config / "kded5rc", "[Module-mine]\nautoload=true\n")
        service = self.root / "data/dbus-1/services/org.freedesktop.Notifications.service"
        self.write(service, "[D-BUS Service]\nName=org.freedesktop.Notifications\nExec=my-server\n")
        self.m.guards()
        self.assertEqual(self.kde("kded5rc")["Module-mine"]["autoload"], "true")
        if Path("/usr/bin/plasma_waitforname").exists():
            self.assertEqual(self.kde("kded5rc")["Module-statusnotifierwatcher"]["autoload"], "false")
        self.assertIn("Exec=my-server", service.read_text())

    def test_external_krdb_does_not_leak_legacy_settings_or_erase_foreign_lines(self):
        self.write(self.config / "gtkrc-2.0", '# mine\ngtk-font-name="Mine"\n')
        self.write(self.config / "Trolltech.conf", "[qt]\nfont=Mine,10\nUnknown=keep\n")
        self.m.enter()
        self.write(self.config / "gtkrc-2.0", '# created by KDE Plasma, today\n#\ngtk-alternative-button-order = 1\ninclude "/a/theme/gtkrc"\ngtk-theme-name="ThirdParty"\n# my new comment\ngtk-extra=1\n')
        self.write(self.config / "Trolltech.conf", "[qt]\nfont=ThirdParty,12\nUnknown=keep\nNewKey=preserved\nPalette\\active=red\n")
        self.m.reconcile()
        self.assertEqual((self.config / "gtkrc-2.0").read_text(), '# mine\ngtk-font-name="Mine"\n# my new comment\ngtk-extra=1\n')
        qt = self.kde("Trolltech.conf")["qt"]
        self.assertEqual(qt["font"], "Mine,10")
        self.assertEqual(qt["Unknown"], "keep")
        self.assertEqual(qt["NewKey"], "preserved")
        self.assertNotIn("Palette\\active", qt)

    def test_lua_data_cannot_inject_commands(self):
        self.write(self.config / "kwinrc", '[Windows]\nTitlebarDoubleClickCommand=\"); os.execute("bad") --\n')
        self.m.enter()
        self.assertIn('doubleClick = "\\\"); os.execute(\\"bad\\") --"', self.m.KWIN_STATE.read_text())

    def test_global_theme_change_selects_matching_kvantum_only_on_change(self):
        kv = self.config / "Kvantum"
        for name in ("Sweet-Ambar-Blue", "Nordic-Darker", "Layan"):
            self.write(kv / name / f"{name}.kvconfig", "[General]\n")
        self.write(kv / "Layan/LayanDark.kvconfig", "[General]\n")
        self.write(kv / "kvantum.kvconfig", "[General]\ntheme=LayanDark\nother=keep\n")
        laf = self.root / "data/plasma/look-and-feel"
        self.write(laf / "com.example.nordicdarker/metadata.json", json.dumps({"KPlugin": {"Name": "Nordic darker"}}))
        globals_ = self.config / "kdeglobals"
        theme = lambda: self.kde("Kvantum/kvantum.kvconfig")["General"]["theme"]

        def apply(package, style):
            self.write(globals_, f"[KDE]\nLookAndFeelPackage={package}\nwidgetStyle={style}\n")
            self.m.reconcile()

        apply("org.kde.breezedark.desktop", "Breeze")  # primera vez: sólo recuerda
        self.assertEqual(theme(), "LayanDark")
        apply("Sweet-Ambar-Blue", "kvantum")
        self.assertEqual(theme(), "Sweet-Ambar-Blue")
        self.assertEqual(self.kde("Kvantum/kvantum.kvconfig")["General"]["other"], "keep")
        # Elección manual posterior: se respeta mientras no cambie el tema global.
        self.write(kv / "kvantum.kvconfig", "[General]\ntheme=LayanDark\n")
        self.m.reconcile()
        self.assertEqual(theme(), "LayanDark")
        apply("com.example.nordicdarker", "kvantum")  # por el nombre del paquete
        self.assertEqual(theme(), "Nordic-Darker")
        apply("Unknown-Theme", "kvantum")  # sin tema Kvantum igual: no se toca
        self.assertEqual(theme(), "Nordic-Darker")
        apply("Sweet-Ambar-Blue", "Breeze")  # el tema global no usa Kvantum
        self.assertEqual(theme(), "Nordic-Darker")
        apply("Sweet-Ambar-Blue", "kvantum-dark")  # mismo global, estilo activado después
        self.assertEqual(theme(), "Sweet-Ambar-Blue")

    def test_kvantum_in_native_theme_directory(self):
        name = "ThirdParty"
        self.write(self.root / "data/themes" / name / "Kvantum" / f"{name}.kvconfig", "[%General]\n")
        meta = {"lookAndFeel": "old", "lookAndFeelStyle": "Breeze"}
        self.assertTrue(self.m.sync_kvantum(meta, {"KDE": {"LookAndFeelPackage": name, "widgetStyle": "kvantum"}}))
        self.assertEqual(self.kde("Kvantum/kvantum.kvconfig")["General"]["theme"], name)

    def test_kvantum_notification_is_shared_coalesced_and_retried(self):
        path = self.config / "Kvantum/kvantum.kvconfig"
        self.assertIn(path, self.m.watched_files())
        meta = {}
        self.write(path, "[General]\ntheme=First\n")
        self.assertTrue(self.m.notify_kvantum(meta))
        self.calls.assert_called_with(["dbus-send", "--session", "--type=signal", "/QtStyleSync", "org.bwm.QtStyleSync.configChanged"])
        self.calls.reset_mock()
        self.assertFalse(self.m.notify_kvantum(meta))
        self.calls.assert_not_called()
        self.write(path, "[General]\ntheme=Second\n")
        self.calls.return_value = subprocess.CompletedProcess([], 1, "", "")
        self.assertFalse(self.m.notify_kvantum(meta))
        self.calls.return_value = subprocess.CompletedProcess([], 0, "", "")
        self.assertTrue(self.m.notify_kvantum(meta))

    def test_patch_preserves_unrelated_content_and_final_line_without_newline(self):
        self.assertEqual(self.m.patch_ini("# own\n[Other]\nKey=100%", {("Other", "New"): "yes"}),
                         "# own\n[Other]\nKey=100%\nNew=yes\n")
        self.assertEqual(self.m.patch_ini("[A]\nX=old\nY=keep\n", {("A", "X"): None}), "[A]\nY=keep\n")

    def test_focus_policy_maps_click_to_follow_mouse_2_and_follows_to_1(self):
        lua = shutil.which("lua5.4") or shutil.which("lua")
        if not lua:
            self.skipTest("lua interpreter not available")
        misc = ROOT / "config/hypr/skins/plasma/hypr/misc.lua"
        kwin = ROOT / "config/hypr/skins/plasma/hypr/kwin.lua"
        harness = (
            "local last = nil\n"
            "hl = { config = function(t) last = t end, window_rule = function() end }\n"
            f"dofile({json.dumps(str(misc))})\n"
            "assert(last.input.follow_mouse == 2, 'misc.lua follow_mouse=' .. tostring(last.input.follow_mouse))\n"
            f"dofile({json.dumps(str(kwin))})\n"
            "print(last.input.follow_mouse)\n"
        )
        self.write(self.config / "kwinrc", "[Windows]\nFocusPolicy=ClickToFocus\n")
        self.m.enter()
        click = subprocess.run([lua, "-e", harness], capture_output=True, text=True, check=True)
        self.assertEqual(click.stdout.strip(), "2")

        self.write(self.config / "kwinrc", "[Windows]\nFocusPolicy=FocusFollowsMouse\n")
        self.m.reconcile()
        follows = subprocess.run([lua, "-e", harness], capture_output=True, text=True, check=True)
        self.assertEqual(follows.stdout.strip(), "1")

    def test_kwin_blur_effect_maps_to_hyprland_blur(self):
        lua = shutil.which("lua5.4") or shutil.which("lua")
        if not lua:
            self.skipTest("lua interpreter not available")
        kwin = ROOT / "config/hypr/skins/plasma/hypr/kwin.lua"
        harness = (
            "local last = nil\n"
            "hl = { config = function(t) last = t end, window_rule = function() end }\n"
            f"dofile({json.dumps(str(kwin))})\n"
            "local b = last.decoration.blur\n"
            "print(tostring(b.enabled) .. ' ' .. b.passes .. ' ' .. b.size .. ' ' .. b.noise .. ' ' .. b.vibrancy)\n"
        )
        # KWin defaults: effect on, strength 15 (4 iterations, offset 8).
        self.write(self.config / "kwinrc", "[Windows]\nFocusPolicy=ClickToFocus\n")
        self.m.enter()
        self.assertEqual(self.m.kwin_settings()["blurStrength"], 15)
        out = subprocess.run([lua, "-e", harness], capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.split(), ["true", "4", "8", "0", "0.12"])
        self.assertEqual(self.m.kwin_settings()["blurSaturation"], 150)
        self.assertEqual(self.m.kwin_settings()["blurNoise"], 5)
        # Saturation 100 %: KWin applies an identity matrix, so no vibrancy
        self.write(self.config / "kwinrc", "[Effect-blur]\nSaturation=100\n")
        self.m.reconcile()
        out = subprocess.run([lua, "-e", harness], capture_output=True, text=True, check=True)
        self.assertEqual(float(out.stdout.split()[4]), 0.0)
        self.write(self.config / "kwinrc", "[Windows]\nFocusPolicy=ClickToFocus\n")
        self.m.reconcile()
        # Strength 3 (2 iterations, offset 2.5) and the effect disabled in [Plugins]
        self.write(self.config / "kwinrc", "[Plugins]\nblurEnabled=false\n\n[Effect-blur]\nBlurStrength=3\n")
        self.m.reconcile()
        out = subprocess.run([lua, "-e", harness], capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.split(), ["false", "2", "3", "0", "0.12"])
        # Out of range strengths are clamped like the KCM slider
        self.write(self.config / "kwinrc", "[Effect-blur]\nBlurStrength=99\n")
        self.assertEqual(self.m.kwin_settings()["blurStrength"], 15)

    def test_native_blur_uses_kde_settings_and_retains_old_plugin_fallback(self):
        lua = shutil.which("lua5.4") or shutil.which("lua")
        if not lua:
            self.skipTest("lua interpreter not available")
        self.write(self.config / "kwinrc", "[Plugins]\nblurEnabled=false\n\n[Effect-blur]\nBlurStrength=6\nSaturation=180\nNoiseStrength=7\n")
        self.m.enter()
        self.assertEqual(self.m.kwin_settings()["blurNoise"], 7)
        path = ROOT / "config/hypr/skins/plasma/hypr/kwin.lua"
        for response, optimized in (("return true", "false"), ("return false", "true"), ("error('unavailable')", "true")):
            harness = (
                "local seen, blur\n"
                "hl = {plugin={breezebars={blur_config=function(t) seen=t; " + response + " end}}, "
                "config=function(t) if t.decoration then blur=t.decoration.blur end end}\n"
                f"dofile({json.dumps(str(path))})\n"
                "print(tostring(seen.enabled),seen.strength,seen.saturation,seen.noise,tostring(blur.new_optimizations))\n"
            )
            with self.subTest(response=response):
                out = subprocess.run([lua, "-e", harness], capture_output=True, text=True, check=True)
                self.assertEqual(out.stdout.split(), ["false", "6", "180", "7", optimized])

    def test_kwin_default_animations_and_duration_factor(self):
        if not shutil.which("lua"):
            self.skipTest("lua is needed to evaluate animations.lua")
        anim_lua = ROOT / "config/hypr/skins/plasma/hypr/animations.lua"
        kwin_lua = ROOT / "config/hypr/skins/plasma/hypr/kwin.lua"
        # No MD3 curves or popin 60% remain in Breeze's animation route
        self.assertNotIn("md3_", anim_lua.read_text())
        self.assertNotIn("popin 60%", anim_lua.read_text())
        self.assertNotIn("md3_", kwin_lua.read_text())

        def eval_anim(with_adapter=False):
            self.m.generate_kwin()
            script = f"""
            local cfg, curves, anims, adapter, layers = {{}}, {{}}, {{}}, {{}}, {{}}
            hl = {{
                config = function(t)
                    if t.animations then cfg.enabled = t.animations.enabled end
                end,
                curve = function(name, spec) curves[name] = spec end,
                animation = function(a) anims[a.leaf] = a end,
                layer_rule = function(r) layers[r.name] = r end,
            }}
            if {str(with_adapter).lower()} then
                hl.plugin = {{breezebars = {{scale_config = function(spec) adapter = spec end}}}}
            end
            dofile({str(anim_lua)!r})
            local function f(v) return v == nil and "nil" or tostring(v) end
            local wi = anims.windowsIn or {{}}
            local wo = anims.windowsOut or {{}}
            local wm = anims.windowsMove or {{}}
            local fli = anims.fadeLayersIn or {{}}
            local flo = anims.fadeLayersOut or {{}}
            local ws = anims.workspaces or {{}}
            local sp = curves.kwin_slide or {{}}
            local sl = layers["breeze-sliding-layers"] or {{}}
            print(table.concat({{
                f(cfg.enabled),
                f(wi.enabled), f(wi.speed), f(wi.bezier), f(wi.style),
                f(wo.bezier), f(wo.style),
                f(wm.enabled), f(wm.speed),
                f(fli.speed), f(flo.speed),
                f(ws.enabled), f(ws.spring), f(sp.stiffness),
                f((anims.fadeDim or {{}}).enabled), f(adapter.enabled), f(adapter.in_scale),
                f(sl.animation), f(sl.no_anim),
            }}, "|"))
            """
            out = subprocess.run(["lua", "-e", script], check=True, text=True, capture_output=True)
            return out.stdout.strip().split("|")

        # Factor 1 (default KWin 6.7.5)
        self.write(self.config / "kdeglobals", "[KDE]\nAnimationDurationFactor=1\n")
        r1 = eval_anim()
        self.assertEqual(r1[:13], [
            "true", "true", "2.0", "kwin_out_cubic", "popin 80%",
            "kwin_in_cubic", "popin 80%", "true", "2.5",
            "1.5", "6.0", "true", "kwin_slide",
        ])
        self.assertAlmostEqual(float(r1[13]), 300.0, places=2)
        self.assertEqual(r1[14], "false")  # No initial dim flash inherited from fade
        self.assertEqual(r1[17:19], ["slide", "nil"])
        self.assertEqual(eval_anim(True)[15:17], ["true", "0.8"])

        # Factor 2 (twice as slow: speed doubles, spring stiffness halves)
        self.write(self.config / "kdeglobals", "[KDE]\nAnimationDurationFactor=2\n")
        r2 = eval_anim()
        self.assertEqual(r2[2], "4.0")
        self.assertEqual(r2[8], "5.0")
        self.assertAlmostEqual(float(r2[13]), 150.0, places=2)

        # Factor 0 (instant: animations disabled)
        self.write(self.config / "kdeglobals", "[KDE]\nAnimationDurationFactor=0\n")
        r0 = eval_anim()
        self.assertEqual(r0[0], "false")
        self.assertEqual(eval_anim(True)[15], "false")  # Disable candidate before early return

        # Return to factor 1 (must restore exact defaults)
        self.write(self.config / "kdeglobals", "[KDE]\nAnimationDurationFactor=1\n")
        self.assertEqual(eval_anim(), r1)

        # KWin plugin toggles and Effect-scale parameters
        self.write(self.config / "kwinrc",
                   "[Plugins]\nscaleEnabled=false\nslideEnabled=false\nmaximizeEnabled=false\nslidingpopupsEnabled=false\n"
                   "[Effect-scale]\nDuration=300\nInScale=0.9\nOutScale=0.85\n")
        rt = eval_anim()
        self.assertEqual(rt[1], "false")       # windowsIn disabled
        self.assertEqual(rt[2], "3.0")         # 300 ms
        self.assertEqual(rt[4], "popin 90%")
        self.assertEqual(rt[6], "popin 85%")
        self.assertEqual(rt[7], "false")       # windowsMove disabled
        self.assertEqual(rt[11], "false")      # workspaces disabled
        self.assertEqual(rt[17:19], ["fade", "nil"])
        self.assertEqual(eval_anim(True)[15:17], ["false", "0.9"])

        self.write(self.config / "kwinrc",
                   "[Plugins]\nslidingpopupsEnabled=false\nfadingpopupsEnabled=false\n")
        self.assertEqual(eval_anim()[17:19], ["nil", "true"])

    def test_cursor_import_from_kcm_cursortheme_calls_manager_and_syncs(self):
        (self.root / "data/icons/Sweet-cursors/cursors").mkdir(parents=True)
        self.m.enter()
        self.assertEqual(self.kde("kcminputrc")["Mouse"]["cursorTheme"], "User-Cursor")
        self.assertEqual(self.kde("kcminputrc")["Mouse"]["cursorSize"], "32")

        applied = []

        def fake_run(argv, timeout=15, env=None):
            if any("cursor-manager.py" in str(a) for a in argv):
                applied.append((argv, env))
                theme, size = argv[-2], argv[-1]
                self.write(
                    self.config / "hypr/modules/cursor.lua",
                    f'hl.env("HYPRCURSOR_THEME", "{theme}")\nhl.env("HYPRCURSOR_SIZE", "{size}")\n'
                    f'hl.env("XCURSOR_THEME", "{theme}")\nhl.env("XCURSOR_SIZE", "{size}")\n',
                )
            return subprocess.CompletedProcess(argv, 0, "", "")

        self.calls.side_effect = fake_run
        self.write(self.config / "kcminputrc", "[Mouse]\ncursorTheme=Sweet-cursors\ncursorSize=48\n")
        self.m.reconcile()

        self.assertEqual(len(applied), 1)
        self.assertEqual(applied[0][0][-3:], ["apply", "Sweet-cursors", "48"])
        self.assertEqual(applied[0][1].get("BWM_SKIP_SETTINGS_HOOK"), "1")
        self.assertEqual(self.m.cursor(), ("Sweet-cursors", "48"))
        self.assertEqual(self.kde("kcminputrc")["Mouse"]["cursorTheme"], "Sweet-cursors")
        self.assertEqual(self.kde("kcminputrc")["Mouse"]["cursorSize"], "48")

        # Subsequent BWM change (e.g. from another skin/CLI) wins over KDE without re-invoking apply.
        self.write(
            self.config / "hypr/modules/cursor.lua",
            'hl.env("XCURSOR_THEME", "User-Cursor")\nhl.env("XCURSOR_SIZE", "24")\n',
        )
        self.m.reconcile()
        self.assertEqual(len(applied), 1)
        self.assertEqual(self.kde("kcminputrc")["Mouse"]["cursorTheme"], "User-Cursor")
        self.assertEqual(self.kde("kcminputrc")["Mouse"]["cursorSize"], "24")

    def test_cursor_import_handles_kconfig_default_removal_and_zero_size(self):
        (self.root / "data/icons/breeze_cursors/cursors").mkdir(parents=True)
        self.write(self.config / "kdedefaults/kcminputrc", "[Mouse]\ncursorTheme=breeze_cursors\n")
        self.m.enter()
        self.assertEqual(self.kde("kcminputrc")["Mouse"]["cursorTheme"], "User-Cursor")
        self.assertEqual(self.kde("kcminputrc")["Mouse"]["cursorSize"], "32")

        applied = []

        def fake_run(argv, timeout=15, env=None):
            if any("cursor-manager.py" in str(a) for a in argv):
                applied.append(argv[-2:])
                theme, size = argv[-2], argv[-1]
                self.write(
                    self.config / "hypr/modules/cursor.lua",
                    f'hl.env("XCURSOR_THEME", "{theme}")\nhl.env("XCURSOR_SIZE", "{size}")\n',
                )
            return subprocess.CompletedProcess(argv, 0, "", "")

        self.calls.side_effect = fake_run
        # KConfigXT deletes cursorTheme when matching kdedefaults and writes cursorSize=0 for resolution-dependent.
        self.write(self.config / "kcminputrc", "[Mouse]\ncursorSize=0\n")
        self.m.reconcile()

        self.assertEqual(applied, [["breeze_cursors", "24"]])
        self.assertEqual(self.m.cursor(), ("breeze_cursors", "24"))
        self.assertEqual(self.kde("kcminputrc")["Mouse"]["cursorTheme"], "breeze_cursors")
        self.assertEqual(self.kde("kcminputrc")["Mouse"]["cursorSize"], "24")


if __name__ == "__main__":
    unittest.main()
