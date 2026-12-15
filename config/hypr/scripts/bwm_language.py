"""Idioma compartido de BWM en language.ui y sincronización nativa con Retro (Omarchy) y Plasm (KDE)."""
import fcntl
import json
import os
import re
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

SHELL = Path(__file__).resolve().parents[2] / "quickshell/ii"
OMARCHY_CATALOG = SHELL / "Commons/omarchy/default/i18n"
SCRIPTS = Path(__file__).resolve().parent
PLASMA_HOST_SCRIPT = Path(__file__).resolve().parents[1] / "skins/plasma/scripts/plasma-host.py"
NAMES = {
    "de_DE": "Deutsch", "en_US": "English", "es_ES": "Español (España)",
    "es_MX": "Español (México)", "fr_FR": "Français", "he_HE": "עברית",
    "id_ID": "Bahasa Indonesia", "it_IT": "Italiano", "ja_JP": "日本語",
    "pt_BR": "Português (Brasil)", "ru_RU": "Русский", "tr_TR": "Türkçe",
    "uk_UA": "Українська", "vi_VN": "Tiếng Việt", "zh_CN": "简体中文",
}


def config_home():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def config_file():
    return (config_home() / "illogical-impulse/config.json").resolve()


def _is_live_session():
    if not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return False
    try:
        import pwd
        real_home = Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()
        return config_home().resolve() == (real_home / ".config").resolve()
    except (OSError, KeyError):
        return False


def languages():
    codes = set()
    for folder in (SHELL / "translations", config_home() / "illogical-impulse/translations"):
        codes.update(p.stem for p in folder.glob("*.json")
                     if re.fullmatch(r"[a-z]{2,3}(?:_[A-Za-z0-9]{2,8})*", p.stem))
    return [{"id": code, "name": NAMES.get(code, code)} for code in sorted(codes)]


def match_locale(value, available):
    code = value.split(".", 1)[0].split("@", 1)[0].replace("-", "_").casefold()
    for candidate in available:
        if candidate.replace("-", "_").casefold() == code:
            return candidate
    base = code.split("_")[0]
    return next((c for c in available if re.split("[-_]", c)[0] == base), None)


def normalize_language(value):
    if value == "auto":
        return value
    selected = match_locale(value, [item["id"] for item in languages()])
    if not selected:
        raise ValueError(f"Idioma sin catálogo: {value}")
    return selected


def config_text(path):
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None


def language_preference(root=None):
    """El modo de rescate también funciona mientras la configuración está incompleta."""
    try:
        text = config_text((root or config_home()) / "illogical-impulse/config.json")
        value = json.loads(text or "{}").get("language", {}).get("ui", "auto")
        if isinstance(value, str) and re.fullmatch(r"[a-z]{2,3}(?:_[A-Za-z0-9]{2,8})*", value):
            return value
    except (OSError, ValueError, AttributeError):
        pass
    return "auto"


def get_language():
    value = language_preference()
    codes = [item["id"] for item in languages()]
    system_locale = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG")
    for candidate in [value, *os.environ.get("LANGUAGE", "").split(":"), system_locale]:
        if candidate:
            matched = match_locale(candidate, codes)
            if matched:
                return matched
    return "en_US"


def replace_text(path, value, original):
    if original == value:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(value)
            out.flush()
            if original is not None:
                tmp.chmod(path.stat().st_mode & 0o777)
            if config_text(path) != original:
                raise ValueError("La configuración ha cambiado durante la escritura. Vuelve a intentarlo.")
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def _patch_plasma_localerc(text, language_value):
    """Update only [Translations] LANGUAGE=... in plasma-localerc, preserving [Formats] and comments."""
    lines = (text or "").splitlines(keepends=True)
    out = []
    in_trans = False
    seen_trans = False
    written = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if in_trans and not written and language_value:
                out.append(f"LANGUAGE={language_value}\n")
                written = True
            in_trans = (stripped == "[Translations]")
            if in_trans:
                seen_trans = True
            out.append(line)
            continue
        if in_trans and re.match(r"^\s*LANGUAGE\s*=", line):
            if language_value and not written:
                out.append(f"LANGUAGE={language_value}\n")
                written = True
            continue
        out.append(line)
    if in_trans and not written and language_value:
        out.append(f"LANGUAGE={language_value}\n")
        written = True
    elif not seen_trans and language_value:
        if out and not out[-1].endswith("\n"):
            out[-1] += "\n"
        if out and out[-1].strip():
            out.append("\n")
        out.append("[Translations]\n")
        out.append(f"LANGUAGE={language_value}\n")
    return "".join(out)


