#!/usr/bin/env python3
"""BWM Spicetify theme manager with live CSS reload and zero Spotify restarts.

Distributes and maintains BWM's unified Spicetify theme (`BWM`), whose `theme.js`
fetches `colors.css` and `user.css` live inside Spotify whenever `spicetify -n refresh`
updates them. Changing skins (default / Breeze / Retro), wallpapers, or themes
never closes, kills, or restarts Spotify.
"""
from __future__ import annotations

import argparse
import fcntl
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config")
RUNTIME_DIR = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp")

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_THEMES_DIR = SCRIPT_DIR.parents[1] / "spicetify" / "Themes" / "BWM"
SPICETIFY_DIR = CONFIG_DIR / "spicetify"
SPICETIFY_CONFIG = SPICETIFY_DIR / "config-xpui.ini"
USER_THEME_DIR = SPICETIFY_DIR / "Themes" / "BWM"
LOCK_FILE = RUNTIME_DIR / "bwm-spotify.lock"

THEME_NAME = "BWM"
SCHEME_NAME = "BWM"
VALID_SKINS = ("default", "plasma", "retro")
FONT_STATE = HOME / ".local" / "state" / "bwm" / "font"
DEFAULT_FONT = "JetBrainsMono Nerd Font"


def _system_font() -> str:
    try:
        font = FONT_STATE.read_text(encoding="utf-8").strip()
        if font:
            return font
    except OSError:
        pass
    return DEFAULT_FONT


def find_spicetify() -> str | None:
    cmd = shutil.which("spicetify")
    if cmd:
        return cmd
    local = HOME / ".spicetify" / "spicetify"
    if local.is_file() and os.access(local, os.X_OK):
        return str(local)
    return None


def _style_for_skin(skin_id: str | None) -> str:
    if skin_id in VALID_SKINS:
        return skin_id
    if skin_id:
        try:
            import bwm_skins
            palette = bwm_skins.skin(skin_id).get("palette", "matugen")
            if palette == "omarchy":
                return "retro"
            if palette == "breeze":
                return "plasma"
        except Exception:
            pass
    return "default"


def detect_skin(explicit: str | None = None) -> str:
    for candidate in (explicit, os.environ.get("BWM_TARGET_SKIN")):
        if candidate:
            return _style_for_skin(candidate)
    theme_lua = CONFIG_DIR / "hypr" / "modules" / "theme.lua"
    try:
        m = re.search(r'name\s*=\s*"([a-z0-9_-]+)"', theme_lua.read_text(encoding="utf-8"))
        if m:
            return _style_for_skin(m.group(1))
    except OSError:
        pass
    return "default"


def _parse_hex(value: str) -> tuple[int, int, int] | None:
    h = (value or "").strip().lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", h):
        return None
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _luminance(rgb: tuple[int, int, int]) -> float:
    def ch(c: int) -> float:
        x = c / 255.0
        return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def parse_color_ini(text: str) -> dict[str, str]:
    colors: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith((";", "#", "[")):
            continue
        if "=" in line:
            k, v = line.split("=", 1)
            colors[k.strip().lower()] = v.strip().lstrip("#")
    return colors


def contrast_on_accent(accent_hex: str) -> str:
    rgb = _parse_hex(accent_hex)
    if rgb is None:
        return "#111318"
    return "#111318" if _luminance(rgb) > 0.34 else "#ffffff"


def is_light_palette(main_hex: str) -> bool:
    rgb = _parse_hex(main_hex)
    return rgb is not None and _luminance(rgb) > 0.38


def _write_if_changed(path: Path, content: str) -> bool:
    try:
        if path.is_file() and path.read_text(encoding="utf-8") == content:
            return False
    except OSError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.bwm-tmp")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, path)
    return True


def _spicetify_ini_get(key: str, cfg_path: Path | None = None) -> str:
    cfg = cfg_path or SPICETIFY_CONFIG
    try:
        text = cfg.read_text(encoding="utf-8")
    except OSError:
        return ""
    m = re.search(rf"^{re.escape(key)}\s*=\s*(.*)$", text, flags=re.M)
    return m.group(1).strip() if m else ""


