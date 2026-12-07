"""window-guard: un monitor que vuelve en negro (swww muestra un color) recibe otra vez el fondo."""
import importlib.util
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / 'config/hypr/scripts/window-guard.py'
spec = importlib.util.spec_from_file_location('window_guard', SCRIPT)
wg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wg)

QUERY = (": DP-1: 3840x2160, scale: 1, currently displaying: image: /w.jpg\n"
         ": DP-2: 2560x1440, scale: 1, currently displaying: color: 000000\n")


class WallpaperTest(unittest.TestCase):
    def setUp(self):
        ready = mock.patch.object(wg.bwm_wallpaper, 'native_plasma_ready', return_value=False)
        ready.start()
        self.addCleanup(ready.stop)

    def test_native_host_does_not_repaint_swww(self):
        with mock.patch.object(wg.bwm_wallpaper, 'native_plasma_ready', return_value=True), mock.patch.object(wg.subprocess, 'run') as run:
            wg.restore_wallpapers()
            run.assert_not_called()

    def test_black_outputs_only_color(self):
        with mock.patch.object(wg.subprocess, 'run', return_value=mock.Mock(stdout=QUERY)):
            self.assertEqual(wg.black_outputs(), ['DP-2'])

    def test_restore_targets_black_output(self):
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            if cmd[:2] == ['pgrep', '-x']:
                return mock.Mock(returncode=1)
            return mock.Mock(stdout=QUERY if len(calls) < 3 else QUERY.replace('color: 000000', 'image: /w.jpg'))
        with mock.patch.object(wg, 'WALL_BIN', 'swww'), \
                mock.patch.object(wg, 'current_wallpaper', return_value='/w.jpg'), \
                mock.patch.object(wg.subprocess, 'run', side_effect=run), \
                mock.patch.object(wg.time, 'sleep'):
            wg.restore_wallpapers()
        img = [c for c in calls if c[1:2] == ['img']]
        self.assertEqual(len(img), 1)
        self.assertEqual(img[0][img[0].index('--outputs') + 1], 'DP-2')

    def test_video_wallpaper_is_left_alone(self):
        with mock.patch.object(wg, 'WALL_BIN', 'swww'), \
                mock.patch.object(wg.subprocess, 'run', return_value=mock.Mock(returncode=0)) as run:
            wg.restore_wallpapers()
        self.assertEqual(run.call_count, 1)  # sólo el pgrep de mpvpaper


class StaleEngineTests(unittest.TestCase):
    def run_guard(self, native, engine_running, busy=False):
        calls = []
        def run(cmd, *a, **k):
            calls.append(cmd)
            return mock.Mock(returncode=0)
        with mock.patch.object(wg.bwm_wallpaper, 'native_plasma_ready', return_value=native), \
                mock.patch.object(wg, 'wallpaper_engine_running', return_value=engine_running), \
                mock.patch.object(wg.bwm_session, 'theme_manager_busy', return_value=busy), \
                mock.patch.object(wg, 'black_outputs', return_value=[]), \
                mock.patch.object(wg.subprocess, 'run', side_effect=run):
            wg.keep_wallpaper(checks=1, sleep=lambda _: None)
        return [c for c in calls if c[-1] == 'stop-stale']

    def test_late_engine_over_native_desktop_is_stopped(self):
        self.assertEqual(len(self.run_guard(native=True, engine_running=True)), 1)

    def test_nothing_to_stop_or_switch_in_progress(self):
        self.assertEqual(self.run_guard(native=True, engine_running=False), [])
        self.assertEqual(self.run_guard(native=True, engine_running=True, busy=True), [])
        self.assertEqual(self.run_guard(native=False, engine_running=True), [])


if __name__ == '__main__':
    unittest.main()


class MonitorUpdateSerializationTests(unittest.TestCase):
    def test_monitor_updates_run_one_at_a_time_and_coalesce(self):
        import threading
        import time
        active, peak, calls = [0], [0], []
        gate = threading.Event()

        def slow(added=False):
            active[0] += 1
            peak[0] = max(peak[0], active[0])
            calls.append(added)
            gate.wait(1)
            time.sleep(0.02)
            active[0] -= 1

        with mock.patch.object(wg, 'on_monitors_changed', side_effect=slow):
            self.assertTrue(wg.request_monitor_update(False))
            time.sleep(0.05)
            started = [wg.request_monitor_update(i == 3) for i in range(5)]
            self.assertEqual(started, [False] * 5)  # ya hay un hilo: sólo se apunta
            gate.set()
            for _ in range(100):
                if not wg._monitor_state['running']:
                    break
                time.sleep(0.02)
        self.assertEqual(peak[0], 1)
        self.assertEqual(calls, [False, True])  # cinco avisos agrupados en una pasada
