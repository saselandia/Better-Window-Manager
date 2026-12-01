#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Gestor del host ligero de notificaciones de Retro (Omarchy).

  omarchy-notifications.py start       arranca omarchyNotificationsHost.qml (sólo en Retro)
  omarchy-notifications.py stop        detiene el host liberando org.freedesktop.Notifications (~20 ms)
  omarchy-notifications.py status      JSON con estado y PID
  omarchy-notifications.py dnd-set true|false   sincroniza No Molestar
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import signal
import sys
import time

SCRIPT_DIR = Path(__file__).resolve().parent
SCRIPTS = SCRIPT_DIR.parents[2] / "scripts"
HOME = Path.home()
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config")
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
STATE = Path(os.environ.get("XDG_STATE_HOME") or HOME / ".local/state") / "bwm"
HOST_QML = (CONFIG / "quickshell" / "ii" / "omarchyNotificationsHost.qml").resolve()
PID_FILE = RUNTIME / "bwm-omarchy-notifications.pid"
DND_FILE = RUNTIME / "bwm-omarchy-dnd"
LOG_FILE = STATE / "omarchy-notifications.log"


def current_skin() -> str:
    try:
        return json.loads((CONFIG / "illogical-impulse" / "config.json").read_text(encoding="utf-8")).get("appearance", {}).get("bwmTheme", "default")
    except (OSError, ValueError):
        return "default"


def is_host_pid(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        if Path(f"/proc/{pid}").stat().st_uid != os.getuid():
            return False
        cmd = Path(f"/proc/{pid}/cmdline").read_bytes().decode("utf-8", "ignore").rstrip("\0").split("\0")
        if not cmd or Path(cmd[0]).name not in ("quickshell", "qs"):
            return False
        return any("omarchyNotificationsHost.qml" in arg for arg in cmd[1:])
    except OSError:
        return False


def find_running_pids() -> list[int]:
    pids: list[int] = []
    if PID_FILE.is_file():
        try:
            pid = int(PID_FILE.read_text(encoding="utf-8").strip())
            if is_host_pid(pid):
                pids.append(pid)
        except (OSError, ValueError):
            pass
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid not in pids and is_host_pid(pid):
            pids.append(pid)
    return pids


def start() -> int:
    if current_skin() != "retro":
        return 0
    if not HOST_QML.is_file() or not shutil.which("quickshell"):
        return 0
    if find_running_pids():
        return 0
    STATE.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(SCRIPTS))
    import bwm_session
    cmd = ["env", "-u", "BWM_SKIN_SWITCH", "quickshell", "-n", "-p", str(HOST_QML)]
    if not bwm_session.spawn(cmd, str(LOG_FILE)):
        return 1
    return 0


def stop() -> int:
    pids = find_running_pids()
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    deadline = time.monotonic() + 0.25
    while time.monotonic() < deadline and any(is_host_pid(p) for p in pids):
        time.sleep(0.01)
    for pid in pids:
        if is_host_pid(pid):
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    PID_FILE.unlink(missing_ok=True)
    return 0


def dnd_set(value: str) -> int:
    enabled = value.lower() in ("true", "1", "on", "yes")
    tmp = DND_FILE.with_suffix(".tmp")
    tmp.write_text("true\n" if enabled else "false\n", encoding="utf-8")
    os.replace(tmp, DND_FILE)
    return 0


def status() -> int:
    pids = find_running_pids()
    print(json.dumps({"running": bool(pids), "pid": pids[0] if pids else None, "qml": str(HOST_QML)}, indent=2))
    return 0


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "status"
    if cmd == "start":
        return start()
    if cmd == "stop":
        return stop()
    if cmd == "status":
        return status()
    if cmd == "dnd-set" and len(argv) >= 2:
        return dnd_set(argv[1])
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
