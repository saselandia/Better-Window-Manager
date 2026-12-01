#!/usr/bin/env python3
"""Lista las skins de BWM disponibles con sus vistas previas para el selector Alt+T
de la skin Breeze.

  skin-list.py list   → JSON { active, items: [{ id, name, imitates, description, preview, active }] }
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
REPO = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(SCRIPTS))
import bwm_skins  # noqa: E402

HOME = Path.home()
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config")
STATE = Path(os.environ.get("XDG_STATE_HOME") or HOME / ".local/state")


def _active_skin() -> str:
    try:
        data = json.loads((CONFIG / "illogical-impulse" / "config.json").read_text(encoding="utf-8"))
        return str(data.get("appearance", {}).get("bwmTheme") or "default")
    except Exception:
        return "default"


def _resolve_preview(skin_data: dict) -> str:
    sid = skin_data.get("id", "")
    # Para Retro, si hay un tema Omarchy activo con preview.png, úsalo (como skin-switcher.sh)
    if sid == "retro":
        try:
            theme_name = (STATE / "bwm" / "omarchy" / "theme.name").read_text(encoding="utf-8").strip()
            if theme_name:
                cand = CONFIG / "hypr" / "omarchy" / "themes" / theme_name / "preview.png"
                if cand.is_file():
                    return str(cand)
        except OSError:
            pass

    raw = skin_data.get("preview") or ""
    if not raw:
        return ""
    p = Path(raw).expanduser()
    if p.is_absolute():
        return str(p) if p.is_file() else ""
    for base in (REPO, bwm_skins.USER_SKINS_DIR / sid, bwm_skins.SKINS_DIR / sid):
        cand = base / p
        if cand.is_file():
            return str(cand)
    return ""


def list_skins() -> dict:
    active = _active_skin()
    items: list[dict] = []
    for s in bwm_skins.all_skins():
        sid = s.get("id", "")
        if not sid:
            continue
        items.append({
            "id": sid,
            "name": s.get("name") or sid,
            "imitates": s.get("imitates") or "",
            "description": s.get("description") or "",
            "preview": _resolve_preview(s),
            "active": sid == active,
        })
    return {"active": active, "items": items}


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    if cmd == "list":
        print(json.dumps(list_skins(), ensure_ascii=False))
        return 0
    print(f"Uso: {sys.argv[0]} list", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
