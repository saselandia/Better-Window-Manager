#!/usr/bin/env python3
"""Secret Service (org.freedesktop.secrets) for every BWM skin.

Hyprland has no keyring of its own. Without a Secret Service on the session
bus, Electron and Chromium apps (Claude Desktop, Antigravity, VS Code…) fall
back to `basic_text`: Claude Desktop then refuses to keep its sign-in and asks
for it again each time it starts, and `secret-tool` finds nothing.

`setup` registers KWallet's `ksecretd` (kwallet-runtime) as the D-Bus
activatable provider in the user's service directory, unless another provider
(gnome-keyring, KeePassXC, a file of the user's own) already answers for the
name. The wallet is created on first use; with an empty password it opens by
itself at every login, which matches SDDM's autologin.

Chromium only uses a Secret Service on desktops it recognises; on Hyprland it
must be told with `--password-store=gnome-libsecret`. `launchers` adds that
flag to the Claude Desktop launcher written by ~/.local/bin/update-claude-desktop
(and to the template that script rewrites it from), so updates keep it.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

NAME = "org.freedesktop.secrets"
MARKER = "# Managed by BWM (bwm-secrets.py)"
KSECRETD = Path("/usr/bin/ksecretd")
FLAG = "--password-store=gnome-libsecret"

HOME = Path.home()
DATA_HOME = Path(os.environ.get("XDG_DATA_HOME") or HOME / ".local" / "share")
SERVICE = DATA_HOME / "dbus-1" / "services" / f"{NAME}.service"
SYSTEM_DIRS = [Path(d) / "dbus-1" / "services" for d in (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":") if d]

LAUNCHER = HOME / ".local" / "bin" / "claude-desktop"
UPDATER = HOME / ".local" / "bin" / "update-claude-desktop"
# The exec line both files carry: the launcher as written, the updater as an
# f-string template ({real_binary}).
EXEC_LINE = re.compile(r'^(exec\s+"[^"\n]*claude-desktop[^"\n]*"|exec\s+"\{real_binary\}")(?P<args>[^\n]*)$', re.M)


def ours(path: Path) -> bool:
  try:
    return MARKER in path.read_text(encoding="utf-8", errors="ignore")
  except OSError:
    return False


def other_provider() -> str:
  """A provider that is not BWM's: another activation file, or a running owner."""
  if SERVICE.exists() and not ours(SERVICE):
    return str(SERVICE)
  for directory in SYSTEM_DIRS:
    candidate = directory / f"{NAME}.service"
    if candidate.exists():
      return str(candidate)
  owner = bus_owner_command()
  if owner and "ksecretd" not in owner:
    return owner
  return ""


def bus_owner_command() -> str:
  try:
    out = subprocess.run(
      ["busctl", "--user", "--json=short", "call", "org.freedesktop.DBus", "/org/freedesktop/DBus",
       "org.freedesktop.DBus", "GetConnectionUnixProcessID", "s", NAME],
      capture_output=True, text=True, timeout=2,
    )
    if out.returncode != 0:
      return ""
    pid = json.loads(out.stdout)["data"][0]
    return Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(errors="ignore").strip()
  except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError):
    return ""


def write_atomic(path: Path, text: str, mode: int | None = None) -> None:
  path.parent.mkdir(parents=True, exist_ok=True)
  tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
  tmp.write_text(text, encoding="utf-8")
  if mode is not None:
    os.chmod(tmp, mode)
  os.replace(tmp, path)


def setup() -> dict:
  other = other_provider()
  if other:
    return {"provider": "external", "detail": other, "changed": False}
  if not KSECRETD.exists():
    return {"provider": "none", "detail": "ksecretd not installed (kwallet-runtime)", "changed": False}
  text = f"{MARKER}: Secret Service on KWallet for Hyprland.\n[D-BUS Service]\nName={NAME}\nExec={KSECRETD}\n"
  changed = not SERVICE.exists() or SERVICE.read_text(encoding="utf-8", errors="ignore") != text
  if changed:
    write_atomic(SERVICE, text)
    subprocess.run(["busctl", "--user", "call", "org.freedesktop.DBus", "/org/freedesktop/DBus",
                    "org.freedesktop.DBus", "ReloadConfig"], capture_output=True, timeout=3)
  return {"provider": "ksecretd", "detail": str(SERVICE), "changed": changed}


def add_flag(path: Path) -> bool:
  try:
    text = path.read_text(encoding="utf-8")
  except OSError:
    return False

  def patch(match: re.Match) -> str:
    args = match.group("args")
    return match.group(0) if "--password-store" in args else f"{match.group(1)} {FLAG}{args}"

  new = EXEC_LINE.sub(patch, text)
  if new == text:
    return False
  write_atomic(path, new, path.stat().st_mode & 0o7777)
  return True


def launchers() -> dict:
  return {str(p): add_flag(p) for p in (LAUNCHER, UPDATER) if p.exists()}


def main(argv: list[str]) -> int:
  command = argv[1] if len(argv) > 1 else "status"
  if command == "setup":
    result = {**setup(), "launchers": launchers()}
  elif command == "launchers":
    result = launchers()
  elif command == "status":
    result = {"service": str(SERVICE) if SERVICE.exists() else "", "managed": ours(SERVICE),
              "owner": bus_owner_command(), "other": other_provider()}
  else:
    print("usage: bwm-secrets.py setup|launchers|status", file=sys.stderr)
    return 2
  print(json.dumps(result, ensure_ascii=False))
  return 0


if __name__ == "__main__":
  sys.exit(main(sys.argv))
