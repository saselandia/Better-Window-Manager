#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
BWM Theme Manager (Better Window Manager) - gestor de estilos (skins)
Manages and switches skins ("estilos"; the themes inside a skin, like Retro's Omarchy
themes, are "temas") between:
  1. default (end-4)
  2. Retro (Omarchy)
  3. Plasm
Provides complete settings isolation (config-default.json, config-retro.json, config-plasma.json),
dynamic wallpaper color adaptation (omitted in Plasma: Breeze follows the Plasma colour scheme),
and Hyprland / Quickshell synchronization.
"""

import sys
import os
import json
import argparse
import subprocess
import shutil
import colorsys
from pathlib import Path
from collections import defaultdict

CONFIG_DIR = Path.home() / ".config"
HYPR_THEME_LUA = CONFIG_DIR / "hypr" / "modules" / "theme.lua"
II_CONFIG_JSON = CONFIG_DIR / "illogical-impulse" / "config.json"
CONFIG_DEFAULT_JSON = CONFIG_DIR / "illogical-impulse" / "config-default.json"
BTOP_CONF = CONFIG_DIR / "btop" / "btop.conf"
KITTY_COLORS_CONF = CONFIG_DIR / "kitty" / "kitty-colors.conf"
RETRO_COLORS_JSON = Path.home() / ".local" / "state" / "quickshell" / "user" / "generated" / "retro-colors.json"
HYPR_RETRO_COLORS_LUA = CONFIG_DIR / "hypr" / "modules" / "retro_colors.lua"
HYPR_PLASMA_COLORS_LUA = CONFIG_DIR / "hypr" / "modules" / "plasma_colors.lua"

REPO_DIR = Path("/mnt/HDD1TB/Projects/hyprland-de")
REPO_HYPR_THEME_LUA = REPO_DIR / "config" / "hypr" / "modules" / "theme.lua"
REPO_II_CONFIG_JSON = REPO_DIR / "config" / "illogical-impulse" / "config.json"
REPO_BTOP_CONF = REPO_DIR / "config" / "btop" / "btop.conf"
REPO_KITTY_COLORS_CONF = REPO_DIR / "config" / "kitty" / "kitty-colors.conf"
REPO_HYPR_RETRO_COLORS_LUA = REPO_DIR / "config" / "hypr" / "modules" / "retro_colors.lua"
REPO_HYPR_PLASMA_COLORS_LUA = REPO_DIR / "config" / "hypr" / "modules" / "plasma_colors.lua"

WALLPAPERS_DIR = Path.home() / "Pictures" / "Wallpapers"

# Las skins y su aspecto salen de config/hypr/skins/<id>/skin.json (bwm_skins.py): para crear una
# skin no hay que tocar este archivo.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import bwm_skins  # noqa: E402
THEMES = bwm_skins.theme_table(WALLPAPERS_DIR)

def get_current_theme() -> str:
    """Reads current theme name from II config or Hyprland theme.lua."""
    if II_CONFIG_JSON.exists():
        try:
            with open(II_CONFIG_JSON, "r", encoding="utf-8") as f:
                data = json.load(f)
                theme = data.get("appearance", {}).get("bwmTheme")
                if theme in THEMES:
                    return theme
        except Exception:
            pass
    if HYPR_THEME_LUA.exists():
        try:
            with open(HYPR_THEME_LUA, "r", encoding="utf-8") as f:
                for line in f:
                    if "name =" in line:
                        t_name = line.split('"')[1]
                        if t_name in THEMES:
                            return t_name
        except Exception:
            pass
    return "default"

def profile_path(skin_id: str) -> Path:
    if not bwm_skins.valid_id(skin_id):
        raise ValueError(f"Id de skin no válido: {skin_id}")
    return II_CONFIG_JSON.with_name(f"config-{skin_id}.json")


def get_theme_wallpaper(theme_name: str) -> str:
    """Returns the persistent wallpaper for the given theme, falling back to theme default."""
    # 1. Comprobar archivo de caché específico del tema
    theme_cache = Path.home() / ".cache" / f"current_wallpaper_{theme_name}"
    if theme_cache.exists():
        try:
            with open(theme_cache, "r", encoding="utf-8") as f:
                wp = f.read().strip()
                if wp and os.path.exists(wp):
                    return wp
        except Exception:
            pass

    # 2. Comprobar perfil JSON del tema
    profile = profile_path(theme_name)

    if profile.exists():
        try:
            with open(profile, "r", encoding="utf-8") as f:
                data = json.load(f)
                wp = data.get("background", {}).get("wallpaperPath")
                if wp and os.path.exists(wp):
                    return wp
        except Exception:
            pass

    # 3. Fallback al fondo predeterminado del tema
    fallback = THEMES.get(theme_name, {}).get("wallpaper")
    if fallback and os.path.exists(fallback):
        return fallback

    return str(WALLPAPERS_DIR / "default.jpg")

def save_current_theme_config(theme_name: str):
    """Saves the current config.json state to the corresponding profile file, preserving wallpaper."""
    if not II_CONFIG_JSON.exists():
        return
    try:
        with open(II_CONFIG_JSON, "r", encoding="utf-8") as f:
            data = json.load(f)

        # Sincronizar wallpaper actual con el perfil del tema saliente
        cache_file = Path.home() / ".cache" / "current_wallpaper"
        current_wp = None
        if cache_file.exists():
            try:
                with open(cache_file, "r", encoding="utf-8") as cf:
                    current_wp = cf.read().strip()
            except Exception:
                pass
        if not current_wp:
            current_wp = data.get("background", {}).get("wallpaperPath")

        if current_wp and os.path.exists(current_wp):
            if "background" not in data:
                data["background"] = {}
            data["background"]["wallpaperPath"] = current_wp
            theme_cache = Path.home() / ".cache" / f"current_wallpaper_{theme_name}"
            try:
                with open(theme_cache, "w", encoding="utf-8") as tf:
                    tf.write(current_wp)
            except Exception:
                pass

        target = profile_path(theme_name)
        repo_target = REPO_II_CONFIG_JSON.with_name(target.name)

        with open(target, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

        if theme_name in bwm_skins.ORDER and repo_target.parent.exists() and repo_target.resolve() != target.resolve():
            try:
                with open(repo_target, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2, ensure_ascii=False)
            except Exception:
                pass
    except Exception as e:
        print(f"[Warning] Error guardando config para {theme_name}: {e}", file=sys.stderr)

# Secciones de config.json que son estéticas y por tanto propias de cada estilo
# (barra, fondo, apariencia, dock...). Todo lo demás (apps, audio, IA, idioma,
# notificaciones, servicios, hora...) se comparte entre Default, Retro y Plasma.
# El inicio automático y los atajos viven fuera de config.json y ya son comunes.
# Interfaz (vista general, OSD, bloqueo, ventanas, selector de fondos) se comparte desde 2026-10-28;
# el dock no: Retro usa el de Omarchy y las otras el de BWM, con apps ancladas distintas.
THEME_SPECIFIC_SECTIONS = {
    "appearance", "background", "bar", "dock", "panelFamily", "waffles",
}

# Claves de esas secciones que, aun así, son de todas las skins (docs/SKINS.md, «Qué se conserva
# entre skins»): cuántos workspaces hay, el tiempo (Ajustes → Servicios) y el logo de la barra.
SHARED_KEYS_IN_SKIN_SECTIONS = ("bar.workspaces.shown", "bar.weather", "bar.topLeftIcon")

def merge_shared_sections(target: dict, source: dict) -> dict:
    """Copies the non-aesthetic (shared) sections of `source` into `target`, plus the shared keys
    that live inside a skin's own sections."""
    for key, value in source.items():
        if key not in THEME_SPECIFIC_SECTIONS:
            target[key] = value
    for path in SHARED_KEYS_IN_SKIN_SECTIONS:
        *parents, leaf = path.split(".")
        src, dst = source, target
        for part in parents:
            src = src.get(part) if isinstance(src, dict) else None
            if not isinstance(dst.get(part), dict):
                dst[part] = {}
            dst = dst[part]
        if isinstance(src, dict) and leaf in src:
            dst[leaf] = src[leaf]
    return target

