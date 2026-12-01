"""A KDE helper process is only a conflict when it owns a BWM service."""
import importlib.util
from pathlib import Path
import subprocess
import unittest
from unittest import mock

spec = importlib.util.spec_from_file_location('shell_conflicts', Path(__file__).resolve().parents[1] / 'config/hypr/scripts/bwm-shell-conflicts.py')
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)


class ShellConflictsTest(unittest.TestCase):
    def owner(self, name):
        process = mock.MagicMock()
        process.stat.return_value.st_uid = helper.os.getuid()
        process.__truediv__.return_value.resolve.return_value.name = name
        root = mock.MagicMock()
        root.__truediv__.return_value = process
        return mock.patch.object(helper, 'Path', return_value=root)

    def test_harmless_kded_is_not_detected_from_process_presence(self):
        with mock.patch.object(helper.subprocess, 'run', side_effect=subprocess.CalledProcessError(1, 'busctl')):
            self.assertIsNone(helper.conflict('trays'))

    def test_kded_with_watcher_name_is_a_conflict_even_if_object_is_stale(self):
        with self.owner('kded6'), mock.patch.object(helper.subprocess, 'run', return_value=mock.Mock(stdout='u 123\n')):
            self.assertEqual(helper.conflict('trays'), {'pid': 123, 'name': 'kded6'})

    def test_functional_kde_registry_is_not_a_competing_tray_host(self):
        responses = [mock.Mock(stdout='u 123\n'), mock.Mock(returncode=0, stdout='as 1 ":1.42/StatusNotifierItem"')]
        with self.owner('kded6'), mock.patch.object(helper.subprocess, 'run', side_effect=responses):
            self.assertIsNone(helper.conflict('trays'))

    def test_malformed_watcher_reply_does_not_hide_a_conflict(self):
        responses = [mock.Mock(stdout='u 123\n'), mock.Mock(returncode=0, stdout='as 2 "one"')]
        with self.owner('kded6'), mock.patch.object(helper.subprocess, 'run', side_effect=responses):
            self.assertEqual(helper.conflict('trays'), {'pid': 123, 'name': 'kded6'})

    def test_our_shell_and_notification_owner_are_not_conflicts(self):
        for name in ('quickshell', 'swaync'):
            with self.owner(name), mock.patch.object(helper.subprocess, 'run', return_value=mock.Mock(stdout='u 123\n')):
                self.assertIsNone(helper.conflict('trays'))
                self.assertIsNone(helper.conflict('notifications'))

    def test_resolution_rechecks_owner_and_targets_only_that_pid(self):
        owner = {'pid': 123, 'name': 'kded6'}
        with mock.patch.object(helper, 'conflict', return_value=owner), mock.patch.object(helper.os, 'kill') as kill:
            helper.resolve('trays')
            kill.assert_called_once_with(123, helper.signal.SIGTERM)
        with mock.patch.object(helper, 'conflict', side_effect=[owner, None]), mock.patch.object(helper.os, 'kill') as kill:
            helper.resolve('trays')
            kill.assert_not_called()


class StaleTrayTest(unittest.TestCase):
    def test_retire_only_missing_object_and_harmless_modules(self):
        owner = {'pid': 123, 'name': 'kded6'}
        probe = mock.Mock(returncode=1, stderr='No such object path')
        modules = mock.Mock(stdout='as 1 "ktimezoned"')
        with mock.patch.object(helper, 'conflict', side_effect=[owner, owner, None]), mock.patch.object(helper.subprocess, 'run', side_effect=[probe, modules]), mock.patch.object(helper.os, 'kill') as kill:
            self.assertTrue(helper.repair_stale_tray())
            kill.assert_called_once_with(123, helper.signal.SIGTERM)
        for active in ('as 1 "networkmanagement"', 'as 2 "ktimezoned" "other"'):
            with mock.patch.object(helper, 'conflict', return_value=owner), mock.patch.object(helper.subprocess, 'run', side_effect=[probe, mock.Mock(stdout=active)]), mock.patch.object(helper.os, 'kill') as kill:
                self.assertFalse(helper.repair_stale_tray())
                kill.assert_not_called()

    def test_working_watcher_is_never_automatically_stopped(self):
        with mock.patch.object(helper, 'conflict', return_value={'pid': 123, 'name': 'kded6'}), mock.patch.object(helper.subprocess, 'run', return_value=mock.Mock(returncode=0)), mock.patch.object(helper.os, 'kill') as kill:
            self.assertFalse(helper.repair_stale_tray())
            kill.assert_not_called()

    def test_activate_stale_kded_watcher_loads_module_without_killing_kded(self):
        owner = {'pid': 123, 'name': 'kded6'}
        probe = mock.Mock(returncode=1, stderr='No such object path')
        loaded = mock.Mock(returncode=0, stdout='b true\n')
        with mock.patch.object(helper, 'conflict', return_value=owner), \
             mock.patch.object(helper.subprocess, 'run', side_effect=[probe, loaded]), \
             mock.patch.object(helper, 'functional_tray_watcher', return_value=True), \
             mock.patch.object(helper.os, 'kill') as kill:
            self.assertTrue(helper.activate_stale_kded_watcher())
            kill.assert_not_called()
