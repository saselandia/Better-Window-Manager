"""Tests for BWM's Spotify (Spicetify) and Discord (Vesktop/Vencord) themes."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "config" / "hypr" / "scripts"
PLASMA_SCRIPTS = REPO / "config" / "hypr" / "skins" / "plasma" / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(PLASMA_SCRIPTS))

import bwm_discord
import bwm_omarchy
import bwm_spotify
import plasma_palette


class SpotifyThemeTests(unittest.TestCase):
    def test_spicetify_template_has_all_20_keys_and_renders_cleanly(self):
        tpl_path = REPO / "config" / "matugen" / "templates" / "spicetify.ini"
        text = tpl_path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("[BWM]\n"))
        expected_keys = {
            "text", "subtext", "nav-active-text", "main", "main-elevated",
            "highlight", "highlight-elevated", "sidebar", "player", "card",
            "shadow", "selected-row", "button", "button-active",
            "button-secondary", "button-disabled", "tab-active",
            "notification", "notification-error", "misc",
        }
        found_keys = set(bwm_spotify.parse_color_ini(text).keys())
        self.assertEqual(found_keys, expected_keys)

        # Render with Breeze Dark and Breeze Light palettes
        for dark_bg in ("32,35,38", "239,240,241"):
            scheme = plasma_palette.Scheme({"Colors:Window": {"BackgroundNormal": dark_bg}})
            roles = plasma_palette.m3(scheme)
            rendered = bwm_omarchy.render_matugen(text, roles, "")
            self.assertNotIn("{{", rendered)
            parsed = bwm_spotify.parse_color_ini(rendered)
            self.assertEqual(set(parsed.keys()), expected_keys)
            for k, v in parsed.items():
                self.assertRegex(v, r"^[0-9a-fA-F]{6}$", f"key {k}={v}")

    def test_render_user_css_for_all_skins_and_contrast(self):
        dark_ini = "[BWM]\nmain = 121318\nbutton = c5c0ff\n"
        light_ini = "[BWM]\nmain = eff0f1\nbutton = 1b3a6b\n"

        for skin in ("default", "plasma", "retro"):
            css_dark = bwm_spotify.render_user_css(skin, dark_ini)
            self.assertIn(f"/* bwm-skin: {skin} | bwm-mode: dark */", css_dark)
            self.assertIn("--bwm-on-accent: #111318;", css_dark)
            self.assertIn(".encore-bright-accent-set", css_dark)
            self.assertIn(".main-home-homeHeader", css_dark)
            # Regression: never paint a solid background on .main-playButton-PlayButton wrapper
            self.assertIsNone(re.search(r"\.main-playButton-PlayButton\s*\{[^}]*background", css_dark))

            css_light = bwm_spotify.render_user_css(skin, light_ini)
            self.assertIn(f"/* bwm-skin: {skin} | bwm-mode: light */", css_light)
            self.assertIn("--bwm-on-accent: #ffffff;", css_light)

    def test_prepare_theme_files_normalizes_header_and_installs_theme_js(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "BWM"
            changed = bwm_spotify.prepare_theme_files(
                "plasma",
                "[MaterialYou]\nmain = 141618\nbutton = 3daee9\n",
                user_theme_dir=dst,
            )
            self.assertTrue(changed)
            self.assertTrue((dst / "color.ini").read_text(encoding="utf-8").startswith("[BWM]\n"))
            self.assertTrue((dst / "theme.js").is_file())
            self.assertTrue(bwm_spotify.user_css_matches_skin("plasma", user_theme_dir=dst))
            # Second call with same inputs is a no-op
            self.assertFalse(
                bwm_spotify.prepare_theme_files(
                    "plasma",
                    "[MaterialYou]\nmain = 141618\nbutton = 3daee9\n",
                    user_theme_dir=dst,
                )
            )

    def test_sync_never_kills_or_restarts_spotify(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            xpui = tmp_path / "spotify" / "Apps" / "xpui"
            xpui.mkdir(parents=True)
            (xpui / "index.html").write_text("<html><script src='theme.js'></script></html>", encoding="utf-8")
            cfg = tmp_path / "config-xpui.ini"
            cfg.write_text(
                "[Setting]\n"
                "current_theme = BWM\n"
                "color_scheme = BWM\n"
                "inject_css = 1\n"
                "inject_theme_js = 1\n"
                "replace_colors = 1\n"
                f"spotify_path = {tmp_path / 'spotify'}\n",
                encoding="utf-8",
            )
            user_dir = tmp_path / "Themes" / "BWM"
            calls = []

            def fake_run(cmd, **kwargs):
                calls.append(cmd)
                return mock.Mock(returncode=0)

            with (
                mock.patch.object(bwm_spotify, "SPICETIFY_CONFIG", cfg),
                mock.patch.object(bwm_spotify, "USER_THEME_DIR", user_dir),
                mock.patch.object(bwm_spotify, "LOCK_FILE", tmp_path / "spotify.lock"),
                mock.patch.object(bwm_spotify, "find_spicetify", return_value="/usr/bin/spicetify"),
                mock.patch.object(bwm_spotify.subprocess, "run", side_effect=fake_run),
            ):
                ok = bwm_spotify.sync(skin="default", color_ini="[BWM]\nmain = 121318\nbutton = c5c0ff\n")
                self.assertTrue(ok)
                self.assertEqual(calls, [["/usr/bin/spicetify", "-q", "-n", "refresh"]])

                # Simulate matugen post_hook: color.ini was already overwritten on disk before
                # reload-spotify.sh invokes sync(color_ini=None), while xpui/colors.css still has old colors
                calls.clear()
                (xpui / "user.css").write_text((user_dir / "user.css").read_text(encoding="utf-8"), encoding="utf-8")
                (xpui / "colors.css").write_text(":root { --spice-main: #000000; --spice-button: #ffffff; }\n", encoding="utf-8")
                (user_dir / "color.ini").write_text("[BWM]\nmain = 170b06\nbutton = ffb695\n", encoding="utf-8")
                ok = bwm_spotify.sync(skin="default")
                self.assertTrue(ok)
                self.assertEqual(calls, [["/usr/bin/spicetify", "-q", "-n", "refresh"]])

                # When xpui already matches color.ini and user.css, sync is a fast no-op
                calls.clear()
                (xpui / "colors.css").write_text(":root { --spice-main: #170b06; --spice-button: #ffb695; }\n", encoding="utf-8")
                (xpui / "user.css").write_text((user_dir / "user.css").read_text(encoding="utf-8"), encoding="utf-8")
                ok = bwm_spotify.sync(skin="default")
                self.assertTrue(ok)
                self.assertEqual(calls, [])

                # First-time apply when index.html lacks theme.js still uses -n
                calls.clear()
                (xpui / "index.html").write_text("<html></html>", encoding="utf-8")
                ok = bwm_spotify.sync(skin="retro", color_ini="[BWM]\nmain = 101010\nbutton = ff8800\n")
                self.assertTrue(ok)
                self.assertEqual(calls, [["/usr/bin/spicetify", "-q", "-n", "apply"]])

                # Outdated backup fallback uses -n restore backup apply (never without -n)
                calls.clear()
                def fail_apply_then_ok(cmd, **kwargs):
                    calls.append(cmd)
                    return mock.Mock(returncode=1 if cmd[-1] == "apply" and len(cmd) == 4 else 0)
                with mock.patch.object(bwm_spotify.subprocess, "run", side_effect=fail_apply_then_ok):
                    ok = bwm_spotify.sync(skin="plasma", color_ini="[BWM]\nmain = 202326\nbutton = 3daee9\n")
                    self.assertTrue(ok)
                    self.assertEqual(
                        calls,
                        [
                            ["/usr/bin/spicetify", "-q", "-n", "apply"],
                            ["/usr/bin/spicetify", "-q", "-n", "restore", "backup", "apply"],
                        ],
                    )

    def test_theme_js_syntax_and_live_reload_hooks(self):
        js_path = REPO / "config" / "spicetify" / "Themes" / "BWM" / "theme.js"
        js = js_path.read_text(encoding="utf-8")
        self.assertIn('cache: "no-store"', js)
        self.assertIn("disableStaticUserCSS", js)
        self.assertIn("bwm-live-colors", js)
        self.assertIn("bwm-live-user", js)
        if shutil.which("node"):
            res = subprocess.run(["node", "--check", str(js_path)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)

    def test_reload_spotify_has_no_pkill(self):
        text = (SCRIPTS / "reload-spotify.py").read_text(encoding="utf-8")
        self.assertNotIn("pkill", text)
        self.assertNotIn("flatpak run", text)


class DiscordThemeTests(unittest.TestCase):
    def test_default_and_breeze_template_renders_cleanly_and_preserves_shadows(self):
        tpl = (REPO / "config" / "matugen" / "templates" / "vesktop.css").read_text(encoding="utf-8")
        # Must NOT contain destructive substring background rules or nameplate hiding
        self.assertNotIn('[class*="content_"]', tpl)
        self.assertNotIn('[class*="bg_"]', tpl)
        self.assertNotIn('[class*="member_"]', tpl)
        self.assertNotIn('div[class*="title_"]', tpl)
        self.assertNotIn('header[class*="header_"]', tpl)
        self.assertNotIn('[class*="nameplate"]', tpl)
        # Must exclude custom user profile themes and define Visual Refresh vars + shadows
        self.assertIn(":not(.custom-user-profile-theme)", tpl)
        for token in (
            "--background-base-lowest",
            "--background-base-lower",
            "--background-base-low",
            "--background-surface-high",
            "--background-mod-subtle",
            "--control-primary-background-default",
            "--interactive-background-hover",
            "--shadow-high",
            "--elevation-high",
            "--user-profile-overlay-background",
        ):
            self.assertIn(token, tpl)

        # Render with Breeze Dark and Light schemes
        for bg in ("32,35,38", "239,240,241"):
            scheme = plasma_palette.Scheme({"Colors:Window": {"BackgroundNormal": bg}})
            rendered = bwm_omarchy.render_matugen(tpl, plasma_palette.m3(scheme), "")
            self.assertNotIn("{{", rendered)
            # Regression: variables must use !important to beat html.visual-refresh.theme-dark.theme-darker
            self.assertIn("--background-base-lowest: var(--bwm-bg-lowest) !important;", rendered)
            self.assertIn("--bwm-tint: 8%;", rendered)
            breeze = bwm_discord.adapt_for_skin(rendered, "plasma")
            self.assertIn("@name BWM Plasm", breeze)
            self.assertIn("--bwm-tint: 0%;", breeze)
            self.assertIn("--bwm-radius-panel: 6px;", breeze)

    def test_retro_template_never_hides_nameplated_members_and_renders_all_themes(self):
        tpl = (REPO / "config" / "hypr" / "omarchy" / "themed" / "vesktop.theme.css.tpl").read_text(encoding="utf-8")
        no_comments = re.sub(r"/\*.*?\*/", "", tpl, flags=re.S)
        # Regression check: never hide [class*="nameplate"] (matches nameplated_* on member rows!)
        self.assertIsNone(re.search(r'\[class\*=["\']nameplate["\']\]', no_comments))
        # Regression check: never style bare [class*="unread_"] globally (turns unreadTop/Bottom into cyan blocks)
        self.assertIsNone(re.search(r'(?m)^\s*\[class\*=["\']unread_["\']\]\s*\{', no_comments))
        # Guild icons and member/voice avatars must remove SVG masks in Retro so they are square
        self.assertIn('nav[class*="guilds_"] svg foreignObject', no_comments)
        self.assertIn('[class*="members_"] svg foreignObject', no_comments)
        self.assertIn("mask: none !important;", no_comments)
        self.assertIn('[class*="nameplated_"]', tpl)
        self.assertIn('img[src*="/collectibles/nameplates/"]', tpl)
        self.assertIn("-webkit-text-fill-color", tpl)
        self.assertIn(":not(.custom-user-profile-theme)", tpl)
        self.assertIn("--shadow-high:", tpl)
        self.assertNotIn("box-shadow: none;", tpl.split("Base TUI")[1].split("Paneles")[0])

        # Render against every bundled Omarchy theme
        themes = bwm_omarchy.list_omarchy_themes()
        self.assertGreater(len(themes), 0)
        for t in themes[:10]:
            import tomllib
            raw = tomllib.loads((Path(t["path"]) / "colors.toml").read_text(encoding="utf-8"))
            colors = bwm_omarchy.complete_colors(raw)
            rendered = bwm_omarchy.render_omarchy(tpl, colors)
            self.assertNotIn("{{", rendered, f"unresolved placeholder in theme {t['id']}")

    def test_write_theme_preserves_inode_for_fs_watch(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = Path(tmp) / "vesktop"
            (client / "themes").mkdir(parents=True)
            (client / "settings").mkdir(parents=True)
            target = client / "themes" / "bwm.theme.css"
            target.write_text("/* old */", encoding="utf-8")
            old_inode = target.stat().st_ino

            written = bwm_discord.write_theme("/* new */", client_dirs=(client,))
            self.assertEqual(written, [target])
            self.assertEqual(target.stat().st_ino, old_inode)
            self.assertEqual(target.read_text(encoding="utf-8"), "/* new */")

            # Unchanged content does not rewrite
            self.assertEqual(bwm_discord.write_theme("/* new */", client_dirs=(client,)), [])


if __name__ == "__main__":
    unittest.main()