def user_config():
    """El módulo bwm-user-config (tu configuración en texto, que manda sobre la de BWM)."""
    import importlib.machinery
    import importlib.util
    loader = importlib.machinery.SourceFileLoader("bwm_user_config", str(Path(__file__).resolve().parent / "bwm-user-config"))
    spec = importlib.util.spec_from_loader("bwm_user_config", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def apply_user_options():
    """Aplica ~/.config/bwm/user/shell.jsonc a la config activa (Quickshell la recarga sola)."""
    import tempfile
    data = json.loads(II_CONFIG_JSON.read_text(encoding="utf-8"))
    user_config().apply_shell(data, get_current_theme())
    target = II_CONFIG_JSON.resolve()
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                     prefix=".bwm-config-", delete=False) as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        tmp = Path(f.name)
    os.replace(tmp, target)
    import bwm_settings_hooks
    bwm_settings_hooks.changed()


def installed_font_families():
    """Families known to fontconfig (lower case), or None if fc-list is unavailable."""
    try:
        out = subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True, timeout=10).stdout
    except Exception:
        return None
    return {name.strip().lower() for line in out.splitlines() for name in line.split(",") if name.strip()}


def replace_missing_fonts(fonts: dict, defaults: dict, installed=None):
    """A profile font that isn't installed falls back to the skin's own font: Qt would otherwise
    substitute any family (a monospace one here), and the skin would look like another one."""
    installed = installed_font_families() if installed is None else installed
    if not installed:
        return
    for key, family in list(fonts.items()):
        default = defaults.get(key)
        if family and default and family.lower() not in installed and default.lower() in installed:
            print(f"[Info] Fuente «{family}» no instalada: se usa «{default}» ({key})")
            fonts[key] = default


