#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Gestor del anfitrión nativo de Plasma (bwm-plasma-host --session) para Breeze (R4–R5).

  plasma-host.py build    compila e instala src/bwm-plasma-host en ~/.local/share/bwm/bin/
  plasma-host.py install  instala atómicamente el binario compilado
  plasma-host.py start    arranca bwm-plasma-host --session (sólo en Breeze)
  plasma-host.py stop     detiene bwm-plasma-host limpiamente (guardando layout)
  plasma-host.py status   JSON con estado del binario y proceso
  plasma-host.py ready    éxito sólo si el PID de la marca ready sigue siendo el host
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[4]
SOURCE_DIR = REPO_ROOT / "src" / "bwm-plasma-host"
BUILD_DIR = REPO_ROOT / "build" / "bwm-plasma-host"
BIN_DIR = Path.home() / ".local" / "share" / "bwm" / "bin"
BINARY = BIN_DIR / "bwm-plasma-host"
RUNTIME_DIR = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
PID_FILE = RUNTIME_DIR / "bwm-plasma-host.pid"
READY_FILE = RUNTIME_DIR / "bwm-plasma-host.ready"
STATE_DIR = Path.home() / ".local" / "state" / "bwm"
LOG_FILE = STATE_DIR / "plasma-host.log"
TRAY_SERVICE = "org.kde.StatusNotifierWatcher"


def tray_call(*arguments):
    try:
        return subprocess.run(
            ["busctl", "--user", "--auto-start=no", "--timeout=500ms", *arguments],
            capture_output=True, text=True, timeout=1,
            env={**os.environ, "LC_ALL": "C"},
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _reregister_sni_clients() -> None:
    # Clients saw the bus name before its object existed, so NameOwnerChanged will
    # not make them retry. Re-register existing, same-UID standard SNI endpoints.
    listing = tray_call("list", "--no-legend", "--no-pager")
    if listing is None or listing.returncode != 0:
        return
    peers = []
    for line in listing.stdout.splitlines()[:512]:
        fields = line.split()
        try:
            if len(fields) < 2 or (Path("/proc") / str(int(fields[1]))).stat().st_uid != os.getuid():
                continue
        except (OSError, ValueError):
            continue
        name = fields[0]
        if name.startswith("org.kde.StatusNotifierHost-"):
            tray_call("call", TRAY_SERVICE, "/StatusNotifierWatcher", TRAY_SERVICE,
                      "RegisterStatusNotifierHost", "s", name)
        elif name.startswith(":"):
            peers.append(name)
    def item(name):
        result = tray_call("get-property", name, "/StatusNotifierItem", "org.kde.StatusNotifierItem", "Id")
        return name if result is not None and result.returncode == 0 else None
    with ThreadPoolExecutor(max_workers=8) as pool:
        for name in pool.map(item, peers[:64]):
            if name:
                tray_call("call", TRAY_SERVICE, "/StatusNotifierWatcher", TRAY_SERVICE,
                          "RegisterStatusNotifierItem", "s", name)


def ensure_tray_watcher(*, async_reregister: bool = False) -> bool:
    """Activate only a missing watcher object owned by kded, keeping its other modules."""
    probe = tray_call("get-property", TRAY_SERVICE, "/StatusNotifierWatcher", TRAY_SERVICE,
                      "RegisteredStatusNotifierItems")
    if probe is not None and probe.returncode == 0:
        return True
    if probe is None or not any(
        reason in probe.stderr for reason in ("No such object", "UnknownObject")
    ):
        return False
    owner = tray_call("call", "org.freedesktop.DBus", "/org/freedesktop/DBus",
                      "org.freedesktop.DBus", "GetConnectionUnixProcessID", "s", TRAY_SERVICE)
    try:
        if owner is None or owner.returncode != 0:
            return False
        signature, value = owner.stdout.strip().split()
        process = Path("/proc") / str(int(value))
        if signature != "u" or process.stat().st_uid != os.getuid() or (process / "exe").resolve(strict=True).name != "kded6":
            return False
    except (OSError, ValueError):
        return False
    loaded = tray_call("call", "org.kde.kded6", "/kded", "org.kde.kded6", "loadModule", "s", "statusnotifierwatcher")
    if loaded is None or loaded.returncode != 0 or loaded.stdout.strip() != "b true":
        return False
    available = tray_call("get-property", TRAY_SERVICE, "/StatusNotifierWatcher", TRAY_SERVICE,
                          "RegisteredStatusNotifierItems")
    if available is None or available.returncode != 0:
        return False
    if async_reregister:
        subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "reregister-sni"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
        )
    else:
        _reregister_sni_clients()
    return True


