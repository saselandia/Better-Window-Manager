#!/usr/bin/env python3
"""Puente de configuración de Breeze: enter/export/import/watch/leave/guards.

KDE manda en aspecto y ventanas; BWM, en ajustes compartidos. Sólo se escribe una lista
explícita de claves. Las opciones del usuario se leen, nunca se modifican. Ver BREEZE_ARCH §9.
Linux inotify se usa a través de libc (sin dependencia Python adicional).
"""
import argparse
import contextlib
import errno
import ctypes
import fcntl
import hashlib
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import sys
import tempfile
import time
import types
sys.path.insert(0, str(Path(__file__).resolve().parent))
import kwin_rules
import kwin_tiles
import kwin_area
import native_workspaces

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
STATE = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "bwm/plasma"
DATA = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
sys.path.insert(0, str(SCRIPTS))
OPTIONS = CONFIG / "illogical-impulse/config.json"
META = STATE / "bridge-state.json"
KWIN_STATE = STATE / "kwin.lua"
DISABLED_KDED = (
    "statusnotifierwatcher", "networkmanagement", "bluedevil", "kscreen",
    "audioshortcutsservice", "mprisservice", "appmenu", "lookandfeelautoswitcher",
    "plasma_accentcolor_service", "plasma_session_shortcuts", "donationmessage",
    "devicenotifications", "freespacenotifier", "oom_notifier", "remotenotifier", "wpad-detector",
)


class Conflict(RuntimeError):
    """El archivo cambió mientras se preparaba una escritura: reintentar, nunca pisarlo."""


def run(argv, timeout=15, env=None):
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=env)
    except (OSError, subprocess.SubprocessError):
        return subprocess.CompletedProcess(argv, 1, "", "")


def read(path):
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""


def atomic(path, content, expected=None):
    # Conserva los enlaces al repo; no escribe a través de un enlace a configuración del usuario.
    path = path.resolve()
    protected = (CONFIG / "bwm/user").resolve()
    if path == protected or protected in path.parents:
        raise ValueError("El puente no puede escribir la configuración en texto del usuario")
    old = read(path)
    if expected is not None and old != expected:
        raise Conflict(str(path))
    if old == content:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o600
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=".bwm-kde-", delete=False) as f:
        tmp = Path(f.name)
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    try:
        tmp.chmod(mode)
        if read(path) != old:
            raise Conflict(str(path))
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return True


def load_json(path, default=None):
    text = read(path)
    return json.loads(text) if text.strip() else ({} if default is None else default)