def load_theme_config(target_theme: str, cfg: dict):
    """
    Restores the isolated config for the target theme, ensuring settings
    between Default, Retro, and Plasma remain completely isolated and persistent.
    """
    profile = profile_path(target_theme)

    data = None
    if profile.exists():
        try:
            with open(profile, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = None

    if not data and target_theme in bwm_skins.ORDER and II_CONFIG_JSON.exists():
        try:
            with open(II_CONFIG_JSON, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = {}

    if not data:
        data = {}

    # Los ajustes no estéticos del tema saliente (config.json activo) se heredan
    if II_CONFIG_JSON.exists():
        try:
            with open(II_CONFIG_JSON, "r", encoding="utf-8") as f:
                merge_shared_sections(data, json.load(f))
        except Exception as e:
            print(f"[Warning] No se pudieron compartir ajustes entre estilos: {e}", file=sys.stderr)

    # Update theme tokens
    if "appearance" not in data:
        data["appearance"] = {}
    data["appearance"]["bwmTheme"] = target_theme

    # Preserve user fonts in profile if already present, otherwise apply defaults
    if "fonts" not in data["appearance"] or not data["appearance"]["fonts"]:
        data["appearance"]["fonts"] = {}
        for font_key, font_val in cfg["fonts"].items():
            data["appearance"]["fonts"][font_key] = font_val
    replace_missing_fonts(data["appearance"]["fonts"], cfg["fonts"])

    if "bar" not in data:
        data["bar"] = {}
    data["bar"]["cornerStyle"] = cfg["bar_corner_style"]
    data["bar"]["bottom"] = cfg.get("bar_bottom", False)
    data["bar"]["height"] = cfg.get("bar_height", 44 if target_theme == "plasma" else (24 if target_theme == "retro" else 40))

    if "workspaces" not in data["bar"]:
        data["bar"]["workspaces"] = {}
    data["bar"]["workspaces"]["showAppIcons"] = cfg["show_app_icons"]
    data["bar"]["workspaces"]["alwaysShowNumbers"] = cfg.get("always_show_numbers", True)

    # Restaurar el wallpaper persistente del tema objetivo
    wp = get_theme_wallpaper(target_theme)
    if "background" not in data:
        data["background"] = {}
    data["background"]["wallpaperPath"] = wp

    # Tus opciones en texto (~/.config/bwm/user/shell.jsonc, bwm-user-config) mandan sobre lo de la skin
    try:
        user_config().apply_shell(data, target_theme)
    except Exception as e:
        print(f"[Warning] Tus opciones (shell.jsonc) no se pudieron aplicar: {e}", file=sys.stderr)

    # Guardar en config.json activo y en el perfil
    # Ambas rutas suelen apuntar al mismo archivo. Publicar una sola vez y completo para
    # que FileView no lea un JSON a medio escribir ni reconstruya dos veces los paneles.
    for target in {p.resolve() for p in (II_CONFIG_JSON, REPO_II_CONFIG_JSON)}:
        if target.parent.exists():
            try:
                import tempfile
                with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                                 prefix=".bwm-config-", delete=False) as f:
                    json.dump(data, f, indent=2, ensure_ascii=False)
                    tmp = Path(f.name)
                os.replace(tmp, target)
            except Exception as e:
                print(f"[Warning] No se pudo escribir en {target}: {e}", file=sys.stderr)

    try:
        with open(profile, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception:
        pass

def update_hypr_theme_lua(theme_name: str, cfg: dict):
    """Writes config/hypr/modules/theme.lua."""
    gaps_out_val = cfg["gaps_out"]
    if isinstance(gaps_out_val, dict):
        gaps_out_str = f"{{ top = {gaps_out_val.get('top', 5)}, right = {gaps_out_val.get('right', 5)}, bottom = {gaps_out_val.get('bottom', 5)}, left = {gaps_out_val.get('left', 5)} }}"
    elif isinstance(gaps_out_val, str) and "{" in gaps_out_val:
        gaps_out_str = gaps_out_val
    else:
        gaps_out_str = str(gaps_out_val)

    content = f"""-- =============================================================================
-- Better Window Manager (BWM) - Configuración del Tema Activo
-- Archivo gestionado automáticamente por bwm-theme-manager.py
-- =============================================================================

local theme = {{
    name = "{theme_name}",
    rounding = {cfg['rounding']},
    rounding_power = {cfg['rounding_power']},
    border_size = {cfg['border_size']},
    gaps_in = {cfg['gaps_in']},
    gaps_out = {gaps_out_str},
    -- Ventanas: "tiling" (mosaico) o "traditional" (WM tradicional, todas flotantes con barra de
    -- título). Sale de config/hypr/skins/{theme_name}/skin.json → "windows"
    windows = "{cfg['windows']}",
}}

return theme
"""
    for target in [HYPR_THEME_LUA, REPO_HYPR_THEME_LUA]:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "w", encoding="utf-8") as f:
                f.write(content)
        except Exception as e:
            print(f"[Warning] No se pudo escribir en {target}: {e}", file=sys.stderr)

def update_btop_conf(theme_name: str, cfg: dict):
    """Updates rounded_corners in btop.conf."""
    rounded_str = "True" if cfg["btop_rounded"] else "False"
    for target in [BTOP_CONF, REPO_BTOP_CONF]:
        if not target.exists():
            continue
        try:
            with open(target, "r", encoding="utf-8") as f:
                lines = f.readlines()
            new_lines = []
            found = False
            for line in lines:
                if line.strip().startswith("rounded_corners"):
                    new_lines.append(f"rounded_corners = {rounded_str}\n")
                    found = True
                else:
                    new_lines.append(line)
            if not found:
                new_lines.append(f"rounded_corners = {rounded_str}\n")
            with open(target, "w", encoding="utf-8") as f:
                f.writelines(new_lines)
        except Exception as e:
            print(f"[Warning] Error actualizando {target}: {e}", file=sys.stderr)

def extract_vivid_palette(img_path: str):
    """Extracts a vivid, high-saturation palette from a wallpaper for Retro mode."""
    if not os.path.exists(img_path):
        return None
    try:
        from PIL import Image
        img = Image.open(img_path).convert("RGB").resize((120, 120))
        colors = img.getcolors(15000)
        
        bins = defaultdict(lambda: {"weight": 0.0, "count": 0, "samples": []})
        
        for count, (r, g, b) in colors:
            h, l, s = colorsys.rgb_to_hls(r/255.0, g/255.0, b/255.0)
            
            if l < 0.18 and s < 0.25:
                continue
            if l < 0.06:
                continue
            if l > 0.85 and s < 0.16:
                continue
            if l > 0.96:
                continue
            if s < 0.10:
                continue
                
            l_factor = 1.0 - 0.45 * (abs(l - 0.52) ** 1.3)
            w = count * (s ** 0.65) * l_factor
            
            b_idx = int(h * 36) % 36
            bins[b_idx]["weight"] += w
            bins[b_idx]["count"] += count
            bins[b_idx]["samples"].append((w, (r, g, b), h, l, s))

        if not bins:
            h, l, s = 0.58, 0.5, 0.8
            accent = "#38bdf8"
        else:
            smoothed_bins = {}
            for i in range(36):
                prev_i = (i - 1) % 36
                next_i = (i + 1) % 36
                sw = bins[i]["weight"] * 1.6 + bins[prev_i]["weight"] * 0.7 + bins[next_i]["weight"] * 0.7
                smoothed_bins[i] = sw
                
            best_bin = max(smoothed_bins.keys(), key=lambda k: smoothed_bins[k])
            
            candidate_samples = bins[best_bin]["samples"] + bins[(best_bin - 1) % 36]["samples"] + bins[(best_bin + 1) % 36]["samples"]
            if not candidate_samples:
                candidate_samples = bins[best_bin]["samples"]
                
            candidate_samples.sort(key=lambda x: x[0], reverse=True)
            top_sample = candidate_samples[0]
            r, g, b = top_sample[1]
            h, l, s = top_sample[2], top_sample[3], top_sample[4]

            s_vivid = min(1.0, max(0.85, s * 1.6))
            l_vivid = min(0.62, max(0.48, l))
            r_v, g_v, b_v = colorsys.hls_to_rgb(h, l_vivid, s_vivid)
            accent = f"#{int(r_v*255):02x}{int(g_v*255):02x}{int(b_v*255):02x}"
        
        h_sec = (h + 0.12) % 1.0
        r_sec, g_sec, b_sec = colorsys.hls_to_rgb(h_sec, min(0.68, max(0.50, l)), s_vivid)
        secondary = f"#{int(r_sec*255):02x}{int(g_sec*255):02x}{int(b_sec*255):02x}"
        
        r_bg, g_bg, b_bg = colorsys.hls_to_rgb(h, 0.05, 0.25)
        bg = f"#{int(r_bg*255):02x}{int(g_bg*255):02x}{int(b_bg*255):02x}"
        
        hues = [0.0, 0.33, 0.14, 0.58, 0.83, 0.50]
        term = [bg]
        for hu in hues:
            cr, cg, cb = colorsys.hls_to_rgb(hu, 0.60, 0.90)
            term.append(f"#{int(cr*255):02x}{int(cg*255):02x}{int(cb*255):02x}")
        term.append("#f8fafc")
        term.append("#475569")
        for hu in hues:
            cr, cg, cb = colorsys.hls_to_rgb(hu, 0.70, 0.95)
            term.append(f"#{int(cr*255):02x}{int(cg*255):02x}{int(cb*255):02x}")
        term.append("#ffffff")
        
        return {
            "accent": accent,
            "secondary": secondary,
            "bg": bg,
            "fg": "#f8fafc",
            "border": accent,
            "colors": term
        }
    except Exception as e:
        print(f"[Warning] Error extrayendo paleta viva: {e}", file=sys.stderr)
        return None

def apply_retro_kitty_colors(palette: dict):
    """Writes Kitty terminal colors config from extracted palette."""
    cols = palette["colors"]
    content = f"""# Omarchy Vibrant Colors for Kitty (Synced with Wallpaper)
background {palette['bg']}
foreground {palette['fg']}
selection_background {palette['colors'][8]}
selection_foreground #ffffff
cursor {palette['accent']}
cursor_text_color {palette['bg']}
url_color {palette['accent']}

# Tabs
active_tab_background {palette['accent']}
active_tab_foreground {palette['bg']}
inactive_tab_background {palette['colors'][0]}
inactive_tab_foreground {palette['fg']}

# Normal colors
color0  {cols[0]}
color1  {cols[1]}
color2  {cols[2]}
color3  {cols[3]}
color4  {cols[4]}
color5  {cols[5]}
color6  {cols[6]}
color7  {cols[7]}

# Bright colors
color8  {cols[8]}
color9  {cols[9]}
color10 {cols[10]}
color11 {cols[11]}
color12 {cols[12]}
color13 {cols[13]}
color14 {cols[14]}
color15 {cols[15]}

# Window borders
active_border_color {palette['border']}
inactive_border_color {cols[8]}
"""
    for target in [KITTY_COLORS_CONF, REPO_KITTY_COLORS_CONF]:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "w", encoding="utf-8") as f:
                f.write(content)
        except Exception as e:
            print(f"[Warning] No se pudo escribir en {target}: {e}", file=sys.stderr)

    try:
        subprocess.run([str(Path(__file__).resolve().parent / "kitty-recolor.sh")], check=False)
    except Exception:
        pass

PLASMA_SCRIPTS = CONFIG_DIR / "hypr" / "skins" / "plasma" / "scripts"


def _plasma_palette():
    """The Plasma colour scheme in use (kdeglobals), read by the skin's own module."""
    sys.path.insert(0, str(PLASMA_SCRIPTS))
    import plasma_palette
    return plasma_palette, plasma_palette.load()


def apply_plasma_colors():
    """
    Breeze follows the active Plasma colour scheme (~/.config/kdeglobals, set with
    skins/plasma/scripts/plasma-theme.py, Plasma's KCMs or a global theme): kitty, Hyprland, rofi
    and every app themed by the matugen templates. Independent of wallpaper changes.
    """
    plasma_palette, scheme = _plasma_palette()

    # 1. Kitty: Konsole's Breeze ANSI colours on the scheme's View background
    for target in [KITTY_COLORS_CONF, REPO_KITTY_COLORS_CONF]:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(plasma_palette.kitty(scheme), encoding="utf-8")
        except Exception as e:
            print(f"[Warning] No se pudo escribir en {target}: {e}", file=sys.stderr)
    try:
        subprocess.run([str(Path(__file__).resolve().parent / "kitty-recolor.sh")], check=False)
    except Exception:
        pass

    # 2. Hyprland plasma_colors.lua
    for target in [HYPR_PLASMA_COLORS_LUA, REPO_HYPR_PLASMA_COLORS_LUA]:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(plasma_palette.hypr_lua(scheme), encoding="utf-8")
        except Exception as e:
            print(f"[Warning] Error guardando {target}: {e}", file=sys.stderr)

    # 3. Rofi plasma-colors.rasi
    for target in [CONFIG_DIR / "rofi" / "plasma-colors.rasi", REPO_DIR / "config" / "rofi" / "plasma-colors.rasi"]:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(plasma_palette.rofi(scheme), encoding="utf-8")
        except Exception as e:
            print(f"[Warning] Error guardando {target}: {e}", file=sys.stderr)

    # 4. Every other app themed by matugen (GTK, Vesktop, Spotify, Firefox, swaync, btop,
    #    rofi pickers, Quickshell, Steam, Stremio, Omacalc) with the scheme's Material 3 roles
    apply_plasma_app_themes(plasma_palette.m3(scheme), scheme.dark)