def render_user_css(skin: str, color_ini_text: str, repo_theme_dir: Path = REPO_THEMES_DIR) -> str:
    skin = skin if skin in VALID_SKINS else "default"
    style_path = repo_theme_dir / "styles" / f"{skin}.css"
    if not style_path.is_file():
        style_path = repo_theme_dir / "styles" / "default.css"
    base_css = style_path.read_text(encoding="utf-8")
    if skin == "retro":
        font = _system_font()
        if font != DEFAULT_FONT:
            base_css = base_css.replace(DEFAULT_FONT, font)
    colors = parse_color_ini(color_ini_text)
    mode = "light" if is_light_palette(colors.get("main", "")) else "dark"
    on_accent = contrast_on_accent(colors.get("button", ""))
    header = (
        f"/* bwm-skin: {skin} | bwm-mode: {mode} */\n"
        f":root {{ --bwm-on-accent: {on_accent}; }}\n\n"
    )
    return header + base_css


def format_retro_color_ini(colors: dict) -> str:
    s = lambda k: str(colors[k]).lstrip("#")
    return (
        f"[{SCHEME_NAME}]\n"
        f"text               = {s('foreground')}\n"
        f"subtext            = {s('dark_foreground')}\n"
        f"nav-active-text    = {s('accent')}\n"
        f"main               = {s('background')}\n"
        f"main-elevated      = {s('lighter_background')}\n"
        f"highlight          = {s('selection')}\n"
        f"highlight-elevated = {s('lighter_background')}\n"
        f"sidebar            = {s('background')}\n"
        f"player             = {s('background')}\n"
        f"card               = {s('lighter_background')}\n"
        f"shadow             = {s('darker_background')}\n"
        f"selected-row       = {s('selection')}\n"
        f"button             = {s('accent')}\n"
        f"button-active      = {s('bright_foreground')}\n"
        f"button-secondary   = {s('foreground')}\n"
        f"button-disabled    = {s('muted')}\n"
        f"tab-active         = {s('selection')}\n"
        f"notification       = {s('accent')}\n"
        f"notification-error = {s('red')}\n"
        f"misc               = {s('accent')}\n"
    )


def _xpui_dir(cfg_path: Path | None = None) -> Path | None:
    spotify_path = _spicetify_ini_get("spotify_path", cfg_path)
    if not spotify_path:
        return None
    return Path(spotify_path) / "Apps" / "xpui"


def _xpui_has_theme_js(cfg_path: Path | None = None) -> bool:
    xpui = _xpui_dir(cfg_path)
    if not xpui:
        return False
    index_html = xpui / "index.html"
    try:
        return "theme.js" in index_html.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False


def _xpui_in_sync(user_theme_dir: Path | None = None, cfg_path: Path | None = None) -> bool:
    """Return True only if Apps/xpui/{colors.css,user.css} already match Themes/BWM/*."""
    xpui = _xpui_dir(cfg_path)
    if not xpui:
        return False
    theme_dir = user_theme_dir or USER_THEME_DIR
    try:
        want_user = (theme_dir / "user.css").read_text(encoding="utf-8")
        have_user = (xpui / "user.css").read_text(encoding="utf-8")
        if want_user != have_user:
            return False
        want_colors = parse_color_ini((theme_dir / "color.ini").read_text(encoding="utf-8"))
        have_colors_css = (xpui / "colors.css").read_text(encoding="utf-8")
    except OSError:
        return False
    if not want_colors:
        return False
    for key, val in want_colors.items():
        if not re.search(rf"--spice-{re.escape(key)}\s*:\s*#{re.escape(val)}\b", have_colors_css, re.I):
            return False
    return True


def _config_ready(cfg_path: Path | None = None) -> bool:
    return (
        _spicetify_ini_get("current_theme", cfg_path) == THEME_NAME
        and _spicetify_ini_get("color_scheme", cfg_path) == SCHEME_NAME
        and _spicetify_ini_get("inject_css", cfg_path) == "1"
        and _spicetify_ini_get("inject_theme_js", cfg_path) == "1"
        and _spicetify_ini_get("replace_colors", cfg_path) == "1"
    )


