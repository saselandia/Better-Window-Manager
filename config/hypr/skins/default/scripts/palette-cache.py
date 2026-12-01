#!/usr/bin/env python3
"""Caché de paletas generadas para la skin default (end-4).

Evita recalcular con matugen + generate_colors_material.py la misma paleta de un
wallpaper ya procesado (por ejemplo, al volver a default desde Retro o Breeze).
Se invalida automáticamente si cambian el fondo, los ajustes de paleta, matugen/config.toml
o cualquiera de las plantillas declaradas en él.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import uuid

HOME = Path.home()
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config")
STATE = Path(os.environ.get("XDG_STATE_HOME") or HOME / ".local/state")
CACHE_ROOT = STATE / "bwm" / "default-colors" / "cache"
GENERATED_DIR = STATE / "quickshell" / "user" / "generated"
MATUGEN_CONFIG = CONFIG / "matugen" / "config.toml"
MAX_ENTRIES = 16


def _stat_sig(path: Path) -> str:
    try:
        st = path.stat()
        return f"{st.st_size}:{st.st_mtime_ns}"
    except OSError:
        return "missing"


def _load_matugen_templates() -> tuple[list[tuple[str, Path, Path]], list[str]]:
    data = tomllib.loads(MATUGEN_CONFIG.read_text(encoding="utf-8"))
    outputs: list[tuple[str, Path, Path]] = []
    hooks: list[str] = []
    for name, tpl in data.get("templates", {}).items():
        if name == "kitty":
            continue
        in_raw = tpl.get("input_path")
        out_raw = tpl.get("output_path")
        if in_raw and out_raw:
            outputs.append((name, Path(os.path.expanduser(in_raw)), Path(os.path.expanduser(out_raw))))
        hook = tpl.get("post_hook")
        if hook and name not in ("quickshell_colors", "hyprland_colors"):
            hooks.append(hook)
    return outputs, hooks


def _cache_key(args: argparse.Namespace, outputs: list[tuple[str, Path, Path]]) -> str:
    h = hashlib.sha256()
    if args.image:
        img = Path(args.image).resolve()
        h.update(f"img:{img}:{_stat_sig(img)}\n".encode())
    else:
        h.update(f"color:{args.color or ''}\n".encode())
    h.update(f"mode:{args.mode}|scheme:{args.scheme}|h:{args.harmony}|t:{args.threshold}|b:{args.boost}\n".encode())
    h.update(f"cfg:{_stat_sig(MATUGEN_CONFIG)}\n".encode())
    for name, inp, outp in sorted(outputs, key=lambda x: x[0]):
        h.update(f"{name}:{inp}:{_stat_sig(inp)}:{outp}\n".encode())
    return h.hexdigest()[:24]


def _extra_files() -> list[tuple[str, Path]]:
    return [
        ("__material_colors_scss", GENERATED_DIR / "material_colors.scss"),
        ("__color_txt", GENERATED_DIR / "color.txt"),
    ]


def _atomic_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    data = src.read_bytes()
    if dst.is_file():
        try:
            if dst.read_bytes() == data:
                return
        except OSError:
            pass
    fd, tmp = tempfile.mkstemp(prefix=".bwm-cache-", dir=dst.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, dst)
    finally:
        Path(tmp).unlink(missing_ok=True)


def _prune() -> None:
    if not CACHE_ROOT.is_dir():
        return
    entries = [p for p in CACHE_ROOT.iterdir() if p.is_dir() and not p.name.startswith(".")]
    if len(entries) <= MAX_ENTRIES:
        return
    entries.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    for old in entries[MAX_ENTRIES:]:
        shutil.rmtree(old, ignore_errors=True)


def save_cache(args: argparse.Namespace) -> int:
    if not MATUGEN_CONFIG.is_file():
        return 1
    outputs, _ = _load_matugen_templates()
    key = _cache_key(args, outputs)
    CACHE_ROOT.mkdir(parents=True, exist_ok=True)
    entry = CACHE_ROOT / key
    tmp_dir = Path(tempfile.mkdtemp(prefix=f".{key}-", dir=CACHE_ROOT))
    manifest: dict[str, str] = {}
    try:
        for name, _inp, outp in outputs:
            if outp.is_file():
                rel = f"tpl_{name}"
                (tmp_dir / rel).write_bytes(outp.read_bytes())
                manifest[rel] = str(outp)
        for name, path in _extra_files():
            if path.is_file():
                (tmp_dir / name).write_bytes(path.read_bytes())
                manifest[name] = str(path)
        if "__material_colors_scss" not in manifest:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            return 1
        (tmp_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        if entry.exists():
            shutil.rmtree(entry, ignore_errors=True)
        os.replace(tmp_dir, entry)
        _prune()
        return 0
    except OSError:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return 1


def restore_cache(args: argparse.Namespace) -> int:
    if not MATUGEN_CONFIG.is_file():
        return 1
    outputs, hooks = _load_matugen_templates()
    key = _cache_key(args, outputs)
    entry = CACHE_ROOT / key
    manifest_path = entry / "manifest.json"
    if not manifest_path.is_file():
        return 1
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if "__material_colors_scss" not in manifest:
            return 1
        # Verifica que todos los ficheros existen antes de restaurar
        for rel in manifest:
            if not (entry / rel).is_file():
                return 1
        for rel, dst_str in manifest.items():
            _atomic_copy(entry / rel, Path(dst_str))
        os.utime(entry, None)
    except (OSError, ValueError):
        return 1

    # Misma notificación y hooks desacoplados que matugen-fast.py
    if os.environ.get("BWM_SKIN_SWITCH") != "1":
        subprocess.run(["quickshell", "-c", "ii", "ipc", "call", "theme", "reload"], check=False, timeout=2)
        subprocess.run(["hyprctl", "reload"], check=False)
    if hooks:
        token = os.environ.get("BWM_COLORS_REQUEST") or uuid.uuid4().hex
        matugen_fast = Path(__file__).with_name("matugen-fast.py")
        state_dir = STATE / "bwm" / "default-colors"
        state_dir.mkdir(parents=True, exist_ok=True)
        if not os.environ.get("BWM_COLORS_REQUEST"):
            req = state_dir / (token + ".request")
            req.write_text(token)
            req.replace(state_dir / "request")
        with (state_dir / "hooks.log").open("a") as log:
            subprocess.Popen(
                [sys.executable, str(matugen_fast), "--hooks", json.dumps({"token": token, "hooks": hooks})],
                stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True,
            )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("restore", "save"))
    parser.add_argument("--image", default="")
    parser.add_argument("--color", default="")
    parser.add_argument("--mode", default="dark")
    parser.add_argument("--scheme", default="")
    parser.add_argument("--harmony", default="")
    parser.add_argument("--threshold", default="")
    parser.add_argument("--boost", default="")
    args = parser.parse_args()
    return restore_cache(args) if args.action == "restore" else save_cache(args)


if __name__ == "__main__":
    raise SystemExit(main())
