#!/usr/bin/env python3
"""Lista los temas globales de KDE Plasma (look-and-feel) instalados con sus
miniaturas originales para el selector Alt+R de la skin Breeze.

  global-theme-list.py list   → JSON { active, items: [{ id, name, description, preview, active }] }
"""
from __future__ import annotations

import configparser
import json
import os
import sys
from pathlib import Path

HOME = Path.home()
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config")
DATA = Path(os.environ.get("XDG_DATA_HOME") or HOME / ".local/share")
DATA_DIRS = [DATA] + [
    Path(p)
    for p in (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    if p
]
DEFAULT_LOOKANDFEEL = "org.kde.breezedark.desktop"
PREVIEW_CANDIDATES = (
    "contents/previews/preview.png",
    "contents/previews/fullscreenpreview.jpg",
    "contents/previews/fullscreenpreview.png",
    "contents/previews/preview.jpg",
)


def _ini() -> configparser.ConfigParser:
    parser = configparser.ConfigParser(interpolation=None, strict=False, delimiters=("=",))
    parser.optionxform = str
    return parser


def _current_lookandfeel() -> str:
    for path in (CONFIG / "kdeglobals", CONFIG / "kdedefaults" / "kdeglobals"):
        if not path.is_file():
            continue
        parser = _ini()
        parser.read(path, encoding="utf-8")
        if parser.has_option("KDE", "LookAndFeelPackage"):
            val = parser.get("KDE", "LookAndFeelPackage").strip()
            if val:
                return val
    return DEFAULT_LOOKANDFEEL


def _lang_prefixes() -> list[str]:
    lang = (os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or "").split(".")[0]
    if not lang:
        return []
    parts = [lang]
    if "_" in lang:
        parts.append(lang.split("_", 1)[0])
    return parts


def _read_metadata(folder: Path) -> tuple[str, str]:
    langs = _lang_prefixes()
    meta = folder / "metadata.json"
    if meta.is_file():
        try:
            kp = json.loads(meta.read_text(encoding="utf-8")).get("KPlugin", {})
            name = ""
            desc = ""
            for lg in langs:
                name = name or kp.get(f"Name[{lg}]", "")
                desc = desc or kp.get(f"Description[{lg}]", "")
            name = name or kp.get("Name") or folder.name
            desc = desc or kp.get("Description") or ""
            return str(name), str(desc)
        except Exception:
            pass

    desktop = folder / "metadata.desktop"
    if desktop.is_file():
        values: dict[str, str] = {}
        try:
            for line in desktop.read_text(encoding="utf-8", errors="replace").splitlines():
                if "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    values.setdefault(k.strip(), v.strip())
        except Exception:
            pass
        name = ""
        desc = ""
        for lg in langs:
            name = name or values.get(f"Name[{lg}]", "")
            desc = desc or values.get(f"Comment[{lg}]", "")
        name = name or values.get("Name") or folder.name
        desc = desc or values.get("Comment") or ""
        return name, desc

    return folder.name, ""


def _find_preview(folder: Path) -> str:
    for rel in PREVIEW_CANDIDATES:
        candidate = folder / rel
        if candidate.is_file():
            return str(candidate)
    return ""


def list_global_themes() -> dict:
    active = _current_lookandfeel()
    seen: set[str] = set()
    items: list[dict] = []

    for base in DATA_DIRS:
        root = base / "plasma" / "look-and-feel"
        if not root.is_dir():
            continue
        try:
            entries = sorted(root.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            continue
        for d in entries:
            if d.name in seen or not d.is_dir():
                continue
            if not (d / "contents" / "defaults").exists():
                continue
            seen.add(d.name)
            name, desc = _read_metadata(d)
            items.append({
                "id": d.name,
                "name": name,
                "description": desc,
                "preview": _find_preview(d),
                "active": d.name == active,
            })

    items.sort(key=lambda item: item["name"].lower())
    return {"active": active, "items": items}


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    if cmd == "list":
        print(json.dumps(list_global_themes(), ensure_ascii=False))
        return 0
    print(f"Uso: {sys.argv[0]} list", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