def current_skin() -> str:
    cfg = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "illogical-impulse" / "config.json"
    try:
        return json.loads(cfg.read_text()).get("appearance", {}).get("bwmTheme", "default")
    except (OSError, ValueError):
        return "default"


def native_host_enabled() -> bool:
    """Use the same default/setting as Quickshell's nativePlasmaHost binding."""
    override = os.environ.get("BWM_PLASMA_NATIVE_HOST")
    if override is not None:
        return override == "1"
    cfg = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "illogical-impulse" / "config.json"
    try:
        value = json.loads(cfg.read_text()).get("bar", {}).get("plasma", {}).get("nativeHost", True)
        return True if value is None else bool(value)
    except (OSError, ValueError):
        return True


def is_host_pid(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        if Path(f"/proc/{pid}").stat().st_uid != os.getuid():
            return False
        cmd = Path(f"/proc/{pid}/cmdline").read_bytes().decode("utf-8", "ignore").rstrip("\0").split("\0")
        if not (cmd and Path(cmd[0]).name == "bwm-plasma-host" and cmd[1:] == ["--session"]):
            return False
        env = dict(item.split(b"=", 1) for item in Path(f"/proc/{pid}/environ").read_bytes().split(b"\0") if b"=" in item)
        # An isolated host/test or another compositor session must never stop the
        # daily host merely because both use the same executable and --session.
        if env.get(b"XDG_RUNTIME_DIR", b"").decode() != str(RUNTIME_DIR):
            return False
    except OSError:
        return False
    return True


def find_running_pids() -> list[int]:
    pids: list[int] = []
    if PID_FILE.exists():
        try:
            pid = int(PID_FILE.read_text().strip())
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


def ready_pid() -> int | None:
    """A crash leaves the marker behind: its existence alone is not readiness."""
    try:
        pid = int(READY_FILE.read_text().strip())
    except (OSError, ValueError):
        return None
    return pid if is_host_pid(pid) else None


def install_binary() -> int:
    built = BUILD_DIR / "bwm-plasma-host"
    if not built.is_file():
        print(f"No existe el binario compilado: {built}", file=sys.stderr)
        return 1
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".bwm-plasma-host-", dir=BIN_DIR)
    os.close(fd)
    try:
        shutil.copy2(built, tmp_name)
        os.chmod(tmp_name, 0o755)
        os.replace(tmp_name, BINARY)
    finally:
        Path(tmp_name).unlink(missing_ok=True)
    subprocess.run([sys.executable, str(SCRIPT_DIR / "wallpaper-sync.py"), "install"], check=True)
    return 0


def build_and_install() -> int:
    r = subprocess.run(
        ["cmake", "-S", str(SOURCE_DIR), "-B", str(BUILD_DIR), "-DBUILD_TESTING=OFF"],
        check=False,
    )
    if r.returncode != 0:
        return r.returncode
    r = subprocess.run(
        ["cmake", "--build", str(BUILD_DIR), f"-j{os.cpu_count() or 4}"],
        check=False,
    )
    if r.returncode != 0:
        return r.returncode
    return install_binary()


