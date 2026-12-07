# SPDX-License-Identifier: GPL-2.0-or-later
"""Native app routing and skin visibility, with isolated XDG roots."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "config/hypr/skins/plasma/scripts"


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), SCRIPTS / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SystemMonitorTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        environment = patch.dict(os.environ, XDG_DATA_HOME=str(self.root / "data"),
                                 XDG_CONFIG_HOME=str(self.root / "config"),
                                 XDG_DATA_DIRS=str(self.root / "system"))
        environment.start()
        self.addCleanup(environment.stop)
        self.monitor = load("system-monitor")
        prepare = patch.object(self.monitor, "prepare_sensors")
        prepare.start()
        self.addCleanup(prepare.stop)
        self.source = self.monitor.prefix() / "share/applications" / self.monitor.DESKTOP
        self.source.parent.mkdir(parents=True)
        self.source.write_text('''[Desktop Entry]
Name=System Monitor
Name[es]=Monitor del sistema
Exec=plasma-systemmonitor
Icon=utilities-system-monitor
X-KDE-Shortcuts=Meta+Esc
Actions=Processes;
[Desktop Action Processes]
Name=Processes
Exec=plasma-systemmonitor --page-id processes.page
''')
        self.binary = self.monitor.prefix() / "bin/plasma-systemmonitor"
        self.binary.parent.mkdir(parents=True)
        self.binary.write_text("#!/bin/sh\n")
        self.binary.chmod(0o755)
        which = patch.object(self.monitor.shutil, "which", return_value=None)
        which.start()
        self.addCleanup(which.stop)
        self.config = self.root / "config/illogical-impulse/config.json"
        self.config.parent.mkdir(parents=True)
        self.set_skin("plasma")

    def set_skin(self, skin):
        self.config.write_text(json.dumps({"appearance": {"bwmTheme": skin}, "apps": {"taskManager": "user-choice"}}))

    def test_native_entries_follow_skin_and_keep_translations_actions_and_user_defaults(self):
        original = self.config.read_bytes()
        for skin, hidden in (("plasma", "false"), ("retro", "true"), ("default", "true"), ("plasma", "false")):
            self.monitor.sync(skin)
            for folder in ("applications", "kglobalaccel"):
                text = (self.monitor.data_home() / folder / self.monitor.DESKTOP).read_text()
                self.assertIn("Hidden=" + hidden, text)
                self.assertIn("Name[es]=Monitor del sistema", text)
                self.assertIn("X-KDE-Shortcuts=Meta+Esc", text)
                self.assertIn("launch --page-id processes.page", text)
            self.assertEqual(self.config.read_bytes(), original)

    def test_sync_is_idempotent(self):
        self.monitor.sync()
        path = self.monitor.data_home() / "applications" / self.monitor.DESKTOP
        before = path.stat().st_ino
        self.monitor.sync()
        self.assertEqual(path.stat().st_ino, before)

    def test_cached_launch_is_blocked_outside_breeze(self):
        with patch.object(self.monitor.os, "execv") as execute:
            for skin in ("retro", "default"):
                self.set_skin(skin)
                self.assertEqual(self.monitor.launch([]), 1)
            self.config.write_text("invalid config")
            self.assertEqual(self.monitor.launch([]), 1)
            execute.assert_not_called()

    def test_native_launch_preserves_arguments_and_scopes_private_resources(self):
        with patch.object(self.monitor.os, "execv") as execute, patch.dict(os.environ, BWM_SKIN_SWITCH="1"):
            self.monitor.launch(["--page-id", "processes.page"])
            execute.assert_called_once_with(str(self.binary), [str(self.binary), "--page-id", "processes.page"])
            self.assertEqual(os.environ["XDG_DATA_DIRS"].split(":")[0], str(self.monitor.prefix() / "share"))
            self.assertNotIn("BWM_SKIN_SWITCH", os.environ)

    def test_distro_package_takes_precedence_without_injecting_private_modules(self):
        source = self.root / "system/applications" / self.monitor.DESKTOP
        source.parent.mkdir(parents=True)
        source.write_text(self.source.read_text())
        with patch.object(self.monitor.shutil, "which", return_value="/usr/bin/plasma-systemmonitor"), patch.object(self.monitor.os, "execv") as execute:
            data_dirs = os.environ["XDG_DATA_DIRS"]
            self.monitor.launch([])
            execute.assert_called_once_with("/usr/bin/plasma-systemmonitor", ["/usr/bin/plasma-systemmonitor"])
            self.assertEqual(os.environ["XDG_DATA_DIRS"], data_dirs)

    def test_missing_package_masks_a_previous_entry(self):
        self.monitor.sync()
        self.binary.unlink()
        self.assertFalse(self.monitor.sync())
        self.assertIn("Hidden=true", (self.monitor.data_home() / "applications" / self.monitor.DESKTOP).read_text())

    def test_skin_changed_while_waiting_for_sensors_does_not_launch(self):
        with patch.object(self.monitor, "current_skin", side_effect=["plasma", "retro"]), patch.object(self.monitor.os, "execv") as execute:
            self.assertEqual(self.monitor.launch([]), 1)
            execute.assert_not_called()

    def test_grouping_assets_take_precedence_and_are_scoped_to_the_monitor(self):
        integration = self.monitor.data_home() / 'bwm/system-monitor-integration'
        integration.mkdir(parents=True)
        (integration / 'grouping.json').write_text('{"version":1}')
        with patch.object(self.monitor.os, 'execv') as execute, patch.object(self.monitor.socket, 'socket', side_effect=OSError):
            self.monitor.launch([])
            execute.assert_called_once()
            roots = os.environ['XDG_DATA_DIRS'].split(':')
            self.assertEqual(roots[:2], [str(integration / 'share'), str(self.monitor.prefix() / 'share')])
            self.assertTrue(os.environ['QML_IMPORT_PATH'].startswith(str(integration / 'lib/qt6/qml')))
            self.assertNotIn('BWM_MONITOR_COMPOSITOR_PID', os.environ)

    def test_lifecycle_keeps_existing_panel_hook_and_updates_only_after_transition(self):
        lifecycle = load("skin-session")
        panel = unittest.mock.Mock()
        panel.main.return_value = 0
        monitor = unittest.mock.Mock()
        with patch.object(lifecycle, "load", side_effect=lambda name: panel if name == "panel-session" else monitor):
            self.assertEqual(lifecycle.main(["event", "before", "plasma", "retro"]), 0)
            monitor.sync.assert_not_called()
            self.assertEqual(lifecycle.main(["event", "after", "plasma", "retro"]), 0)
            monitor.sync.assert_called_once_with("retro")
            self.assertEqual(panel.main.call_count, 2)


class SensorBootstrapTest(unittest.TestCase):
    def setUp(self):
        self.monitor = load("system-monitor")
        self.clock = 0
        def sleep(seconds):
            self.clock += seconds
        for fake in (patch.object(self.monitor.shutil, "which", return_value="/usr/bin/busctl"),
                     patch.object(self.monitor.time, "monotonic", side_effect=lambda: self.clock),
                     patch.object(self.monitor.time, "sleep", side_effect=sleep)):
            fake.start()
            self.addCleanup(fake.stop)

    def reply(self, sensors):
        return unittest.mock.Mock(returncode=0, stdout=json.dumps({"data": [dict.fromkeys(sensors)]}))

    def test_cold_daemon_waits_for_connected_interface_discovery(self):
        early = self.reply(["cpu/all/usage", "network/all/download"])
        ready = self.reply(["cpu/all/usage", "network/all/download", "network/test0/download"])
        with patch.object(self.monitor, "active_network_interfaces", return_value={"test0"}), patch.object(self.monitor.subprocess, "run", side_effect=[early, early, ready]) as run:
            self.monitor.prepare_sensors()
            self.assertEqual(run.call_count, 3)
            self.assertAlmostEqual(self.clock, 0.2)
            self.assertIn("org.kde.ksystemstats1", run.call_args.args[0])

    def test_ready_or_offline_daemon_does_not_delay_opening(self):
        for interfaces in ({"test0"}, set()):
            with patch.object(self.monitor, "active_network_interfaces", return_value=interfaces), patch.object(self.monitor.subprocess, "run", return_value=self.reply(["network/test0/download"])) as run:
                self.monitor.prepare_sensors()
                self.assertEqual(run.call_count, 1)
                self.assertEqual(self.clock, 0)

    def test_missing_backend_is_bounded_and_keeps_native_diagnostic(self):
        with patch.object(self.monitor, "active_network_interfaces", return_value={"test0"}), patch.object(self.monitor.subprocess, "run", return_value=self.reply(["network/all/download"])), patch("sys.stderr") as stderr:
            self.monitor.prepare_sensors()
            self.assertAlmostEqual(self.clock, 2)
            self.assertIn("diagnóstico nativo", "".join(c.args[0] for c in stderr.write.call_args_list))


if __name__ == "__main__":
    unittest.main()