def sync_retro(locale):
    folder = Path(os.environ.get("OMARCHY_I18N_DIR") or OMARCHY_CATALOG)
    codes = sorted(p.name for p in folder.iterdir() if (p / "shell.json").is_file())
    code = match_locale(locale, codes) or "en"
    path = Path(os.environ.get("OMARCHY_LANGUAGE_FILE") or config_home() / "omarchy/language").resolve()
    replace_text(path, code + "\n", config_text(path))


def sync_plasma(preference, selected, active_skin):
    """Synchronize KDE Plasma native translations (plasma-localerc, session LANGUAGE, host)."""
    kde_value = None if preference == "auto" else str(selected).replace("-", "_")
    # Provide base language fallback (e.g. es_ES:es, pt_BR:pt) so KDE/gettext always finds .mo files
    if kde_value and "_" in kde_value:
        base = kde_value.split("_", 1)[0]
        if base not in ("zh", "pt"):
            kde_value = f"{kde_value}:{base}"
    localerc = config_home() / "plasma-localerc"
    original = config_text(localerc)
    updated = _patch_plasma_localerc(original, kde_value)
    if updated != (original or ""):
        replace_text(localerc, updated, original)

    if not _is_live_session():
        return

    # Update live session activation environment so new KDE apps, SystemSettings and KRunner follow immediately.
    env = dict(os.environ)
    if kde_value:
        env["LANGUAGE"] = kde_value
        for cmd in (
            ["systemctl", "--user", "import-environment", "LANGUAGE"],
            ["dbus-update-activation-environment", "--systemd", "LANGUAGE"],
        ):
            try:
                subprocess.run(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3, check=False)
            except (OSError, subprocess.SubprocessError):
                pass
    else:
        try:
            subprocess.run(["systemctl", "--user", "unset-environment", "LANGUAGE"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3, check=False)
        except (OSError, subprocess.SubprocessError):
            pass

    # Notify active skin hook (e.g. kde-config-bridge in Plasm)
    try:
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        import bwm_settings_hooks
        bwm_settings_hooks.changed()
    except Exception:
        pass

    # If currently in Plasm and bwm-plasma-host is active, restart host in background so KI18n reloads native language.
    if active_skin == "plasma" and PLASMA_HOST_SCRIPT.is_file():
        try:
            status = subprocess.run([sys.executable, str(PLASMA_HOST_SCRIPT), "status"],
                                    capture_output=True, text=True, timeout=3, check=False)
            if status.returncode == 0:
                subprocess.Popen(
                    [sys.executable, str(PLASMA_HOST_SCRIPT), "start", "--force"],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
        except (OSError, subprocess.SubprocessError):
            pass


def set_language(value):
    locale = normalize_language(value)
    path = config_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    guard = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(guard, fcntl.LOCK_EX)
        return save_language(path, locale)
    finally:
        os.close(guard)


def save_language(path, locale):
    original = config_text(path)
    options = json.loads(original if original is not None else "{}")
    options.setdefault("language", {})["ui"] = locale
    overlay = runpy.run_path(str(Path(__file__).with_name("bwm-user-config")))
    skin = options.get("appearance", {}).get("bwmTheme", "default")
    effective = overlay["apply_shell"]({"language": {"ui": locale}}, skin)
    if effective["language"]["ui"] != locale:
        raise ValueError("El idioma está fijado en la configuración de texto del usuario")
    replace_text(path, json.dumps(options, indent=2, ensure_ascii=False) + "\n", original)
    selected = get_language() if locale == "auto" else locale
    sync_retro(selected)
    sync_plasma(locale, selected, skin)
    return selected