def save_json(path, data, expected=None):
    return atomic(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n", expected)


def ini(text):
    result, group = {}, ""
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            group = stripped[1:-1]
        elif "=" in line and not stripped.startswith(("#", ";")):
            key, value = line.split("=", 1)
            result.setdefault(group, {})[key.strip()] = value.strip()
    return result


def patch_ini(text, changes):
    """Conserva comentarios, grupos anidados, claves localizadas y desconocidas byte a byte.

    changes: {(grupo, clave): valor o None para quitar sólo esa clave}.
    """
    remaining = dict(changes)
    lines, group = [], ""
    def flush():
        for (g, key), value in list(remaining.items()):
            if g == group:
                if value is not None:
                    if lines and not lines[-1].endswith("\n"):
                        lines[-1] += "\n"
                    lines.append(f"{key}={value}\n")
                del remaining[g, key]
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            flush()
            group = stripped[1:-1]
        elif "=" in line and not stripped.startswith(("#", ";")):
            key = line.split("=", 1)[0].strip()
            if (group, key) in changes:
                value = remaining.pop((group, key), None)
                if value is not None:
                    lines.append(f"{key}={value}\n")
                continue
        if lines and not lines[-1].endswith("\n"):
            lines[-1] += "\n"
        lines.append(line)
    flush()
    for g in dict.fromkeys(g for g, _ in remaining):
        if lines and not lines[-1].endswith("\n"):
            lines[-1] += "\n"
        lines.append(f"\n[{g}]\n")
        for (gg, key), value in remaining.items():
            if gg == g and value is not None:
                lines.append(f"{key}={value}\n")
    return "".join(lines)


def merged(file):
    result = {}
    bases = [Path(p) for p in os.environ.get("XDG_CONFIG_DIRS", "/etc/xdg").split(":") if p]
    for base in reversed([CONFIG, CONFIG / "kdedefaults", *bases]):
        for group, values in ini(read(base / file)).items():
            result.setdefault(group, {}).update(values)
    return result


def notify(file, changes):
    # Formato de KConfig 6.29: /<archivo>, ConfigChanged(a{saay}). Sin reescribir tras el rename.
    groups = {}
    for group, key in changes:
        groups.setdefault(group.replace("][", "\x1d"), []).append(key)
    payload = "{" + ", ".join(repr(g) + ": [" + ", ".join(
        "[" + ", ".join(f"byte {b}" for b in key.encode()) + "]" for key in keys) + "]"
        for g, keys in groups.items()) + "}"
    run(["gdbus", "emit", "--session", "--object-path", "/" + file,
         "--signal", "org.kde.kconfig.notify.ConfigChanged", payload])
    if file == "kdeglobals" and any(key in ("font", "fixed", "menuFont", "activeFont") for _, key in changes):
        # La misma señal que KFonts::save() de Plasma 6.7.5 para apps con plasma-integration.
        run(["gdbus", "emit", "--session", "--object-path", "/KDEPlatformTheme",
             "--signal", "org.kde.KDEPlatformTheme.refreshFonts"])


def active():
    return load_json(OPTIONS).get("appearance", {}).get("bwmTheme") == "plasma"


def effective_options():
    options = load_json(OPTIONS)
    loader = importlib.machinery.SourceFileLoader("bwm_bridge_user", str(SCRIPTS / "bwm-user-config"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    module.apply_shell(options, "plasma")
    return options


def option(name, fallback):
    result = run(["hyprctl", "getoption", name, "-j"])
    try:
        data = json.loads(result.stdout)
        return next(data[k] for k in ("str", "int", "float") if k in data)
    except (ValueError, StopIteration, TypeError):
        return fallback


def cursor():
    # La fuente común es el gestor de BWM; gsettings refleja su aplicación en vivo.
    text = read(CONFIG / "hypr/modules/cursor.lua")
    theme = re.findall(r'hl\.env\("(?:HYPRCURSOR|XCURSOR)_THEME",\s*"([^"]*)"\)', text)
    size = re.findall(r'hl\.env\("(?:HYPRCURSOR|XCURSOR)_SIZE",\s*"(\d+)"\)', text)
    return (theme[-1] if theme else "default", size[-1] if size else "24")


def cursor_theme_exists(theme):
    if not theme or "/" in theme or "\\" in theme or ".." in theme or "\n" in theme or "\0" in theme:
        return False
    dirs = [DATA / "icons", Path.home() / ".icons", Path("/usr/local/share/icons"), Path("/usr/share/icons")]
    for base in dirs:
        cand = base / theme
        if cand.is_dir() and ((cand / "cursors").is_dir() or (cand / "hyprcursors").is_dir() or (cand / "cursor.theme").is_file()):
            return True
    return False


def import_cursor(meta, reload=True):
    """Sincroniza cambios de Preferencias → Cursores (kcm_cursortheme / kcminputrc) hacia BWM.

    Al entrar en Breeze (sin exportación previa en meta) manda cursor.lua (regla 14).
    Durante la sesión, si cursor.lua no cambió y ~/.config/kcminputrc sí cambió (incluyendo
    claves borradas por KConfigXT al volver al valor por defecto), aplica el valor efectivo
    mediante cursor-manager.py para que sea común a Hyprland, GTK y todas las skins.
    """
    prev = meta.get("exports", {}).get("kcminputrc", {})
    prev_theme = prev.get("Mouse\x1fcursorTheme", {}).get("written")
    prev_size = prev.get("Mouse\x1fcursorSize", {}).get("written")
    if prev_theme is None or prev_size is None:
        return False

    bwm_theme, bwm_size = cursor()
    if (bwm_theme, bwm_size) != (prev_theme, prev_size):
        # BWM cambió (otra skin, CursorConfig o CLI): manda BWM y export_shared actualizará kcminputrc.
        return False

    local_mouse = ini(read(CONFIG / "kcminputrc")).get("Mouse", {})
    if local_mouse.get("cursorTheme") == prev_theme and local_mouse.get("cursorSize") == prev_size:
        return False

    eff_mouse = merged("kcminputrc").get("Mouse", {})
    eff_theme = (eff_mouse.get("cursorTheme") or "breeze_cursors").strip()
    raw_size = eff_mouse.get("cursorSize", "24")
    try:
        eff_size = int(str(raw_size).strip())
    except (TypeError, ValueError):
        eff_size = int(bwm_size) if str(bwm_size).isdigit() else 24
    if eff_size <= 0:
        eff_size = 24
    eff_size = max(16, min(96, eff_size))

    if not cursor_theme_exists(eff_theme):
        return False
    if (eff_theme, str(eff_size)) == (bwm_theme, bwm_size):
        return False

    env = dict(os.environ)
    env["BWM_SKIP_SETTINGS_HOOK"] = "1"
    if not reload or os.environ.get("BWM_SKIN_SWITCH") == "1":
        env["BWM_SKIP_HYPR_RELOAD"] = "1"
    result = run([sys.executable, str(SCRIPTS / "cursor-manager.py"), "apply", eff_theme, str(eff_size)],
                 timeout=60, env=env)
    return result.returncode == 0


def shared_values():
    options = effective_options()
    theme, size = cursor()
    night = load_json(STATE.parent / "nightlight.json", {"enabled": False, "temperature": 4000})
    temperature = options.get("light", {}).get("night", {}).get("colorTemperature", night.get("temperature", 4000))
    count = max(1, min(100, int(options.get("bar", {}).get("workspaces", {}).get("shown", 10))))
    values = {
        "kcminputrc": {("Mouse", "cursorTheme"): theme, ("Mouse", "cursorSize"): size,
            ("Keyboard", "RepeatDelay"): str(option("input:repeat_delay", 250)),
            ("Keyboard", "RepeatRate"): str(option("input:repeat_rate", 40)),
            ("Keyboard", "KeyRepeat"): "repeat" if option("input:repeat_rate", 40) else "none",
            ("Keyboard", "NumLock"): "0" if option("input:numlock_by_default", 1) else "1"},
        "kxkbrc": {("Layout", "Use"): "true", ("Layout", "LayoutList"): str(option("input:kb_layout", "us")),
            ("Layout", "VariantList"): str(option("input:kb_variant", "")),
            ("Layout", "Model"): str(option("input:kb_model", "")),
            ("Layout", "Options"): str(option("input:kb_options", "")), ("Layout", "SwitchMode"): "Global"},
        "kwinrc": {("NightColor", "Active"): str(bool(night.get("enabled"))).lower(),
            ("NightColor", "Mode"): "0", ("NightColor", "NightTemperature"): str(temperature),
            ("NightColor", "DayTemperature"): "6500", ("Desktops", "Number"): str(count),
            ("Desktops", "Rows"): "1"},
    }
    # mimeapps.list ya es la fuente XDG común: no duplicarla ni pasar por xdg-settings en import.
    apps = options.get("apps", {})
    terminal = apps.get("terminal", "kitty -1")
    values["kdeglobals"] = {("General", "TerminalApplication"): terminal,
                            ("General", "TerminalService"): "org.kde.konsole.desktop" if terminal == "konsole" else ""}
    locale = options.get("language", {}).get("ui", "auto")
    if locale != "auto":
        values["plasma-localerc"] = {("Translations", "LANGUAGE"): str(locale).replace("-", "_")}
    else:
        values["plasma-localerc"] = {("Translations", "LANGUAGE"): None}
    return values


@contextlib.contextmanager
def lock(blocking=True):
    with native_workspaces.bridge_lock(STATE,blocking):
        yield


def export_shared(meta):
    changed = []
    for file, updates in shared_values().items():
        path = CONFIG / file
        text = read(path)
        original = ini(text)
        entries = meta.setdefault("exports", {}).setdefault(file, {})
        for (group, key), value in updates.items():
            ident = group + "\x1f" + key
            entry = entries.setdefault(ident, {"before": original.get(group, {}).get(key)})
            entry["written"] = value
        # Guardar propiedad antes de escribir, para recuperarse de un cierre interrumpido.
        save_json(META, meta)
        actual = {k: v for k, v in updates.items() if original.get(k[0], {}).get(k[1]) != v}
        if actual and atomic(path, patch_ini(text, actual), text):
            notify(file, actual)
            changed.append(file)
    return changed


def guards():
    """Protecciones de sesión: también fuera de Breeze si plasma-workspace está instalado."""
    if not Path("/usr/bin/plasma_waitforname").exists():
        return
    updates = {("Module-" + mod, "autoload"): "false" for mod in DISABLED_KDED}
    path = CONFIG / "kded5rc"
    text = read(path)
    atomic(path, patch_ini(text, updates), text)
    service = DATA / "dbus-1/services/org.freedesktop.Notifications.service"
    text = read(service)
    # Un servicio propio del usuario tiene prioridad. Sólo mantener el que BWM creó en F0/F2.
    if not text or "plasma_waitforname" in text:
        atomic(service, "# Generado por BWM: esperar al dueño de avisos de la skin activa.\n"
               "[D-BUS Service]\nName=org.freedesktop.Notifications\n"
               "Exec=/usr/bin/plasma_waitforname --timeout 25 org.freedesktop.Notifications\n", text)


def kwin_settings():
    w, k = merged("kwinrc"), merged("kdeglobals")
    win = w.get("Windows", {})
    decor = w.get("org.kde.kdecoration2", {})
    kde = k.get("KDE", {})
    def number(value, default, lower, upper):
        try:
            return max(lower, min(upper, float(value)))
        except (TypeError, ValueError):
            return default
    return {
        "focus": win.get("FocusPolicy", "ClickToFocus"),
        "placement": win.get("Placement", "Smart"),
        "doubleClick": win.get("TitlebarDoubleClickCommand", "Maximize"),
        "wheel": w.get("MouseBindings", {}).get("CommandTitlebarWheel", "Nothing"),
        "borderSnap": int(number(win.get("BorderSnapZone"), 10, 0, 1000)),
        "windowSnap": int(number(win.get("WindowSnapZone"), 10, 0, 1000)),
        "centerSnap": int(number(win.get("CenterSnapZone"), 0, 0, 1000)),
        "snapOnlyOverlapping": win.get("SnapOnlyWhenOverlapping", "false").lower() == "true",
        "quickTile": win.get("ElectricBorderTiling", "true").lower() == "true",
        "edgeMaximize": win.get("ElectricBorderMaximize", "true").lower() == "true",
        "cornerRatio": number(win.get("ElectricBorderCornerRatio"), 0.25, 0, 0.5),
        "buttonsLeft": decor.get("ButtonsOnLeft", "M"),
        "buttonsRight": decor.get("ButtonsOnRight", "IAX"),
        "animationFactor": number(kde.get("AnimationDurationFactor"), 1, 0, 20),
        "singleClick": kde.get("SingleClick", "false").lower() == "true",
        # KWin's blur effect: on unless disabled in kwinrc [Plugins]; strength 1–15 ([Effect-blur])
        "blur": w.get("Plugins", {}).get("blurEnabled", "true").lower() != "false",
        "blurStrength": int(number(w.get("Effect-blur", {}).get("BlurStrength"), 15, 1, 15)),
        # KWin 6.7.5 blur: colorTransformMatrix(Saturation/100, 1.0); kcfg default 150, no contrast.
        "blurSaturation": int(number(w.get("Effect-blur", {}).get("Saturation"), 150, 0, 300)),
        "blurNoise": int(number(w.get("Effect-blur", {}).get("NoiseStrength"), 5, 0, 255)),
        # KWin 6.7.5 default animation effects (R7): enabled unless explicitly disabled in [Plugins]
        "scaleEnabled": w.get("Plugins", {}).get("scaleEnabled", "true").lower() != "false",
        "scaleDuration": int(number(w.get("Effect-scale", {}).get("Duration"), 200, 0, 5000)) or 200,
        "scaleIn": number(w.get("Effect-scale", {}).get("InScale"), 0.8, 0.1, 1.0),
        "scaleOut": number(w.get("Effect-scale", {}).get("OutScale"), 0.8, 0.1, 1.0),
        "maximizeEnabled": w.get("Plugins", {}).get("maximizeEnabled", "true").lower() != "false",
        "slideEnabled": w.get("Plugins", {}).get("slideEnabled", "true").lower() != "false",
        "fadingPopupsEnabled": w.get("Plugins", {}).get("fadingpopupsEnabled", "true").lower() != "false",
        "slidingPopupsEnabled": w.get("Plugins", {}).get("slidingpopupsEnabled", "true").lower() != "false",
    }


def lua(value):
    # Escapes explícitos: no usar JSON \uXXXX como escape Lua ni interpolar código de KDE.
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, (int, float)):
        return repr(value)
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r") + '"'


def generate_kwin():
    settings = kwin_settings()
    changed = atomic(KWIN_STATE, "-- Generado por kde-config-bridge.py; KDE es la fuente.\nreturn {\n" +
                  "".join(f"    {key} = {lua(value)},\n" for key, value in settings.items()) + "}\n")
    # Both files share the bridge debounce and at most one compositor reload.
    bridge = types.SimpleNamespace(**globals())
    changed_rules = kwin_rules.generate(bridge)
    changed_tiles = kwin_tiles.generate(bridge)
    return changed or changed_rules or changed_tiles


def import_breeze(meta):
    """Importa sólo fuentes a appearance; iconos/colores/ventanas se leen de KDE directamente."""
    text = read(OPTIONS)
    options = json.loads(text)
    old_options = json.loads(text)
    kde = merged("kdeglobals")
    fonts = options.setdefault("appearance", {}).setdefault("fonts", {})
    pairs = (("General", "font", "main"), ("General", "fixed", "monospace"),
             ("General", "menuFont", "reading"), ("WM", "activeFont", "title"))
    previous = meta.setdefault("fonts", {})
    updates = {}
    for group, key, bwm in pairs:
        kde_value = kde.get(group, {}).get(key, "")
        kde_family = kde_value.split(",", 1)[0]
        prior = previous.get(bwm, {})
        # BWM → KDE si sólo cambió BWM. En una edición simultánea, KDE gana en aspecto;
        # shell.jsonc del usuario se aplica después y siempre tiene prioridad.
        bwm_changed = prior and fonts.get(bwm) != prior.get("bwm")
        kde_changed = prior and kde_value != prior.get("kde")
        if kde_family and not (bwm_changed and not kde_changed):
            fonts[bwm] = kde_family
    loader = importlib.machinery.SourceFileLoader("bwm_bridge_user", str(SCRIPTS / "bwm-user-config"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    module.apply_shell(options, "plasma")
    fonts = options.get("appearance", {}).get("fonts", {})
    if options != old_options:
        save_json(OPTIONS, options, text)
    for group, key, bwm in pairs:
        kde_value = kde.get(group, {}).get(key, "")
        family = fonts.get(bwm)
        if family and kde_value.split(",", 1)[0] != family:
            suffix = kde_value.partition(",")[2] or "10,-1,5,50,0,0,0,0,0"
            kde_value = family + "," + suffix
            updates[group, key] = kde_value
        previous[bwm] = {"kde": kde_value, "bwm": family}
    if updates:
        path = CONFIG / "kdeglobals"
        text = read(path)
        if atomic(path, patch_ini(text, updates), text):
            notify("kdeglobals", updates)
    return generate_kwin()


def new_session():
    return {"session": True, "exports": {}, "palette": palette_signature(),
            "legacy": {name: read(CONFIG / name) for name in ("gtkrc", "gtkrc-2.0", "Trolltech.conf")}}


def repair_legacy(meta):
    """krdb de Plasma escribe GTK1/2 y Qt4. Conservar los ajustes previos de BWM y lo ajeno."""
    baseline = meta.get("legacy", {})
    for name in ("gtkrc", "gtkrc-2.0"):
        if name not in baseline:
            continue
        path = CONFIG / name
        text = read(path)
        if text == baseline[name] or "KDE Plasma" not in text:
            continue
        # Sólo retirar el bloque generado por krdb; conservar líneas que no son de ese bloque.
        extras = []
        for line in text.splitlines(keepends=True):
            item = line.strip()
            generated = (not item or item == "#" or (item.startswith("#") and "KDE Plasma" in item)
                         or item.startswith(("gtk-alternative-button-order", "gtk-theme-name", "include ")))
            if not generated and line not in baseline[name].splitlines(keepends=True):
                extras.append(line)
        content = baseline[name]
        if extras and content and not content.endswith("\n"):
            content += "\n"
        atomic(path, content + "".join(extras), text)
    if "Trolltech.conf" in baseline:
        path = CONFIG / "Trolltech.conf"
        text = read(path)
        current, before = ini(text).get("qt", {}), ini(baseline["Trolltech.conf"]).get("qt", {})
        keys = {"font", "GUIEffects", r"KDE\contrast"}
        keys.update(k for k in current if k.startswith(("Palette\\", "KWinPalette\\")))
        updates = {("qt", k): before.get(k) for k in keys if current.get(k) != before.get(k)}
        if updates:
            atomic(path, patch_ini(text, updates), text)


def palette_signature():
    # Sólo colores/iconos/estilo: cambiar cursor o terminal no vuelve a generar todas las apps.
    groups = merged("kdeglobals")
    own = {g: v for g, v in groups.items() if g.startswith(("Colors:", "ColorEffects:", "WM"))}
    for g, keys in (("Icons", ("Theme",)), ("General", ("ColorScheme", "AccentColor")),
                    ("KDE", ("widgetStyle", "LookAndFeelPackage"))):
        own[g] = {key: groups.get(g, {}).get(key) for key in keys}
    return hashlib.sha256(json.dumps(own, sort_keys=True).encode()).hexdigest()


def _kvantum_key(name):
    return "".join(c for c in str(name).lower() if c.isalnum())


def kvantum_themes():
    """Temas Kvantum instalados, como los busca Kvantum: <dir>/<tema>.kvconfig en la configuración
    del usuario y en las carpetas de datos (variantes como «LayanDark» dentro de «Layan»)."""
    found = {}
    data_dirs = [DATA, *[Path(p) for p in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":") if p]]
    dirs = [CONFIG / "Kvantum", *[base / "Kvantum" for base in data_dirs]]
    for base in dirs:
        if not base.is_dir():
            continue
        for folder in sorted(base.iterdir()):
            if folder.is_dir():
                for conf in sorted(folder.glob("*.kvconfig")):
                    found.setdefault(_kvantum_key(conf.stem), conf.stem)
    # Kvantum also reads themes distributed inside GTK theme directories. Do
    # not require users to copy those into a BWM-specific installation layout.
    for base in [Path.home() / ".themes", *[root / "themes" for root in data_dirs]]:
        if base.is_dir():
            for folder in sorted(base.iterdir()):
                for conf in sorted((folder / "Kvantum").glob("*.kvconfig")):
                    found.setdefault(_kvantum_key(conf.stem), conf.stem)
    return found


def lookandfeel_names(package):
    names = [package, package.rsplit(".", 1)[-1]]
    for root in [DATA, *[Path(p) for p in os.environ.get("XDG_DATA_DIRS", "/usr/share").split(":") if p]]:
        meta = root / "plasma/look-and-feel" / package / "metadata.json"
        try:
            names.append(json.loads(meta.read_text(encoding="utf-8"))["KPlugin"]["Name"])
            break
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return names


def sync_kvantum(meta, kde):
    """Plasma no elige tema Kvantum: el formato de los temas globales no tiene ese campo y los
    autores piden elegirlo a mano. Al cambiar de tema global con Kvantum como estilo, BWM elige el
    tema Kvantum que se llama igual si está instalado (Sweet → Sweet). Sólo al cambiar de tema
    global: lo que el usuario elija después en Kvantum Manager se respeta."""
    package = kde.get("KDE", {}).get("LookAndFeelPackage", "")
    previous = meta.get("lookAndFeel")
    style = kde.get("KDE", {}).get("widgetStyle", "").lower()
    previous_style = meta.get("lookAndFeelStyle")
    meta["lookAndFeel"] = package
    meta["lookAndFeelStyle"] = style
    if previous is None or not package or (package == previous and previous_style in (None, style)):
        return False
    if style not in ("kvantum", "kvantum-dark"):
        return False
    themes = kvantum_themes()
    theme = next((themes[k] for k in map(_kvantum_key, lookandfeel_names(package)) if k in themes), None)
    if not theme:
        return False
    path = CONFIG / "Kvantum/kvantum.kvconfig"
    text = read(path)
    if ini(text).get("General", {}).get("theme") == theme:
        return False
    return atomic(path, patch_ini(text, {("General", "theme"): theme}), text)


def notify_kvantum(meta):
    """Un observador de sesión, sin otra instancia inotify dentro de cada app Qt."""
    signature = hashlib.sha256(read(CONFIG / "Kvantum/kvantum.kvconfig").encode()).hexdigest()
    if meta.get("kvantumSignature") == signature:
        return False
    result = run(["dbus-send", "--session", "--type=signal", "/QtStyleSync", "org.bwm.QtStyleSync.configChanged"])
    if result.returncode == 0:
        meta["kvantumSignature"] = signature
        return True
    return False


def reconcile(do_import=True, reload=True, native_count_runtime=None, skip_palette=False):
    if not active():
        return False
    with lock():
        if not active():
            return False
        meta = load_json(META)
        if not meta.get("session"):
            meta = new_session()
        # Import antes de export: opciones propias de Breeze y cursor elegido en kcm_cursortheme.
        changed_kwin = import_breeze(meta) if do_import else False
        if do_import:
            import_cursor(meta, reload=reload)
        export_shared(meta)
        repair_legacy(meta)
        guards()
        sync_kvantum(meta, merged("kdeglobals"))
        notify_kvantum(meta)
        sig = palette_signature()
        if do_import and not skip_palette and sig != meta.get("palette"):
            # subprocess no hereda la excepción de una transición: no cerrar/reiniciar apps.
            env_prev = os.environ.get("BWM_SKIN_SWITCH")
            os.environ["BWM_SKIN_SWITCH"] = "1"
            try:
                run([sys.executable, str(Path(__file__).with_name("plasma-theme.py")), "sync"])
                run([sys.executable, str(SCRIPTS / "bwm_icons.py"), "apply", "plasma"])
            finally:
                if env_prev is None:
                    os.environ.pop("BWM_SKIN_SWITCH", None)
                else:
                    os.environ["BWM_SKIN_SWITCH"] = env_prev
        meta["palette"] = sig
        save_json(META, meta)
        # Optional R4 runtime copy, never a new authority or compositor reload.
        (native_count_runtime or native_workspaces.Runtime(types.SimpleNamespace(**globals()))).tick(force=True,locked=True)
        if reload and os.environ.get("BWM_SKIN_SWITCH") != "1" and (changed_kwin or meta.get("pendingReload")):
            # A failed IPC application must survive restart/retry even when the generated
            # files no longer change. Never turn a persisted file into a false success.
            meta["pendingReload"] = True
            save_json(META, meta)
            result = run(["hyprctl", "reload"])
            if result.returncode:
                raise RuntimeError("No se pudo aplicar la configuración al compositor; recarga pendiente")
            meta.pop("pendingReload", None)
            save_json(META, meta)
        return True


def enter(skip_palette=False):
    if not active():
        return
    with lock():
        meta = load_json(META)
        # Enter es idempotente: un reinicio no pierde los valores previos a la skin.
        if not meta.get("session"):
            save_json(META, new_session())
    reconcile(reload=False, skip_palette=skip_palette)


def leave():
    stop()
    with lock():
        meta = load_json(META)
        repair_legacy(meta)
        for file, entries in meta.get("exports", {}).items():
            path = CONFIG / file
            text = read(path)
            current = ini(text)
            updates = {}
            for ident, entry in entries.items():
                group, key = ident.split("\x1f", 1)
                # No deshacer una edición ajena posterior a nuestra última escritura.
                if current.get(group, {}).get(key) == entry["written"]:
                    updates[group, key] = entry["before"]
            if updates and atomic(path, patch_ini(text, updates), text):
                notify(file, updates)
        save_json(META, {})


def start():
    if not active():
        return
    import bwm_session
    bwm_session.spawn([sys.executable, str(Path(__file__).resolve()), "watch"],
                      str(STATE / "bridge.log"))


def restart():
    stop()
    start()


def stop():
    try:
        fd = os.open(STATE / "watch.lock", os.O_RDWR)
    except FileNotFoundError:
        return
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            pid = int(os.read(fd, 32))
            # Verificar el ejecutable y argv antes de señalar un PID que pudiera reutilizarse.
            args = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
            if str(Path(__file__).resolve()).encode() in args and b"watch" in args:
                os.kill(pid, signal.SIGTERM)
                for _ in range(200):
                    try:
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        time.sleep(0.05)
                else:
                    raise RuntimeError("El vigilante sigue escribiendo; no se cambia de skin")
    except (OSError, ValueError):
        pass
    finally:
        os.close(fd)


def watched_files():
    sources = [Path(p) for p in os.environ.get("XDG_CONFIG_DIRS", "/etc/xdg").split(":") if p]
    files = ("kdeglobals", "kcminputrc", "kxkbrc", "kwinrc", "kwinrulesrc", "plasmarc", "breezerc", "plasma-localerc")
    return [OPTIONS, CONFIG / "hypr/modules/cursor.lua", CONFIG / "hypr/modules/binds.lua",
            CONFIG / "hypr/modules/monitors.lua", CONFIG / "hypr/monitors_layout.json",
            CONFIG / "bwm/user/shell.jsonc", CONFIG / "bwm/user/hyprland.lua",
            CONFIG / "bwm/default-apps.json", CONFIG / "mimeapps.list",
            STATE.parent / "nightlight.json", STATE / "tiling-outputs.json", CONFIG / "Kvantum/kvantum.kvconfig", *[CONFIG / f for f in
                ("kdeglobals", "kcminputrc", "kxkbrc", "kwinrc", "kwinrulesrc", "plasmarc", "breezerc", "plasma-localerc",
                 "gtkrc", "gtkrc-2.0", "Trolltech.conf")],
            *[base / f for base in [CONFIG / "kdedefaults", *sources] for f in files]]


def signatures():
    return {str(p): hashlib.sha256(read(p).encode()).hexdigest() for p in watched_files()}


class Inotify:
    def __init__(self):
        self.lib = ctypes.CDLL(None, use_errno=True)
        self.fd = self.lib.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        if self.fd < 0 and ctypes.get_errno() not in (errno.EMFILE, errno.ENOSPC):
            raise OSError(ctypes.get_errno(), "inotify_init1")
        # A busy session can exhaust the user's inotify quota. Keep the bridge alive by polling.
        self.previous = signatures()
        self.dirs = set()
        self.refresh()

    def refresh(self):
        # Vigilar directorios reales, también padres de los que aún no existen. Así los rename
        # atómicos de Qt/KCM y las carpetas creadas después no nos dejan vigilando un inodo viejo.
        for path in watched_files():
            folder = path.parent.resolve()
            while not folder.exists():
                folder = folder.parent
            if folder not in self.dirs:
                if self.fd < 0:
                    self.dirs.add(folder)
                    continue
                wd = self.lib.inotify_add_watch(self.fd, os.fsencode(folder), 0xFCe)  # write/move/create/delete
                if wd < 0:
                    raise OSError(ctypes.get_errno(), str(folder))
                self.dirs.add(folder)

    def wait(self, timeout):
        if self.fd < 0:
            time.sleep(timeout)
            current = signatures()
            events = current != self.previous
            self.previous = current
            self.refresh()
            return events
        events = bool(select.select([self.fd], [], [], timeout)[0])
        if events:
            while True:
                try:
                    os.read(self.fd, 65536)
                except BlockingIOError:
                    break
            self.refresh()
        return events

    def close(self):
        if self.fd >= 0:
            os.close(self.fd)


def watch():
    STATE.mkdir(parents=True, exist_ok=True)
    with open(STATE / "watch.lock", "a+") as guard:
        try:
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        guard.seek(0)
        guard.truncate()
        guard.write(str(os.getpid()))
        guard.flush()
        stopping = False
        def shutdown(signum, frame):
            nonlocal stopping
            stopping = True
        signal.signal(signal.SIGTERM, shutdown)
        watcher = Inotify()
        observed, deadline = signatures(), None
        rules = kwin_rules.Runtime(types.SimpleNamespace(**globals()))
        areas = kwin_area.Runtime(types.SimpleNamespace(**globals()),rules=rules)
        try:
            while not stopping:
                try:
                    if not active():
                        break
                except ValueError:
                    # Un editor puede dejar config.json incompleto durante su escritura.
                    watcher.wait(0.25)
                    continue
                if watcher.wait(0.25):
                    current = signatures()
                    # Directory events unrelated to our files must not postpone a real
                    # pending change indefinitely. Compare to the last observation.
                    if current != observed:
                        observed = current
                        deadline = time.monotonic() + 0.3
                if deadline is not None and time.monotonic() >= deadline:
                    try:
                        reconcile()
                        observed, deadline = signatures(), None
                    except (Conflict, ValueError, OSError, RuntimeError) as exc:
                        print(f"kde-config-bridge: reintentar: {exc}", file=sys.stderr, flush=True)
                        deadline = time.monotonic() + 1
                if deadline is None:
                    try:
                        rules.tick()
                    except (Conflict, ValueError, OSError, RuntimeError) as exc:
                        print(f"kde-config-bridge: reglas: {exc}", file=sys.stderr, flush=True)
                    try:
                        areas.tick()
                    except (ValueError, OSError, RuntimeError) as exc:
                        areas.log_error(exc)
        finally:
            try:
                rules.close()
            finally:
                areas.close()
                watcher.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("enter", "export", "import", "watch", "start", "stop", "restart", "leave", "leave-skin", "guards",
                                           "kwin-settings", "capabilities"))
    parser.add_argument("--no-reload", action="store_true")
    parser.add_argument("--skip-palette", action="store_true")
    args = parser.parse_args()
    try:
        if args.action == "capabilities":
            print(read(Path(__file__).with_name("settings-capabilities.json")))
        elif args.action == "kwin-settings":
            # F11: las páginas de comportamiento leen los mismos valores efectivos que aplica el puente
            print(json.dumps(kwin_settings()))
        elif args.action in ("export", "import"):
            reconcile(do_import=args.action == "import", reload=not args.no_reload, skip_palette=args.skip_palette)
        elif args.action == "enter":
            enter(skip_palette=args.skip_palette)
        elif args.action == "leave-skin":
            reconcile(do_import=True, reload=False, skip_palette=True)
            leave()
        else:
            globals()[args.action]()
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"kde-config-bridge: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
