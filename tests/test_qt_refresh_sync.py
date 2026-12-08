"""Tests for Qt high-Hz refresh sync plugin wiring and bwm-host-ctl fast IPC."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
HOST_CTL = ROOT / "build/bwm-host-ctl/bwm-host-ctl"


@unittest.skipUnless(shutil.which("lua"), "Lua is required")
class QtRefreshSyncEnvironmentTest(unittest.TestCase):
    def test_refresh_sync_loads_across_all_skins_and_preserves_user_plugins(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            refresh = data / "bwm/plugins/generic/libbwmrefreshsync.so"
            style = data / "bwm/plugins/generic/libbwmstylesync.so"
            refresh.parent.mkdir(parents=True)
            refresh.touch()
            style.touch()
            script = f"""
                package.path = {json.dumps(str(ROOT / "config/hypr/?.lua"))} .. ';' .. package.path
                local env = {{
                    HOME = {json.dumps(str(data))},
                    XDG_DATA_HOME = {json.dumps(str(data))},
                    QT_PLUGIN_PATH = '/user/plugins',
                    QT_QPA_GENERIC_PLUGINS = 'userplugin',
                }}
                os.getenv = function(key) return env[key] end
                hl = {{ env = function(key, value) env[key] = value end }}
                package.loaded['modules.theme'] = {{ name = 'plasma' }}
                local module = {json.dumps(str(ROOT / "config/hypr/modules/environment.lua"))}
                dofile(module)
                assert(env.QT_PLUGIN_PATH == '/user/plugins:' .. env.XDG_DATA_HOME .. '/bwm/plugins')
                assert(env.QT_QPA_GENERIC_PLUGINS == 'userplugin,bwmstylesync,bwmrefreshsync')
                -- Reload must not duplicate entries
                dofile(module)
                assert(env.QT_QPA_GENERIC_PLUGINS == 'userplugin,bwmstylesync,bwmrefreshsync')
                -- Other skins drop bwmstylesync but keep bwmrefreshsync
                for _, skin in ipairs({{'retro', 'default'}}) do
                    package.loaded['modules.theme'].name = skin
                    dofile(module)
                    assert(env.QT_PLUGIN_PATH == '/user/plugins:' .. env.XDG_DATA_HOME .. '/bwm/plugins')
                    assert(env.QT_QPA_GENERIC_PLUGINS == 'userplugin,bwmrefreshsync')
                end
                -- Removing the plugin restores original user plugins cleanly
                os.remove({json.dumps(str(refresh))})
                dofile(module)
                assert(env.QT_PLUGIN_PATH == '/user/plugins')
                assert(env.QT_QPA_GENERIC_PLUGINS == 'userplugin')
            """
            reply = subprocess.run(["lua", "-"], input=script, text=True, capture_output=True)
            self.assertEqual(reply.returncode, 0, reply.stderr)


@unittest.skipUnless(HOST_CTL.is_file(), "bwm-host-ctl binary must be built")
class BwmHostCtlTest(unittest.TestCase):
    def test_toggle_launcher_reads_focused_monitor_and_sends_command(self):
        with tempfile.TemporaryDirectory() as runtime_dir:
            runtime = Path(runtime_dir)
            sig = "test_sig"
            hypr_dir = runtime / "hypr" / sig
            hypr_dir.mkdir(parents=True)
            hypr_sock_path = hypr_dir / ".socket.sock"
            host_sock_path = runtime / "bwm-plasma-host.sock"

            received = []

            def hypr_server():
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as srv:
                    srv.bind(str(hypr_sock_path))
                    srv.listen(1)
                    srv.settimeout(3.0)
                    conn, _ = srv.accept()
                    with conn:
                        req = conn.recv(1024)
                        received.append(("hypr", req.decode()))
                        payload = json.dumps([
                            {"name": "DP-2", "description": "LG 4K", "focused": False},
                            {"name": "DP-3", "description": "MSI MAG 274Q", "focused": True},
                        ]).encode()
                        conn.sendall(payload)

            def host_server():
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as srv:
                    srv.bind(str(host_sock_path))
                    srv.listen(1)
                    srv.settimeout(3.0)
                    conn, _ = srv.accept()
                    with conn:
                        cmd = conn.recv(1024).decode().strip()
                        received.append(("host", cmd))
                        conn.sendall(b"ok\n")

            t1 = threading.Thread(target=hypr_server, daemon=True)
            t2 = threading.Thread(target=host_server, daemon=True)
            t1.start()
            t2.start()

            env = {**os.environ, "XDG_RUNTIME_DIR": runtime_dir, "HYPRLAND_INSTANCE_SIGNATURE": sig}
            res = subprocess.run([str(HOST_CTL), "toggle-launcher"], env=env, capture_output=True, text=True, timeout=3)
            t1.join(timeout=3)
            t2.join(timeout=3)

            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn(("hypr", "j/monitors"), received)
            self.assertIn(("host", "toggle-launcher MSI MAG 274Q"), received)

    def test_send_command(self):
        with tempfile.TemporaryDirectory() as runtime_dir:
            host_sock_path = Path(runtime_dir) / "bwm-plasma-host.sock"
            seen = []

            def host_server():
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as srv:
                    srv.bind(str(host_sock_path))
                    srv.listen(1)
                    srv.settimeout(3.0)
                    conn, _ = srv.accept()
                    with conn:
                        seen.append(conn.recv(1024).decode().strip())
                        conn.sendall(b"ok\n")

            t = threading.Thread(target=host_server, daemon=True)
            t.start()
            env = {**os.environ, "XDG_RUNTIME_DIR": runtime_dir}
            res = subprocess.run([str(HOST_CTL), "send", "overview-toggle", "overview"],
                                 env=env, capture_output=True, text=True, timeout=3)
            t.join(timeout=3)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(seen, ["overview-toggle overview"])


if __name__ == "__main__":
    unittest.main()