def build_session_env(base_env: dict[str, str]) -> dict[str, str]:
    """Build bwm-plasma-host --session env from Hyprland's live child environment.

    Capture BWM_R4_LAUNCH_CONTEXT from that live session environment (never from
    whichever terminal, menu or shell invoked `plasma-host.py start`), so apps
    launched from the task manager inherit Hyprland's real skin/user variables
    (QT_QPA_PLATFORMTHEME, XDG_CONFIG_DIRS, QT_PLUGIN_PATH, QT_QPA_GENERIC_PLUGINS…).
    """
    session_env = dict(base_env)
    for key in list(session_env):
        if key.startswith(("BWM_R4_", "BWM_R5_")) or key in ("BWM_SKIN_SWITCH", "WAYLAND_SOCKET"):
            session_env.pop(key, None)

    xdg_config = str(Path(session_env.get("XDG_CONFIG_HOME") or (Path.home() / ".config")).resolve())
    kdedefaults = str(Path(xdg_config) / "kdedefaults")
    runtime_dir = session_env.get("XDG_RUNTIME_DIR") or str(RUNTIME_DIR)

    dirs = [p for p in (session_env.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":") if p and p != kdedefaults]
    host_config_dirs = ":".join([kdedefaults, *dirs])

    host_env = dict(session_env)
    # KI18n selecciona el catálogo al arrancar. Las aplicaciones lanzadas desde el panel
    # siguen heredando la sesión original capturada por native_launch.
    common_scripts = str(SCRIPT_DIR.parents[2] / "scripts")
    if common_scripts not in sys.path:
        sys.path.insert(0, common_scripts)
    from bwm_language import language_preference
    language = language_preference(Path(xdg_config))
    if language != "auto":
        host_env["LANGUAGE"] = language
    host_env["QT_QPA_PLATFORM"] = "wayland"
    host_env["QT_QPA_PLATFORMTHEME"] = "kde"
    host_env["XDG_CONFIG_DIRS"] = host_config_dirs
    host_env["BWM_R4_TASK_ACTIONS"] = "1"
    host_env["BWM_R4_TASK_RUNTIME"] = runtime_dir
    host_env["BWM_R4_TASK_CONFIG"] = xdg_config
    host_env["BWM_R4_TASK_THUMBNAILS"] = "1"
    host_env["BWM_R4_DESKTOP_ACTIONS"] = "1"
    host_env["BWM_R4_DESKTOP_RUNTIME"] = runtime_dir
    host_env["BWM_R4_DESKTOP_CONFIG"] = xdg_config
    host_env["BWM_R5_HYPR_RUNTIME"] = runtime_dir

    if str(SCRIPT_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPT_DIR))
    import native_launch

    host_env[native_launch.VARIABLE] = native_launch.capture(session_env)
    return host_env


def exec_session() -> int:
    """Entry point spawned directly by Hyprland: capture live env and exec host."""
    if not BINARY.is_file() or not os.access(BINARY, os.X_OK):
        print(f"No existe el binario del anfitrión de Plasma: {BINARY}", file=sys.stderr)
        return 1
    host_env = build_session_env(os.environ)
    os.execve(str(BINARY), [str(BINARY), "--session"], host_env)
    return 1