def _normalize_color_ini(text: str) -> str:
    """Ensure the scheme section header matches `[BWM]`."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if re.fullmatch(r"\s*\[[^\]]+\]\s*", line):
            lines[i] = f"[{SCHEME_NAME}]"
            return "\n".join(lines) + "\n"
    return f"[{SCHEME_NAME}]\n" + text


def prepare_theme_files(
    skin: str,
    color_ini: str | None = None,
    *,
    user_theme_dir: Path | None = None,
    repo_theme_dir: Path | None = None,
) -> bool:
    """Ensure `~/.config/spicetify/Themes/BWM/` has up-to-date color.ini, user.css, and theme.js."""
    user_theme_dir = user_theme_dir or USER_THEME_DIR
    repo_theme_dir = repo_theme_dir or REPO_THEMES_DIR
    user_theme_dir.mkdir(parents=True, exist_ok=True)
    changed = False

    color_path = user_theme_dir / "color.ini"
    if color_ini is not None:
        normalized = _normalize_color_ini(color_ini)
        changed |= _write_if_changed(color_path, normalized)
    elif color_path.is_file():
        current = color_path.read_text(encoding="utf-8")
        normalized = _normalize_color_ini(current)
        if normalized != current:
            changed |= _write_if_changed(color_path, normalized)
    else:
        default_ini = (repo_theme_dir / "color.ini").read_text(encoding="utf-8")
        changed |= _write_if_changed(color_path, default_ini)

    color_text = color_path.read_text(encoding="utf-8")
    user_css = render_user_css(skin, color_text, repo_theme_dir=repo_theme_dir)
    changed |= _write_if_changed(user_theme_dir / "user.css", user_css)

    theme_js_src = repo_theme_dir / "theme.js"
    if theme_js_src.is_file():
        changed |= _write_if_changed(user_theme_dir / "theme.js", theme_js_src.read_text(encoding="utf-8"))

    return changed


def user_css_matches_skin(skin: str, user_theme_dir: Path = USER_THEME_DIR) -> bool:
    user_css = user_theme_dir / "user.css"
    try:
        first_line = user_css.read_text(encoding="utf-8").splitlines()[0]
    except (OSError, IndexError):
        return False
    return f"bwm-skin: {skin} " in first_line or f"bwm-skin: {skin}|" in first_line


def sync(
    skin: str | None = None,
    color_ini: str | None = None,
    *,
    force: bool = False,
) -> bool:
    """Update the BWM Spicetify theme and push it to xpui without ever restarting Spotify."""
    spicetify = find_spicetify()
    if not spicetify or not SPICETIFY_CONFIG.is_file():
        return False

    target_skin = detect_skin(skin)
    LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK_FILE, "w", encoding="utf-8") as lock_fh:
        fcntl.flock(lock_fh, fcntl.LOCK_EX)
        files_changed = prepare_theme_files(target_skin, color_ini)
        cfg_ok = _config_ready()
        js_injected = _xpui_has_theme_js()

        if not cfg_ok:
            subprocess.run(
                [
                    spicetify, "-q", "config",
                    "current_theme", THEME_NAME,
                    "color_scheme", SCHEME_NAME,
                    "inject_css", "1",
                    "inject_theme_js", "1",
                    "replace_colors", "1",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )

        need_apply = (not cfg_ok) or (not js_injected)
        if not need_apply and not files_changed and not force and _xpui_in_sync():
            return True

        # Always pass -n (--no-restart): Spotify is NEVER closed or killed.
        # Fast path: `refresh` rewrites colors.css, user.css, and theme.js in xpui (~100 ms),
        # and theme.js picks them up live inside the running Spotify window.
        if not need_apply:
            res = subprocess.run(
                [spicetify, "-q", "-n", "refresh"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
            if res.returncode == 0:
                return True

        res = subprocess.run(
            [spicetify, "-q", "-n", "apply"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        if res.returncode != 0:
            # Handles both fresh Spotify updates (backup apply) and Spicetify CLI upgrades
            # whose preprocessed backup is outdated (restore backup apply) — always with -n.
            for args in (("restore", "backup", "apply"), ("backup", "apply")):
                res = subprocess.run(
                    [spicetify, "-q", "-n", *args],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
                if res.returncode == 0:
                    break
        return res.returncode == 0


def apply_retro(colors: dict) -> bool:
    """Write the Retro Omarchy palette into the unified BWM theme and refresh live."""
    return sync(skin="retro", color_ini=format_retro_color_ini(colors))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Actualiza el tema BWM de Spotify en vivo (sin reiniciar).")
    parser.add_argument("--skin", default=None, help="Skin objetivo (por defecto se autodetecta)")
    parser.add_argument("--force", action="store_true", help="Forzar spicetify -n refresh aunque no hayan cambiado los archivos")
    args = parser.parse_args(argv)
    sync(skin=args.skin, force=args.force)
    return 0


if __name__ == "__main__":
    sys.exit(main())