# matugen templates handled elsewhere in the Plasma skin: Hyprland reads plasma_colors.lua
# and kitty gets the real Breeze/Konsole terminal palette from apply_plasma_colors()
PLASMA_SKIPPED_TEMPLATES = {"hyprland_colors", "kitty", "firefox"}

# Stateless GTK 3 windows reopened when the GTK palette changes (see apply_plasma_app_themes)
# GTK 4 windows that lose nothing on restart (GTK 3 recolours live: gtk-theme.py)
GTK_RELAUNCH_APPS = ("pavucontrol",)

def apply_plasma_app_themes(m3: dict | None = None, dark: bool = True):
    """Renders the matugen templates with the Plasma colour scheme's palette (no wallpaper colours)
    and sets GTK light/dark like the scheme, so GTK, Qt and the themed apps look the same in Plasm."""
    if m3 is None:
        plasma_palette, scheme = _plasma_palette()
        m3, dark = plasma_palette.m3(scheme), scheme.dark
    import re
    import tomllib

    matugen_cfg = CONFIG_DIR / "matugen" / "config.toml"
    try:
        with open(matugen_cfg, "rb") as f:
            templates = tomllib.load(f).get("templates", {})
    except Exception as e:
        print(f"[Warning] No se pudo leer {matugen_cfg}: {e}", file=sys.stderr)
        return

    wallpaper = ""
    try:
        wallpaper = (Path.home() / ".cache" / "current_wallpaper").read_text(encoding="utf-8").strip()
        # Un fondo de vídeo: las plantillas reciben su primer fotograma
        wallpaper = subprocess.run([str(CONFIG_DIR / "hypr" / "scripts" / "bwm-video-wallpaper"), "still", wallpaper],
                                   capture_output=True, text=True, timeout=30).stdout.strip() or wallpaper
    except Exception:
        pass

    def fill(match):
        expr = match.group(1).strip()
        if expr == "image":
            return wallpaper
        m = re.fullmatch(r"colors\.([a-z_]+)\.(?:default|dark|light)\.(hex|hex_stripped)", expr)
        if not m or m.group(1) not in m3:
            return match.group(0)
        value = m3[m.group(1)]
        return value.lstrip("#") if m.group(2) == "hex_stripped" else value

    hooks = []
    changed = set()
    for name, tpl in templates.items():
        if name in PLASMA_SKIPPED_TEMPLATES:
            continue
        src = Path(os.path.expanduser(tpl.get("input_path", "")))
        dst = Path(os.path.expanduser(tpl.get("output_path", "")))
        if not src.is_file() or not tpl.get("output_path"):
            continue
        try:
            rendered = re.sub(r"\{\{([^}]*)\}\}", fill, src.read_text(encoding="utf-8"))
            if name.startswith("vesktop"):
                import bwm_discord
                rendered = bwm_discord.adapt_for_skin(rendered, "plasma")
                if bwm_discord.write_theme(rendered):
                    changed.add(name)
                # Keep staged copy updated too so external syncs match Breeze
                if not (dst.is_file() and dst.read_text(encoding="utf-8") == rendered):
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_text(rendered, encoding="utf-8")
                continue
            # The palette is static: skip unchanged files so their reload hooks (Spotify
            # refresh, Nautilus reload...) don't run on every wallpaper change
            if dst.is_file() and dst.read_text(encoding="utf-8") == rendered:
                if name == "stremio" and tpl.get("post_hook"):
                    hooks.append(tpl["post_hook"])
                elif name == "spicetify":
                    import bwm_spotify
                    if not bwm_spotify.user_css_matches_skin("plasma") or not bwm_spotify._config_ready() or not bwm_spotify._xpui_has_theme_js():
                        hooks.append("~/.config/hypr/scripts/reload-spotify.sh --skin plasma --force")
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(rendered, encoding="utf-8")
            changed.add(name)
        except Exception as e:
            print(f"[Warning] Error aplicando Plasm a {dst}: {e}", file=sys.stderr)
            continue
        if tpl.get("post_hook"):
            if name == "spicetify":
                hooks.append("~/.config/hypr/scripts/reload-spotify.sh --skin plasma")
            else:
                hooks.append(tpl["post_hook"])

    # Light or dark like the scheme: GTK 3 through BWM's live-reloading theme (gtk-theme.py),
    # libadwaita and Qt through color-scheme (the portal)
    mode = "dark" if dark else "light"
    subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "gtk-theme.py"), "set", mode], check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["gsettings", "set", "org.gnome.desktop.interface", "color-scheme", f"prefer-{mode}"],
                   check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # GTK 4 only reads ~/.config/gtk-4.0/gtk.css at startup: reopen the stateless windows
    import bwm_transition
    if "gtk4" in changed and not bwm_transition.switching():
        for app in GTK_RELAUNCH_APPS:
            # pgrep -x only sees 15 characters of the name (nm-connection-editor)
            if subprocess.run(["pgrep", "-f", f"(^|/){app}( |$)"], stdout=subprocess.DEVNULL).returncode == 0:
                subprocess.run(["pkill", "-f", f"(^|/){app}( |$)"], check=False)
                subprocess.Popen(["sh", "-c", f"sleep 0.5; exec {app}"], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)

    # Same reload hooks matugen would run (Quickshell theme, Spotify, Nautilus, swaync...)
    for hook in hooks:
        subprocess.Popen(["sh", "-c", hook], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)

def apply_retro_wallpaper_colors(wallpaper_path: str = None):
    """Applies Retro palette according to active mode (dynamic vs static Omarchy themes)."""
    import bwm_omarchy
    mode, theme_name = bwm_omarchy.get_retro_mode()
    if mode == "static" and theme_name and theme_name != "dynamic":
        # Keep the curated static palette, update wallpaper if specified
        bwm_omarchy.apply_retro_static_theme(theme_name, set_wallpaper=False)
        return
    bwm_omarchy.apply_retro_dynamic_theme(wallpaper_path or "")

