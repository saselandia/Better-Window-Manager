#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 BWM contributors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Backend rápido para el selector de fondos nativo de Breeze (Alt+W).

  wallpaper-list.py list     devuelve JSON inmediato con fondos, fondo activo y miniaturas ya en caché
  wallpaper-list.py thumbs   genera en paralelo miniaturas faltantes en ~/.cache/wallpaper-thumbnails
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

WALLPAPER_DIR = Path.home() / "Pictures" / "Wallpapers"
CACHE_DIR = Path.home() / ".cache" / "wallpaper-thumbnails"
CURRENT_FILE = Path.home() / ".cache" / "current_wallpaper"
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXTS = {".mp4", ".m4v", ".mov", ".webm", ".mkv", ".avi"}
ALL_EXTS = IMAGE_EXTS | VIDEO_EXTS


STATE_FILE = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state")) / "bwm" / "plasma-wallpaper.json"


def _screen_description(screen: str) -> str:
    if not screen:
        return ""
    try:
        out = subprocess.check_output(["hyprctl", "monitors", "-j"], text=True, timeout=2)
        for m in json.loads(out):
            if m.get("name") == screen:
                desc = " ".join(p for p in (m.get("make", ""), m.get("model", "")) if p).strip()
                return desc or screen
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return screen


def current_wallpaper(screen: str = "") -> str:
    if screen and STATE_FILE.is_file():
        try:
            state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            target_desc = _screen_description(screen)
            for entry in state.get("screens", []):
                if entry.get("screen") in (screen, target_desc):
                    src = entry.get("source") or entry.get("still") or ""
                    if src:
                        return str(Path(src).resolve())
        except (OSError, ValueError):
            pass
    try:
        raw = CURRENT_FILE.read_text(encoding="utf-8").strip()
        return str(Path(raw).resolve()) if raw else ""
    except OSError:
        return ""


def thumb_path(path: Path) -> Path:
    digest = hashlib.md5(str(path).encode("utf-8")).hexdigest()
    return CACHE_DIR / f"{digest}.png"


def collect_wallpapers() -> list[Path]:
    if not WALLPAPER_DIR.is_dir():
        return []
    found: list[Path] = []
    for root, dirs, files in os.walk(WALLPAPER_DIR):
        rel = Path(root).relative_to(WALLPAPER_DIR)
        if len(rel.parts) >= 2:
            dirs[:] = []
            continue
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            if name.startswith("."):
                continue
            p = Path(root) / name
            if p.suffix.lower() in ALL_EXTS:
                found.append(p)
    found.sort(key=lambda p: str(p).lower())
    return found


def list_json(screen: str = "") -> dict:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    active = current_wallpaper(screen)
    items = []
    missing = 0
    for p in collect_wallpapers():
        tp = thumb_path(p)
        is_video = p.suffix.lower() in VIDEO_EXTS
        has_thumb = tp.is_file() and tp.stat().st_mtime >= p.stat().st_mtime
        if not has_thumb:
            missing += 1
        try:
            resolved = str(p.resolve())
        except OSError:
            resolved = str(p)
        items.append({
            "path": str(p),
            "name": p.stem,
            "fileName": p.name,
            "isVideo": is_video,
            "thumb": str(tp) if has_thumb else ("" if is_video else str(p)),
            "needsThumb": not has_thumb,
            "active": bool(active and resolved == active),
        })
    return {
        "dir": str(WALLPAPER_DIR),
        "active": active,
        "missingThumbs": missing,
        "items": items,
    }


def gen_one(p: Path) -> bool:
    tp = thumb_path(p)
    try:
        if tp.is_file() and tp.stat().st_mtime >= p.stat().st_mtime:
            return False
        tmp = tp.with_suffix(".tmp.png")
        res = subprocess.run(
            [
                "ffmpeg", "-v", "error", "-threads", "1", "-i", str(p), "-frames:v", "1",
                "-vf", "scale=320:180:force_original_aspect_ratio=increase,crop=320:180",
                str(tmp), "-y",
            ],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15,
        )
        if res.returncode == 0 and tmp.is_file():
            os.replace(tmp, tp)
            return True
        tmp.unlink(missing_ok=True)
    except (OSError, subprocess.SubprocessError):
        pass
    return False


def build_thumbs() -> int:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    files = collect_wallpapers()
    generated = 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        for ok in ex.map(gen_one, files):
            if ok:
                generated += 1
    return generated


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    if cmd == "list":
        screen = sys.argv[2] if len(sys.argv) > 2 else ""
        print(json.dumps(list_json(screen), ensure_ascii=False))
        return 0
    if cmd == "thumbs":
        count = build_thumbs()
        print(json.dumps({"generated": count}))
        return 0
    print(f"Uso: {sys.argv[0]} list|thumbs", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
