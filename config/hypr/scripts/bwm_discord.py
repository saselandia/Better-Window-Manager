#!/usr/bin/env python3
"""In-place live theme sync for Discord clients (Vesktop Flatpak/native, Vencord, Equicord).

Vencord/Vesktop watches theme files by inode (`fs.watch`), so atomic renames break live
reloading. Every write here rewrites the existing file in place (`open(..., "w")`), never
replaces the inode, and never restarts Discord.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

HOME = Path.home()
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config")
STATE_DIR = Path(os.environ.get("XDG_STATE_HOME") or HOME / ".local" / "state") / "bwm" / "discord"
STAGED_THEME = STATE_DIR / "bwm.theme.css"

THEME_FILENAME = "bwm.theme.css"

CLIENT_DIRS = (
    HOME / ".var" / "app" / "dev.vencord.Vesktop" / "config" / "vesktop",
    CONFIG_DIR / "vesktop",
    CONFIG_DIR / "Vencord",
    CONFIG_DIR / "Equicord",
)

QUICKCSS_PLACEHOLDER = (
    "/* BWM: el estilo está en themes/bwm.theme.css (cambia con el estilo y el tema).\n"
    "   Escribe aquí tu CSS propio: BWM no lo toca. */\n"
)


def write_in_place(path: Path, content: str) -> bool:
    """Rewrite `path` keeping the exact same inode so fs.watch stays alive."""
    try:
        if path.is_file() and path.read_text(encoding="utf-8") == content:
            return False
    except OSError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
    return True


def clean_quickcss(client_dir: Path) -> bool:
    q = client_dir / "settings" / "quickCss.css"
    if not q.parent.is_dir():
        return False
    try:
        text = q.read_text(encoding="utf-8")
    except OSError:
        text = ""
    if not text.strip() or "@name BWM" in text or "@name Material You" in text:
        return write_in_place(q, QUICKCSS_PLACEHOLDER)
    return False


def adapt_for_skin(css: str, skin: str) -> str:
    if skin == "plasma":
        css = css.replace("@name BWM Material You", "@name BWM Plasm")
        css = css.replace("--bwm-tint: 8%;", "--bwm-tint: 0%;")
        css = css.replace("--bwm-radius-panel: 12px;", "--bwm-radius-panel: 6px;")
        css = css.replace("--bwm-radius-item: 8px;", "--bwm-radius-item: 4px;")
    return css


def write_theme(content: str, client_dirs: tuple[Path, ...] = CLIENT_DIRS) -> list[Path]:
    written: list[Path] = []
    for d in client_dirs:
        if not d.is_dir():
            continue
        dst = d / "themes" / THEME_FILENAME
        if write_in_place(dst, content):
            written.append(dst)
        clean_quickcss(d)
    return written


def sync_staged(staged: Path = STAGED_THEME, skin: str = "default", client_dirs: tuple[Path, ...] = CLIENT_DIRS) -> list[Path]:
    if not staged.is_file():
        return []
    content = adapt_for_skin(staged.read_text(encoding="utf-8"), skin)
    return write_theme(content, client_dirs=client_dirs)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sincroniza bwm.theme.css in-place en clientes Discord/Vesktop.")
    parser.add_argument("action", nargs="?", default="sync", choices=["sync"])
    parser.add_argument("--skin", default="default")
    parser.add_argument("--source", type=Path, default=STAGED_THEME)
    args = parser.parse_args(argv)
    if args.action == "sync":
        sync_staged(staged=args.source, skin=args.skin)
    return 0


if __name__ == "__main__":
    sys.exit(main())