def sync_floating_windows(skin: str, previous_skin=None, original_clients=None):
    """
    Pasa las ventanas abiertas a la gestión de la skin destino ("windows" de su skin.json):
    - tradicional ("windows": "traditional", KDE Plasma): todas flotan en su mismo sitio
      (bwm_windows.float_in_place);
      en Plasma además se activan las barras de título de hyprbars.
    - mosaico ("tiling"): al venir de una skin tradicional vuelven todas al mosaico salvo las que
      flotaban la última vez en el mosaico (Alt+Q…) y siguen siendo la misma ventana: ésas vuelven
      a flotar donde estaban y con su apilado. Los workspaces flotantes del modo de Retro
      (Omarchy) conservan sus ventanas flotando.
    """
    import bwm_windows
    to_traditional = bwm_windows.is_traditional(skin)
    try:
        res = subprocess.run(["hyprctl", "clients", "-j"], capture_output=True, text=True, timeout=2)
        clients = json.loads(res.stdout)
        live_clients = {(c["address"], c.get("pid")): c for c in clients}
        if original_clients is not None:
            clients = [c for c in original_clients if (c["address"], c.get("pid")) in live_clients]
    except Exception as e:
        print(f"[Warning] Error consultando clientes de Hyprland: {e}", file=sys.stderr)
        return

    if skin == "plasma":
        plist = subprocess.run(["hyprctl", "plugin", "list"], capture_output=True, text=True, check=False)
        if "Plugin breezebars" not in plist.stdout:
            print("[BWM] Falta el plugin breezebars en esta sesión: las ventanas SSD no tendrán barra. Se carga al iniciar sesión, también desde Retro/default; no se cargará en caliente.", file=sys.stderr)
        subprocess.run(["hyprctl", "keyword", "plugin:breezebars:enabled", "true"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        # DO NOT unload plugins dynamically at runtime to prevent compositor segfaults
        subprocess.run(["hyprctl", "keyword", "plugin:breezebars:enabled", "false"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Cambiar colores dentro de la misma familia no reorganiza ninguna ventana.
    if previous_skin is not None and bwm_windows.is_traditional(previous_skin) == to_traditional:
        return

    lua_cmds = []
    # Las que flotaban la última vez en la skin de mosaico (Alt+Q…) vuelven a flotar donde estaban
    keep_floating = set() if to_traditional else bwm_windows.tiling_float_ids(clients)
    stacked_clients = list(clients)  # orden de Hyprland: de abajo arriba
    to_tile = {}
    # Sin plan (ventanas ya en mosaico, otro layout…), cada workspace se rehace de izquierda a
    # derecha y de arriba abajo: el orden en que se colocaron, así quedan cerca de donde estaban
    clients = sorted(clients, key=lambda c: (c.get("workspace", {}).get("id", 0), *c.get("at", [0, 0])))
    for client in clients:
        addr = client.get("address")
        cls = client.get("class", "")
        is_floating = client.get("floating", False)
        if (not addr or not client.get("mapped", True) or client.get("fullscreen", 0) or client.get("pinned")
                or client.get("workspace", {}).get("id", 0) <= 0):
            continue

        if to_traditional:
            continue  # bwm_windows.float_in_place, abajo
        else:
            # Al salir de una skin tradicional: quitar su estado (encaje/maximizado) y volver al mosaico
            for tag in bwm_windows.skin_state_tags(client):
                lua_cmds.append(f'do local win = hl.get_window("address:{addr}"); if win and win.pid == {int(client.get("pid") or 0)} then hl.dispatch(hl.dsp.window.tag({{ tag = {json.dumps("-" + tag)}, window = win }})) end end')
            live = live_clients.get((addr, client.get("pid")), {})
            # Workspace en modo flotante de Retro (Omarchy): sus ventanas siguen flotando
            if any(str(t).rstrip("*").startswith(("omarchy-floating-workspace", "omarchy-mode-floated"))
                   for t in live.get("tags", [])):
                continue
            if (addr, client.get("pid")) in keep_floating:
                continue  # bwm_windows.restore_tiling_floats, abajo
            if is_floating or live.get("floating"):
                to_tile[(addr, client.get("pid"))] = f'do local win = hl.get_window("address:{addr}"); if win and win.pid == {int(client.get("pid") or 0)} then hl.dispatch(hl.dsp.window.float({{ action = "disable", window = win }})) end end'

    planned, planned_ids = [], set()
    if to_tile and not to_traditional and bwm_windows.is_traditional(previous_skin or ""):
        # De un escritorio tradicional al mosaico: cada ventana al hueco de su posición, con el
        # tamaño de lo que se veía de ella (bwm_tile_plan)
        try:
            import bwm_tile_plan
            options = {}
            for key in ("use_active_for_splits", "smart_split", "split_bias", "precise_mouse_move",
                        "force_split", "default_split_ratio", "split_width_multiplier", "preserve_split"):
                value = json.loads(subprocess.run(["hyprctl", "getoption", f"dwindle:{key}", "-j"],
                                                  capture_output=True, text=True, timeout=2).stdout)
                options[key] = value.get("bool", value.get("int", value.get("float")))
            preserve = bool(options.pop("preserve_split"))
            planned, planned_ids = bwm_tile_plan.plan_workspaces(
                stacked_clients, set(to_tile), bwm_windows.hypr_json("monitors") or [], preserve,
                float(options.get("split_width_multiplier") or 1.0))
        except Exception as error:
            print(f"[Warning] No se pudo planificar el mosaico: {error}", file=sys.stderr)
            planned, planned_ids = [], set()
    lua_cmds += [cmd for key, cmd in to_tile.items() if key not in planned_ids]

    if lua_cmds:
        full_lua = "(function() " + " ".join(lua_cmds) + " return hl.dsp.no_op() end)()"
        # Mientras se rehace el mosaico, cada ventana se añade a la derecha/abajo de la anterior
        # (no según el ratón), para que el orden izquierda→derecha se conserve
        split = None
        if not to_traditional:
            out = subprocess.run(["hyprctl", "getoption", "dwindle:force_split", "-j"], capture_output=True, text=True).stdout
            try:
                split = json.loads(out).get("int", 0)
            except ValueError:
                split = 0
            subprocess.run(["hyprctl", "keyword", "dwindle:force_split", "2"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["hyprctl", "dispatch", full_lua], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if split is not None:
            subprocess.run(["hyprctl", "keyword", "dwindle:force_split", str(split)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    if planned:
        import bwm_tile_plan
        subprocess.run(["hyprctl", "dispatch", bwm_tile_plan.lua_build(planned, options, preserve)],
                       check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    if keep_floating:
        bwm_windows.restore_tiling_floats([c for c in clients if (c.get("address"), c.get("pid")) in keep_floating])

    if to_traditional:
        # Las ventanas en mosaico flotan en el mismo sitio (con su barra de título y un margen
        # sutil con los bordes). La geometría procede de la captura anterior a la recarga de reglas,
        # no de la geometría flotante por defecto que el compositor pudiera haber aplicado.
        bwm_windows.float_in_place(skin, clients)

def shows_minimized(skin: str) -> bool:
    """¿Tiene la skin algo visible que devuelva las ventanas minimizadas?

    Plasm: la barra de tareas del panel. default: el dock de end-4, si está activado en su perfil.
    Retro: el dock de Omarchy sólo aparece en workspaces flotantes, así que una minimizada de un
    workspace en mosaico quedaría sin salida; no cuenta.
    """
    if skin == "plasma" or bwm_skins.is_traditional(skin):
        return True
    if skin == "retro":
        return False
    cfg_path = skin_config_path(skin) if skin != "default" else CONFIG_DEFAULT_JSON
    try:
        with open(cfg_path, "r", encoding="utf-8") as f:
            return bool(json.load(f).get("dock", {}).get("enable"))
    except Exception:
        return False

def apply_theme(theme_name: str, restart_shell: bool = False):
    """Applies theme across all subsystems, with complete isolation."""
    if theme_name not in THEMES:
        print(f"Error: Estilo '{theme_name}' no reconocido. Opciones: {list(THEMES.keys())}", file=sys.stderr)
        sys.exit(1)

    import fcntl
    import signal
    import time

    lock_fd = open("/tmp/bwm-theme-manager.lock", "w")
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock_fd.close()
        return

    import bwm_transition
    from concurrent.futures import ThreadPoolExecutor

    with lock_fd, bwm_transition.skin_change():
        profile_on = os.environ.get("BWM_PROFILE") == "1"
        t_start = time.monotonic()
        t_last = t_start

        def _mark(label: str) -> None:
            nonlocal t_last
            if profile_on:
                now = time.monotonic()
                print(f"[BWM_PROFILE] {label:32s}: +{(now - t_last)*1000:6.1f} ms (total {(now - t_start)*1000:6.1f} ms)", file=sys.stderr)
                t_last = now

        curr_theme = get_current_theme()
        cfg = THEMES[theme_name]
        import bwm_settings_hooks
        if not bwm_settings_hooks.skin_changed('before', curr_theme, theme_name):
            bwm_settings_hooks.skin_changed('after', curr_theme, curr_theme)
            raise RuntimeError('No se confirmó el hook de salida; no se han cambiado los perfiles de skin')
        print(f"Aplicando estilo: {cfg['title']}...")
        import bwm_windows
        import bwm_session  # demonios como hijos de Hyprland, no de quien llama al gestor
        focus = bwm_windows.snapshot_focus()
        # Las minimizadas viven en special:minimized en todas las skins. Si la skin destino no
        # tiene nada visible que las devuelva (Plasm: el panel; default: su dock si está activo),
        # vuelven a su workspace de origen antes de capturar las ventanas, para que la skin las
        # coloque (mosaico o flotante) como a las demás. Sin foco ni cambios de workspace.
        if theme_name != curr_theme and not shows_minimized(theme_name):
            subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "toggle-minimize.py"), "release-all"],
                           check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        original_clients = bwm_windows.hypr_json("clients")  # antes de que las reglas cambien floating/geometría
        if bwm_windows.is_traditional(curr_theme) and not bwm_windows.is_traditional(theme_name):
            bwm_windows.remember_traditional(curr_theme, original_clients)
        elif not bwm_windows.is_traditional(curr_theme) and bwm_windows.is_traditional(theme_name):
            bwm_windows.remember_tiling(original_clients)
        _mark("snapshot")

        # Determinar desde el principio si Plasm usará el anfitrión nativo y si Quickshell
        # debe reiniciarse (sólo cuando posee org.freedesktop.Notifications y el nuevo dueño
        # es externo: swaync o bwm-plasma-host).
        plasma_native_host = False
        if cfg.get("is_plasma"):
            try:
                override = os.environ.get("BWM_PLASMA_NATIVE_HOST")
                if override is not None:
                    native_enabled = override == "1"
                else:
                    saved_profile = profile_path(theme_name)
                    source = saved_profile if saved_profile.is_file() else II_CONFIG_JSON
                    native_enabled = bool(json.loads(source.read_text(encoding="utf-8")).get("bar", {}).get("plasma", {}).get("nativeHost", True))
                host_bin = Path.home() / ".local" / "share" / "bwm" / "bin" / "bwm-plasma-host"
                plasma_native_host = bool(native_enabled and host_bin.is_file() and os.access(host_bin, os.X_OK))
            except Exception:
                plasma_native_host = False

        external_notif_owner = (bwm_skins.notifications(theme_name) == "swaync" and bool(shutil.which("swaync"))) or plasma_native_host

        def _quickshell_owns_notifications() -> bool:
            try:
                out = subprocess.run(
                    ["busctl", "--user", "--auto-start=no", "call",
                     "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                     "GetConnectionUnixProcessID", "s", "org.freedesktop.Notifications"],
                    capture_output=True, text=True, timeout=1.5, check=False,
                )
                if out.returncode != 0:
                    return False
                parts = out.stdout.strip().split()
                if len(parts) != 2 or parts[0] != "u":
                    return False
                owner_pid = int(parts[1])
                return any(inst["pid"] == owner_pid for inst in bwm_session.shell_instances())
            except (OSError, ValueError, subprocess.SubprocessError):
                return False

        need_shell_restart = restart_shell or (external_notif_owner and _quickshell_owns_notifications())

        # Antes de modificar config.json:
        # - Si toca reiniciar Quickshell (p. ej. al salir de Retro hacia default/plasma), matarlo
        #   YA en paralelo para que nunca monte la barra nueva antes de morir ni sume espera al final.
        # - Si NO toca reiniciar, ocultar los paneles actuales con bwmSkin.prepare() para que la
        #   nueva barra aparezca UNA sola vez al final, ya con colores y estado listos.
        shell_pool = ThreadPoolExecutor(max_workers=4)
        shell_stop_future = None
        retro_restore_future = None
        plasma_stop_future = None
        prepared_shell = False

        # Al entrar en Plasm desde otra skin con anfitrión nativo, pre-pintar el wallpaper real
        # de Plasm en swww desde t=0 (si swww-daemon ya corre) para eliminar cualquier flash negro
        # mientras bwm-plasma-host arranca.
        if plasma_native_host and curr_theme != "plasma":
            try:
                plasma_wp_still = ""
                wp_state = Path(os.environ.get("XDG_STATE_HOME", str(Path.home() / ".local/state"))) / "bwm/plasma-wallpaper.json"
                if wp_state.is_file():
                    screens = json.loads(wp_state.read_text(encoding="utf-8")).get("screens") or []
                    chosen = next((s for s in screens if s.get("primary")), screens[0] if screens else None)
                    if chosen and chosen.get("still") and Path(chosen["still"]).is_file():
                        plasma_wp_still = chosen["still"]
                if not plasma_wp_still:
                    cand = get_theme_wallpaper("plasma")
                    if cand and Path(cand).is_file():
                        plasma_wp_still = cand
                wall_bin = shutil.which("swww") or shutil.which("awww")
                if plasma_wp_still and wall_bin and subprocess.run(["pgrep", "-x", Path(wall_bin).name + "-daemon"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
                    subprocess.Popen(
                        [wall_bin, "img", plasma_wp_still, "--transition-type", "none"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
                    )
            except Exception:
                pass

        def _stop_shell_instances() -> None:
            running = bwm_session.shell_instances()
            for instance in running:
                try:
                    os.kill(instance["pid"], signal.SIGTERM)
                except ProcessLookupError:
                    pass
            for _ in range(100):
                if not any(Path(f"/proc/{i['pid']}").exists() for i in running):
                    return
                time.sleep(0.02)
            raise RuntimeError("El shell anterior sigue activo; no se inicia una segunda instancia")

        if need_shell_restart:
            shell_stop_future = shell_pool.submit(_stop_shell_instances)
        else:
            if plasma_native_host:
                # En Plasm nativo no llamamos bwmSkin.prepare() antes de arrancar el host:
                # al cambiar config.json, IllogicalImpulseFamily desmonta la barra/fondo viejos
                # revelando el wallpaper de Plasm ya pintado en swww y carga los overlays de
                # Plasma en paralelo con bwm-plasma-host (evitando pantalla negra y +600 ms al final).
                try:
                    subprocess.run(
                        ["quickshell", "-c", "ii", "ipc", "call", "bwmNotifications", "setNativeHost", "true"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1.5, check=False,
                    )
                except Exception:
                    pass
            else:
                try:
                    prepared_shell = subprocess.run(
                        ["quickshell", "-c", "ii", "ipc", "call", "bwmSkin", "prepare"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1.5, check=False,
                    ).returncode == 0
                except Exception:
                    prepared_shell = False
        _mark("shell-prepare")

        # El puente se detiene y retira sus exportaciones antes de guardar kdeglobals y de
        # que otra skin escriba el suyo. Sólo restaura claves que siguen teniendo su valor.
        kde_bridge = [sys.executable, str(PLASMA_SCRIPTS / "kde-config-bridge.py")]
        retro_notif = [sys.executable, str(CONFIG_DIR / "hypr" / "skins" / "retro" / "scripts" / "omarchy-notifications.py")]
        leaving_plasma = curr_theme == "plasma" and not cfg.get("is_plasma")
        leaving_retro = curr_theme == "retro" and not cfg.get("is_retro")
        if leaving_plasma:
            subprocess.run(kde_bridge + ["leave-skin"], check=True)

        # 1. Guardar la configuración del tema actual antes de cambiar
        save_current_theme_config(curr_theme)

        # kdeglobals es de Plasma en Plasm (esquema, iconos, fuentes de KDE) y de BWM en las demás
        # skins (bwm_icons.write_kdeglobals): se guarda al salir de Plasm y se devuelve al entrar
        plasma_theme = [sys.executable, str(PLASMA_SCRIPTS / "plasma-theme.py")]
        if leaving_plasma:
            subprocess.run(plasma_theme + ["save"], check=False)

        # Al salir de Retro: detener el host ligero de notificaciones en paralelo desde el principio
        # (libera org.freedesktop.Notifications sin reiniciar Quickshell) y restaurar apps.
        retro_notif_stop_future = None
        if leaving_retro:
            retro_notif_stop_future = shell_pool.submit(
                lambda: subprocess.run(retro_notif + ["stop"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            )
            def _restore_retro():
                try:
                    import bwm_omarchy
                    bwm_omarchy.restore_non_retro()
                except Exception as e:
                    print(f"[Warning] No se pudo restaurar el tema de apps de Retro: {e}", file=sys.stderr)
            retro_restore_future = shell_pool.submit(_restore_retro)

        # 2. Cargar el perfil de configuración aislado del tema seleccionado
        load_theme_config(theme_name, cfg)

        # Sólo al entrar desde otra skin: estando ya en Plasm (reinicio de mantenimiento, volver a
        # elegirla) el kdeglobals actual es el bueno y la copia guardada al salir sería vieja.
        if cfg.get("is_plasma") and curr_theme != "plasma":
            subprocess.run(plasma_theme + ["restore"], check=False)

        # 3. Actualizar configuraciones de Hyprland y btop
        if retro_restore_future is not None:
            retro_restore_future.result()
            retro_restore_future = None
        update_hypr_theme_lua(theme_name, cfg)
        update_btop_conf(theme_name, cfg)
        if cfg.get("is_plasma"):
            subprocess.run(kde_bridge + ["enter", "--skip-palette"], check=True)
        _mark("config-and-bridge")

        # Preparar cachés de wallpaper
        wp = get_theme_wallpaper(theme_name)
        set_wp_script = CONFIG_DIR / "hypr" / "scripts" / "set-wallpaper.sh"
        try:
            with open(Path.home() / ".cache" / "current_wallpaper", "w", encoding="utf-8") as f:
                f.write(wp)
            with open(Path.home() / ".cache" / f"current_wallpaper_{theme_name}", "w", encoding="utf-8") as f:
                f.write(wp)
        except Exception:
            pass

        if bwm_skins.notifications(theme_name) == "shell":
            try:
                subprocess.run(["pkill", "-x", "swaync"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass

        # Esperar a que termine la salida de Quickshell (si hacía falta) antes de arrancar el nuevo
        # dueño externo de notificaciones (bwm-plasma-host o swaync).
        if shell_stop_future is not None:
            shell_stop_future.result()
            shell_stop_future = None

        # Si el destino es default (swaync) y Quickshell se va a reiniciar (p. ej. saliendo de
        # Retro), arrancar swaync + Quickshell YA en paralelo con set-wallpaper/matugen: Quickshell
        # tarda ~1.5 s en inicializar Qt/QML y absorbe la paleta nueva al vuelo, ahorrando todo
        # el tiempo de switchwall.sh en la percepción del usuario.
        shell_started_early = False
        if need_shell_restart and not cfg.get("is_plasma"):
            try:
                if bwm_skins.notifications(theme_name) == "swaync" and shutil.which("swaync") and subprocess.run(["pidof", "swaync"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode != 0:
                    bwm_session.spawn(["swaync"])
            except Exception:
                pass
            bwm_session.start_shell()
            shell_started_early = True

        # 4–5. Ejecutar en paralelo paleta/fondo, iconos, polkit y demonios de Plasm.
        # En Plasm, Hyprland se recarga antes para que bwm-plasma-host/decorator/kglobalaccel
        # arranquen de inmediato en paralelo con la paleta y las ventanas.
        # En default/Retro, la paleta actualiza colors.lua/retro_colors.lua antes de hyprctl reload.
        def _apply_palette_and_icons() -> None:
            palette_applied = False
            if not plasma_native_host and wp and os.path.exists(wp) and set_wp_script.exists():
                env = dict(os.environ, BWM_TARGET_SKIN=theme_name)
                palette_applied = subprocess.run([str(set_wp_script), wp], check=False, env=env).returncode == 0
            if not palette_applied:
                if cfg.get("is_plasma"):
                    apply_plasma_colors()
                elif cfg.get("is_retro"):
                    apply_retro_wallpaper_colors(wp)
            if not cfg.get("is_retro"):
                try:
                    import bwm_icons
                    bwm_icons.apply(theme_name)
                except Exception as e:
                    print(f"[Warning] No se pudo aplicar el tema de iconos: {e}", file=sys.stderr)

        def _configure_polkit() -> None:
            try:
                import bwm_polkit
                bwm_polkit.configure(theme_name)
            except Exception as error:
                print(f"No se pudo actualizar el agente polkit: {error}", file=sys.stderr)

        def _reload_hypr() -> None:
            try:
                subprocess.run(["hyprctl", "reload"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass
            if not bwm_session.sync_activation_environment():
                print("[BWM] No se pudo solicitar la actualización del entorno de activación de la sesión.", file=sys.stderr)

        def _timed_task(name: str, fn):
            if not profile_on:
                return fn
            def _wrapped():
                t0 = time.monotonic()
                try:
                    return fn()
                finally:
                    print(f"[BWM_PROFILE]   task {name:26s}: {(time.monotonic() - t0)*1000:6.1f} ms", file=sys.stderr)
            return _wrapped

        if cfg.get("is_plasma"):
            plasma_colors_path = CONFIG_DIR / "hypr" / "modules" / "plasma_colors.lua"
            prev_plasma_colors = plasma_colors_path.read_bytes() if plasma_colors_path.is_file() else b""
            _reload_hypr()
            _mark("hypr-reload")
            tasks = [
                _timed_task("palette+icons", _apply_palette_and_icons),
                _timed_task("polkit", _configure_polkit),
                _timed_task("sync_floating", lambda: sync_floating_windows(theme_name, curr_theme, original_clients)),
            ]
            for label, cmd in (
                ("kde-bridge start", kde_bridge + ["start"]),
                ("decorator start", [sys.executable, str(PLASMA_SCRIPTS / "decorator.py"), "start"]),
                ("kde-shortcuts start", [sys.executable, str(PLASMA_SCRIPTS / "kde-shortcuts.py"), "start"]),
                ("kde-screenshot start", [sys.executable, str(PLASMA_SCRIPTS / "kde-screenshot.py"), "start"]),
                ("plasma-host start", [sys.executable, str(PLASMA_SCRIPTS / "plasma-host.py"), "start"]),
            ):
                tasks.append(_timed_task(label, lambda c=cmd: subprocess.run(c, check=False)))
            with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
                for fut in [pool.submit(fn) for fn in tasks]:
                    fut.result()
            new_plasma_colors = plasma_colors_path.read_bytes() if plasma_colors_path.is_file() else b""
            if new_plasma_colors != prev_plasma_colors:
                subprocess.run(["hyprctl", "reload"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            tasks = [
                _timed_task("palette+icons", _apply_palette_and_icons),
                _timed_task("polkit", _configure_polkit),
            ]
            if leaving_plasma:
                # plasma-host stop puede tardar 350–900 ms guardando layout; corre en su propio
                # futuro para no frenar hyprctl reload, el mosaico ni la aparición de la nueva barra.
                plasma_stop_future = shell_pool.submit(
                    _timed_task("plasma-host stop", lambda: subprocess.run([sys.executable, str(PLASMA_SCRIPTS / "plasma-host.py"), "stop"], check=False))
                )
                for label, cmd in (
                    ("zoom leave", [sys.executable, str(PLASMA_SCRIPTS / "desktop-actions.py"), "zoom", "leave"]),
                    ("decorator stop", [sys.executable, str(PLASMA_SCRIPTS / "decorator.py"), "stop"]),
                    ("kde-shortcuts stop", [sys.executable, str(PLASMA_SCRIPTS / "kde-shortcuts.py"), "stop"]),
                    ("kde-screenshot stop", [sys.executable, str(PLASMA_SCRIPTS / "kde-screenshot.py"), "stop"]),
                ):
                    tasks.append(_timed_task(label, lambda c=cmd: subprocess.run(c, check=False)))
            with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
                for fut in [pool.submit(fn) for fn in tasks]:
                    fut.result()
            _reload_hypr()
            _mark("hypr-reload")
            sync_floating_windows(theme_name, curr_theme, original_clients)

        _mark("parallel-heavy")

        # Tareas secundarias desacopladas (no bloquean el cambio visual ni el foco)
        try:
            subprocess.Popen(
                [sys.executable, str(Path(__file__).resolve().parent / "default-apps.py"), "apply-skin", theme_name],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
            )
        except Exception as e:
            print(f"[Warning] No se pudo actualizar el gestor de archivos de la skin: {e}", file=sys.stderr)

        if cfg.get("is_retro"):
            nautilus_setup = CONFIG_DIR / "hypr" / "skins" / "retro" / "scripts" / "setup-nautilus-plugins.sh"
            if nautilus_setup.is_file():
                subprocess.Popen(
                    ["bash", str(nautilus_setup), "--templates"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
                )

        subprocess.Popen([sys.executable, str(Path(__file__).resolve().parent / "bwm_boot.py"), "render"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

        if theme_name != "retro":
            subprocess.Popen([sys.executable, str(Path(__file__).resolve().parent / "bwm_omarchy.py"), "hook", theme_name],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

        if theme_name != curr_theme:
            for action in ("vesktop-enable",):
                subprocess.Popen([sys.executable, str(Path(__file__).resolve().parent / "bwm_omarchy.py"), action],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

        # 6. Activar los paneles nuevos en Quickshell UNA sola vez (o arrancar si se reinició)
        #    Se activa ANTES de esperar al cierre residual del host de notificaciones de Retro
        #    para que la barra y el fondo de default aparezcan al instante.
        refreshed = False
        if not need_shell_restart:
            try:
                refreshed = subprocess.run(
                    ["quickshell", "-c", "ii", "ipc", "call", "bwmSkin", "reload"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=4,
                ).returncode == 0
            except Exception:
                refreshed = False
            if not refreshed:
                _stop_shell_instances()
        if not refreshed and not shell_started_early:
            bwm_session.start_shell()
        _mark("shell-show")

        # Arrancar el dueño de notificaciones de la skin destino (swaync en default,
        # omarchyNotificationsHost en Retro; en Plasm lo lleva bwm-plasma-host).
        if retro_notif_stop_future is not None:
            retro_notif_stop_future.result()
            retro_notif_stop_future = None
        if plasma_stop_future is not None:
            plasma_stop_future.result()
            plasma_stop_future = None
        shell_pool.shutdown(wait=False)
        try:
            if bwm_skins.notifications(theme_name) == "swaync" and shutil.which("swaync") and subprocess.run(["pidof", "swaync"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode != 0:
                bwm_session.spawn(["swaync"])
            elif cfg.get("is_retro"):
                subprocess.Popen(
                    retro_notif + ["start"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
                )
        except Exception:
            pass

        try:
            import bwm_portals
            bwm_portals.apply(theme_name, async_restart=True)
        except Exception as error:
            print(f"No se pudo actualizar el portal de archivos: {error}", file=sys.stderr)
        try:
            import bwm_firefox
            bwm_firefox.publish()
        except (OSError, ValueError) as error:
            print(f'No se pudo actualizar el aspecto de Firefox: {error}', file=sys.stderr)
        bwm_settings_hooks.skin_changed('after', curr_theme, theme_name)

        # Una sola restauración, después de la geometría; los hooks no reinician apps ni restauran focos antiguos.
        bwm_windows.restore_focus(focus)
        _mark("done")

        print(f"✓ Estilo '{theme_name}' aplicado correctamente con configuración aislada.")

def main():
    parser = argparse.ArgumentParser(description="Gestor de temas de BWM")
    subparsers = parser.add_subparsers(dest="action")

    subparsers.add_parser("get", help="Obtener el estilo (skin) actual")
    subparsers.add_parser("list", help="Listar estilos disponibles")
    subparsers.add_parser("toggle", help="Alternar entre estilos (default (end-4) -> Retro -> Plasm)")

    set_parser = subparsers.add_parser("set", help="Activar un estilo")
    set_parser.add_argument("theme", choices=list(THEMES.keys()), help="Nombre del estilo")
    set_parser.add_argument("--restart-shell", action="store_true",
                            help="Reiniciar sólo el shell (mantenimiento de módulos QML)")

    col_parser = subparsers.add_parser("apply-wallpaper-colors", help="Aplicar colores vivos a partir del wallpaper (Retro)")
    col_parser.add_argument("wallpaper", help="Ruta al wallpaper")

    subparsers.add_parser("apply-plasma-colors", help="Aplicar a las apps el esquema de color de Plasma activo (Plasm)")
    subparsers.add_parser("apply-user", help="Aplicar tus opciones en texto (~/.config/bwm/user/shell.jsonc)")

    retro_parser = subparsers.add_parser("retro-theme", help="Temas del estilo Retro: biblioteca de temas estáticos de Omarchy")
    retro_parser.add_argument("subaction", choices=["list", "get", "set", "dynamic"], help="Acción de tema retro")
    retro_parser.add_argument("theme_name", nargs="?", default="", help="Nombre del tema o 'dynamic'")

    args = parser.parse_args()

    if args.action == "get":
        print(get_current_theme())
    elif args.action == "list":
        for k, v in THEMES.items():
            print(f"{k}: {v['title']} - {v['description']}")
    elif args.action == "toggle":
        curr = get_current_theme()
        cycle = list(THEMES.keys()) or ["default", "retro", "plasma"]
        try:
            idx = cycle.index(curr)
            nxt = cycle[(idx + 1) % len(cycle)]
        except ValueError:
            nxt = cycle[0]
        apply_theme(nxt)
    elif args.action == "set":
        apply_theme(args.theme, restart_shell=args.restart_shell)
    elif args.action == "apply-wallpaper-colors":
        apply_retro_wallpaper_colors(args.wallpaper)
    elif args.action == "apply-user":
        apply_user_options()
    elif args.action == "apply-plasma-colors":
        apply_plasma_colors()
    elif args.action == "retro-theme":
        import bwm_omarchy
        if args.subaction == "list":
            for t in bwm_omarchy.list_omarchy_themes():
                print(f"{t['id']}\t{t['name']}\t{t['path']}")
        elif args.subaction == "get":
            mode, name = bwm_omarchy.get_retro_mode()
            print(f"{mode}\t{name}")
        elif args.subaction == "dynamic":
            bwm_omarchy.apply_retro_dynamic_theme()
        elif args.subaction == "set":
            if not args.theme_name or args.theme_name == "dynamic":
                bwm_omarchy.apply_retro_dynamic_theme()
            else:
                bwm_omarchy.apply_retro_static_theme(args.theme_name)
    else:
        parser.print_help()

if __name__ == "__main__":
    main()