def start_host(force: bool = False) -> int:
    prof = os.environ.get("BWM_PROFILE") == "1"
    t0 = time.monotonic()
    tl = t0
    def _p(lbl: str):
        nonlocal tl
        if prof:
            now = time.monotonic()
            print(f"[BWM_PROFILE]     host.{lbl:22s}: +{(now-tl)*1000:6.1f} ms (sum {(now-t0)*1000:6.1f} ms)", file=sys.stderr)
            tl = now

    if not force and not native_host_enabled():
        return 0
    if current_skin() != "plasma":
        return 0
    if not BINARY.is_file() or not os.access(BINARY, os.X_OK):
        return 0
    wp_plugin_target = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "plasma/wallpapers/org.bwm.video"
    wp_plugin_source = SCRIPT_DIR.parent / "share/plasma/wallpapers/org.bwm.video"
    if not (wp_plugin_target.is_symlink() and wp_plugin_target.resolve() == wp_plugin_source):
        subprocess.run([sys.executable, str(SCRIPT_DIR / "wallpaper-sync.py"), "install"], check=True)
    tray_ready = ensure_tray_watcher(async_reregister=True)
    _p("pre+tray")
    if find_running_pids():
        notify_quickshell_host(True)
        subprocess.run([sys.executable, str(SCRIPT_DIR / "wallpaper-sync.py"), "resume"], check=False, timeout=10)
        return 0

    STATE_DIR.mkdir(parents=True, exist_ok=True)
    READY_FILE.unlink(missing_ok=True)
    if os.environ.get("BWM_SKIN_SWITCH") != "1":
        notify_quickshell_host(True)
    _p("notify-qs")

    if str(SCRIPT_DIR.parents[2] / "scripts") not in sys.path:
        common_scripts = str(SCRIPT_DIR.parents[2] / "scripts")
    if common_scripts not in sys.path:
        sys.path.insert(0, common_scripts)
    import bwm_session
    # A durable session process must belong to Hyprland's scope and inherit Hyprland's
    # live environment, never the stale/login-shell environment of whoever called `start`.
    # `exec-session` runs inside Hyprland's child environment, captures BWM_R4_LAUNCH_CONTEXT
    # from there, and execs `bwm-plasma-host --session` in place.
    command = [
        "env", "-u", "BWM_SKIN_SWITCH", "-u", "WAYLAND_SOCKET",
        sys.executable, str(Path(__file__).resolve()), "exec-session",
    ]
    if not bwm_session.spawn(command, str(LOG_FILE), allow_fallback=False):
        notify_quickshell_host(False)
        print("No se pudo iniciar el anfitrión de Plasma desde Hyprland.", file=sys.stderr)
        return 1
    _p("spawn")

    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        ready = ready_pid()
        if ready is not None:
            _p("ready-wait")
            PID_FILE.write_text(f"{ready}\n")
            if not tray_ready:
                ensure_tray_watcher(async_reregister=True)
                _p("tray-post")
            release_quickshell_notifications_if_held(bwm_session)
            _p("release-qs-notif")
            pending_wp = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "bwm-plasma-host/wallpaper-request.json"
            if pending_wp.is_file():
                subprocess.run([sys.executable, str(SCRIPT_DIR / "wallpaper-sync.py"), "resume"], check=False, timeout=10)
            else:
                subprocess.Popen(
                    [sys.executable, str(SCRIPT_DIR / "wallpaper-sync.py"), "resume"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
                )
            _p("wp-resume")
            return 0
        time.sleep(0.02)
    stop_host()
    print(f"El anfitrión de Plasma no confirmó el arranque; consulta {LOG_FILE}.", file=sys.stderr)
    return 1


def release_quickshell_notifications_if_held(bwm_session) -> None:
    """Quickshell's NotificationServer holds org.freedesktop.Notifications for the
    lifetime of the process. If it took the name during fallback/boot, restart
    Quickshell cleanly now that bwm-plasma-host is ready so NotificationHost's
    QDBusServiceWatcher claims the name immediately."""
    owner = tray_call(
        "call", "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
        "GetConnectionUnixProcessID", "s", "org.freedesktop.Notifications",
    )
    if owner is None or owner.returncode != 0:
        return
    parts = owner.stdout.strip().split()
    if len(parts) != 2 or parts[0] != "u":
        return
    try:
        owner_pid = int(parts[1])
    except ValueError:
        return
    running = bwm_session.shell_instances()
    if not any(inst["pid"] == owner_pid for inst in running):
        return
    for inst in running:
        try:
            os.kill(inst["pid"], signal.SIGTERM)
        except ProcessLookupError:
            pass
    for _ in range(40):
        if not any(Path(f"/proc/{inst['pid']}").exists() for inst in running):
            break
        time.sleep(0.05)
    else:
        return
    # Give NotificationHost's QDBusServiceWatcher a moment to claim the freed name
    # before starting the replacement Quickshell instance.
    for _ in range(20):
        st = host_ctl("notifications-status")
        if st and '"valid":true' in st:
            break
        time.sleep(0.05)
    bwm_session.start_shell()


def stop_host() -> int:
    pids = find_running_pids()
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline and any(is_host_pid(p) for p in pids):
        time.sleep(0.02)
    for pid in pids:
        if is_host_pid(pid):
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    PID_FILE.unlink(missing_ok=True)
    READY_FILE.unlink(missing_ok=True)
    (RUNTIME_DIR / "bwm-plasma-dnd").unlink(missing_ok=True)
    # Durante un cambio de skin no activar el fallback de notificaciones en Quickshell:
    # si lo hacemos antes de recargar la nueva skin, Quickshell secuestra
    # org.freedesktop.Notifications y obliga a matar y reiniciar todo el shell.
    if os.environ.get("BWM_SKIN_SWITCH") != "1":
        notify_quickshell_host(False)
    return 0


def status_host() -> int:
    pids = find_running_pids()
    info = {
        "binary": str(BINARY),
        "installed": BINARY.is_file() and os.access(BINARY, os.X_OK),
        "enabled": native_host_enabled(),
        "running": bool(pids),
        "pid": pids[0] if pids else None,
        "ready": ready_pid() in pids,
    }
    print(json.dumps(info, indent=2))
    return 0


def notify_quickshell_host(active: bool) -> None:
    """Tell Quickshell whether the native Plasma host is taking or releasing D-Bus services."""
    try:
        subprocess.run(
            ["quickshell", "-c", "ii", "ipc", "call", "bwmNotifications", "setNativeHost",
             "true" if active else "false"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1.5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        pass


def host_ctl(command: str) -> str | None:
    import socket as _socket

    if ready_pid() is None:
        return None
    sock_path = RUNTIME_DIR / "bwm-plasma-host.sock"
    if not sock_path.exists():
        return None
    try:
        with _socket.socket(_socket.AF_UNIX, _socket.SOCK_STREAM) as s:
            s.settimeout(1.5)
            s.connect(str(sock_path))
            s.sendall((command + "\n").encode("utf-8"))
            chunks = []
            while True:
                data = s.recv(4096)
                if not data:
                    break
                chunks.append(data)
                if b"\n" in data:
                    break
            return b"".join(chunks).decode("utf-8", "ignore").strip()
    except OSError:
        return None


def toggle_launcher() -> int:
    desc = ""
    try:
        out = subprocess.run(
            ["hyprctl", "-j", "monitors"],
            capture_output=True, text=True, timeout=1.5,
        )
        if out.returncode == 0:
            for mon in json.loads(out.stdout):
                if mon.get("focused"):
                    desc = str(mon.get("description", "")).strip()
                    break
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    reply = host_ctl(f"toggle-launcher {desc}" if desc else "toggle-launcher")
    return 0 if reply == "ok" else 1


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "status"
    if cmd == "build":
        return build_and_install()
    if cmd == "install":
        return install_binary()
    if cmd == "start":
        return start_host(force="--force" in argv[1:])
    if cmd == "exec-session":
        return exec_session()
    if cmd == "stop":
        return stop_host()
    if cmd == "reregister-sni":
        _reregister_sni_clients()
        return 0
    if cmd == "status":
        return status_host()
    if cmd == "ready":
        return 0 if ready_pid() is not None else 1
    if cmd == "toggle-launcher":
        return toggle_launcher()
    if cmd in ("dnd-status", "dnd-toggle", "notifications-status", "notifications-claim", "wallpaper-status"):
        reply = host_ctl(cmd)
        if reply is None:
            return 1
        print(reply)
        return 0
    if cmd == "dnd-set" and len(argv) >= 2 and argv[1] in ("true", "false", "1", "0"):
        reply = host_ctl(f"dnd-set {argv[1]}")
        if reply is None:
            return 1
        print(reply)
        return 0
    print(
        "Uso: plasma-host.py build|install|start|stop|status|ready|toggle-launcher|"
        "dnd-status|dnd-toggle|dnd-set true|false|notifications-status|notifications-claim",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
