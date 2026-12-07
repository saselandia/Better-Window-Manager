#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Original KDE System Monitor, exposed only by Breeze. No process management fork.

sync updates the native desktop entry; launch checks the current skin again so a
cached menu/shortcut cannot launch it after leaving Breeze. Existing windows survive
skin changes, like other applications. A distro installation takes precedence over
the optional private installation made by install-system-monitor.sh.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import socket
import struct

HERE = Path(__file__).resolve().parent
DESKTOP = "org.kde.plasma-systemmonitor.desktop"


def data_home():
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))


def prefix():
    return data_home() / "bwm/plasma-systemmonitor"


def current_skin():
    config = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    try:
        return json.loads((config / "illogical-impulse/config.json").read_text()).get("appearance", {}).get("bwmTheme", "default")
    except (OSError, ValueError):
        return "default"


def installation():
    binary = shutil.which("plasma-systemmonitor")
    if binary:
        roots = [Path(p) for p in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":") if p]
        for root in roots:
            source = root / "applications" / DESKTOP
            if source.is_file():
                return Path(binary), source, None
    source = prefix() / "share/applications" / DESKTOP
    binary = prefix() / "bin/plasma-systemmonitor"
    if source.is_file() and os.access(binary, os.X_OK):
        return binary, source, prefix()
    return None


def render_desktop(text, visible):
    # Keep upstream translations, icon, DBus identity and shortcut metadata.
    text = re.sub(r"^Exec=plasma-systemmonitor(?=\s|$)",
                  lambda _: "Exec=" + '"' + str(HERE / "system-monitor.py").replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("`", "\\`") + '" launch',
                  text, flags=re.MULTILINE)
    # Hidden is a tombstone: it also masks a system installation outside Breeze.
    lines = text.splitlines()
    end = next((i for i in range(1, len(lines)) if lines[i].startswith("[")), len(lines))
    lines[1:end] = [line for line in lines[1:end] if not line.startswith(("Hidden=", "NoDisplay="))]
    lines.insert(1, "Hidden=" + ("false" if visible else "true"))
    return "\n".join(lines) + "\n"


def write_changed(path, text):
    if path.is_file() and path.read_text() == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".bwm-system-monitor-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as file:
            file.write(text)
        os.chmod(name, 0o644)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)
    return True


def sync(skin=None):
    installed = installation()
    visible = (skin if skin is not None else current_skin()) == "plasma" and installed is not None
    source = installed[1].read_text() if installed else "[Desktop Entry]\nType=Application\nName=System Monitor\n"
    rendered = render_desktop(source, visible)
    changed = False
    for folder in ("applications", "kglobalaccel"):
        changed = write_changed(data_home() / folder / DESKTOP, rendered) or changed
    if changed and shutil.which("kbuildsycoca6"):
        try:
            subprocess.run(["kbuildsycoca6"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=0.5, check=False)
        except subprocess.TimeoutExpired:
            pass  # The entries are already published; KService also watches the directories.
    return visible


def active_network_interfaces():
    """Connected hardware interfaces, matching the native network backend's IF_OPER_UP.

    Do not demand sensors for unplugged/offline interfaces or virtual bridges. No
    interface names or addresses are stored in BWM configuration.
    """
    result = set()
    for interface in Path("/sys/class/net").glob("*"):
        try:
            if (interface / "device").exists() and (interface / "type").read_text().strip() == "1" and (interface / "operstate").read_text().strip() == "up":
                result.add(interface.name)
        except OSError:
            continue
    return result


def prepare_sensors():
    """Let KSystemStats finish discovering connected NICs before KDE resolves pages.

    The native RtNetlink backend can publish network/all before its first 500 ms
    update discovers interfaces. SensorFaceController resolves its patterns once;
    starting the UI then leaves the original Networks face permanently empty.
    This bounded bootstrap uses the original D-Bus service and sensor IDs. It does
    not edit pages, hide missing-sensor errors, subscribe or leave another daemon.
    """
    if not shutil.which("busctl"):
        return
    expected = {f"network/{name}/download" for name in active_network_interfaces()}
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        try:
            response = subprocess.run(
                ["busctl", "--user", "--json=short", "--timeout=750ms", "call",
                 "org.kde.ksystemstats1", "/org/kde/ksystemstats1", "org.kde.ksystemstats1", "allSensors"],
                capture_output=True, text=True, timeout=min(0.8, max(0.01, deadline - time.monotonic())), check=False)
            if response.returncode == 0:
                sensors = json.loads(response.stdout)["data"][0]
                if isinstance(sensors, dict) and sensors and expected.issubset(sensors):
                    return
        except (OSError, ValueError, KeyError, IndexError, subprocess.TimeoutExpired):
            pass
        remaining = deadline - time.monotonic()
        if remaining > 0:
            time.sleep(min(0.1, remaining))
    print("Breeze: KSystemStats aún no publica todos los sensores de red; se abre el monitor con su diagnóstico nativo.", file=sys.stderr)


def launch(args):
    if current_skin() != "plasma":
        return 1
    installed = installation()
    if not installed:
        print("Breeze: falta plasma-systemmonitor; instala el paquete o ejecuta install-system-monitor.sh", file=sys.stderr)
        return 1
    prepare_sensors()
    if current_skin() != "plasma":
        return 1
    binary, _, local = installed
    if local:
        # Scope the original pages, translations and QML modules to this application.
        for key, value, default in (("XDG_DATA_DIRS", local / "share", "/usr/local/share:/usr/share"),
                                    ("QML_IMPORT_PATH", local / "lib/qt6/qml", ""),
                                    ("QT_PLUGIN_PATH", local / "lib/qt6/plugins", "")):
            os.environ[key] = str(value) + (":" + os.environ.get(key, default) if os.environ.get(key, default) else "")
    integration = data_home() / "bwm/system-monitor-integration"
    if (integration / "grouping.json").is_file():
        # Native KDE faces and the BWM proxy are scoped to this monitor process.
        # An application launched by the desktop is never moved to a BWM cgroup.
        for key, value, default in (("XDG_DATA_DIRS", integration / "share", "/usr/local/share:/usr/share"),
                                    ("QML_IMPORT_PATH", integration / "lib/qt6/qml", "")):
            previous = os.environ.get(key, default)
            os.environ[key] = str(value) + (":" + previous if previous else "")
        os.environ["BWM_MONITOR_ROOT"] = str(HERE.parents[4])
        os.environ.pop("BWM_MONITOR_COMPOSITOR_PID", None)
        os.environ.pop("BWM_MONITOR_COMPOSITOR_START", None)
        runtime = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
        signature = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "")
        if signature and "/" not in signature:
            try:
                with socket.socket(socket.AF_UNIX) as peer:
                    peer.settimeout(0.5)
                    peer.connect(str(runtime / "hypr" / signature / ".socket.sock"))
                    pid, uid, _ = struct.unpack("3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")))
                    peer.sendall(b"j/version")
                    peer.recv(8192)
                if uid == os.getuid():
                    start = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19]
                    os.environ["BWM_MONITOR_COMPOSITOR_PID"] = str(pid)
                    os.environ["BWM_MONITOR_COMPOSITOR_START"] = start
            except (OSError, IndexError, ValueError):
                pass  # An unverified compositor is excluded rather than guessed by name.
    os.environ.pop("BWM_SKIN_SWITCH", None)
    os.execv(str(binary), [str(binary), *args])


def main(args):
    if args == ["sync"]:
        sync()
        return 0
    if args[:1] == ["launch"]:
        return launch(args[1:])
    return 2


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Breeze: {error}", file=sys.stderr)
        raise SystemExit(1)
