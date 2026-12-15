"""Regresiones del cambio de skin: no interrumpir apps ni cambiar el foco sin necesidad."""
import importlib.util
import json
import tempfile
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / 'config/hypr/scripts'
sys.path.insert(0, str(SCRIPTS))
import bwm_transition
import bwm_windows
import bwm_omarchy

spec = importlib.util.spec_from_file_location('reload_spotify', SCRIPTS / 'reload-spotify.py')
spotify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(spotify)


class SkinSwitchTests(unittest.TestCase):
    def test_detached_hooks_inherit_policy_and_parent_recovers(self):
        previous = os.environ.get('BWM_SKIN_SWITCH')
        with bwm_transition.skin_change():
            self.assertTrue(bwm_transition.switching())
            with patch('subprocess.run') as run, patch('subprocess.Popen') as popen, patch('os.kill') as kill:
                self.assertFalse(bwm_omarchy.restart_app(lambda _: True, ['firefox']))
                bwm_omarchy.restart_firefox()
                bwm_omarchy.restart_steam()
                # El hook sí actualiza el tema. Aislar el límite que toca Spicetify y sus archivos.
                with patch.object(sys, 'argv', ['reload-spotify.py', '--skin', 'retro']), \
                        patch.object(spotify.bwm_spotify, 'sync') as sync:
                    self.assertEqual(spotify.main(), 0)
                    sync.assert_called_once_with(skin='retro', force=False)
                run.assert_not_called()
                popen.assert_not_called()
                kill.assert_not_called()
        self.assertEqual(os.environ.get('BWM_SKIN_SWITCH'), previous)

    def test_leaving_breeze_preserves_user_and_rule_tags(self):
        client = {'tags': ['user-rule', 'bwm-max-v', 'snapped', 'snapped_left', 'snapped_static*', 'omarchy-floating-workspace']}
        self.assertEqual(bwm_windows.skin_state_tags(client), ['bwm-max-v', 'snapped', 'snapped_left'])

    def test_unchanged_session_does_not_refocus_monitors(self):
        mon = {'name': 'test-output', 'description': 'test monitor', 'focused': True,
               'activeWorkspace': {'id': 3}}
        win = {'address': '0x1', 'pid': 17, 'workspace': {'id': 3}}
        snap = {'workspaces': {'test-output': 3}, 'focused_monitor': 'test-output',
                'window': '0x1', 'window_pid': 17, 'playing': []}
        values = {'monitors': [mon], 'clients': [win], 'activewindow': win}
        with patch.object(bwm_windows, 'hypr_json', side_effect=values.get), \
                patch.object(bwm_windows, 'dispatch') as dispatch, \
                patch.object(bwm_windows, 'mpris_playing', return_value=[]):
            bwm_windows.restore_focus(snap)
        dispatch.assert_called_once_with([])

    def test_reused_address_does_not_focus_another_workspace(self):
        mon = {'name': 'test-output', 'focused': True, 'activeWorkspace': {'id': 1}}
        reused = {'address': '0x1', 'pid': 99, 'workspace': {'id': 4}}
        snap = {'workspaces': {'test-output': 1}, 'focused_monitor': 'test-output',
                'window': '0x1', 'window_pid': 17, 'playing': []}
        values = {'monitors': [mon], 'clients': [reused], 'activewindow': {'address': '0x2'}}
        with patch.object(bwm_windows, 'hypr_json', side_effect=values.get), \
                patch.object(bwm_windows, 'dispatch') as dispatch, \
                patch.object(bwm_windows, 'mpris_playing', return_value=[]):
            bwm_windows.restore_focus(snap)
        dispatch.assert_called_once_with([])

    def test_stacking_keeps_fullscreen_and_hidden_workspaces_untouched(self):
        base = {'at': [0, 0], 'size': [1000, 700], 'pid': 1, 'monitor': 1,
                'mapped': True, 'floating': False}
        clients = [{**base, 'address': '0x1', 'workspace': {'id': 1}},
                   {**base, 'address': '0x2', 'workspace': {'id': 2}, 'fullscreen': 2},
                   {**base, 'address': '0x3', 'workspace': {'id': -98, 'name': 'special:minimized'}},
                   {**base, 'address': '0x4', 'workspace': {'id': -1}}]
        mon = {'id': 1, 'x': 0, 'y': 0, 'width': 1920, 'height': 1080, 'scale': 1}
        with patch.object(bwm_windows, 'hypr_json', return_value=[mon]), \
                patch.object(bwm_windows, 'titlebars', return_value={}), \
                patch.object(bwm_windows, 'dispatch') as dispatch:
            self.assertEqual(bwm_windows.float_in_place('plasma', clients), 1)
        lua = dispatch.call_args_list[0].args[0][0]
        self.assertIn("action = 'enable'", lua)
        self.assertIn('address:0x1', lua)
        self.assertNotIn('address:0x2', lua)
        self.assertNotIn('follow = true', lua)


class TraditionalGeometryTests(unittest.TestCase):
    def setUp(self):
        self.mon = {'id': 1, 'description': 'Stable monitor', 'x': 0, 'y': 0,
                    'width': 1920, 'height': 1080, 'scale': 1}
        self.client = {'address': '0x11', 'pid': 31, 'mapped': True, 'floating': True,
                       'monitor': 1, 'workspace': {'id': 3}, 'at': [250, 180], 'size': [800, 600]}
        self.borders = {'left': 4, 'top': 28, 'right': 4, 'bottom': 4}
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'geometry.json'
        for patcher in (patch.object(bwm_windows, 'traditional_cache', return_value=self.path),
                        patch.object(bwm_windows, 'process_generation', return_value='generation-one'),
                        patch.object(bwm_windows, 'hypr_json', return_value=[self.mon]),
                        patch.object(bwm_windows, 'titlebars', return_value={}),
                        patch.object(bwm_windows, 'decoration_extents', return_value=self.borders)):
            patcher.start(); self.addCleanup(patcher.stop)
        bwm_windows.remember_traditional('plasma', [self.client])
        self.saved = json.loads(self.path.read_text())

    def test_return_from_tiling_recovers_the_same_window_frame(self):
        tiled = dict(self.client, floating=False, at=[1000, 20], size=[600, 900])
        with patch.object(bwm_windows, 'dispatch') as dispatch:
            self.assertEqual(bwm_windows.float_in_place('plasma', [tiled]), 1)
        code = dispatch.call_args_list[0].args[0][0]
        self.assertIn('w.pid == 31', code)
        self.assertIn('x = 250, y = 180', code)
        self.assertIn('x = 800, y = 600', code)
        self.assertNotIn('workspace =', code)
        # The plugin may report a not-yet-synced frame right after re-enabling: keep the content.
        changed = dict(self.borders, top=34)
        self.assertEqual(bwm_windows.remembered_box(self.saved,tiled,self.mon,changed),(250,180,800,600))
        # Records from before content was saved still use the outer frame.
        legacy = {k: {f: v for f, v in item.items() if f not in ('content', 'borders')} for k, item in self.saved.items()}
        self.assertEqual(bwm_windows.remembered_box(legacy,tiled,self.mon,changed),(250,186,800,594))

    def test_reused_address_or_process_generation_is_never_restored(self):
        self.assertIsNone(bwm_windows.remembered_box(self.saved,dict(self.client,pid=99),self.mon,self.borders))
        with patch.object(bwm_windows, 'process_generation', return_value='generation-two'):
            self.assertIsNone(bwm_windows.remembered_box(self.saved,self.client,self.mon,self.borders))

    def test_other_workspace_keeps_frame_and_other_output_keeps_relative_position(self):
        moved = dict(self.client, workspace={'id': 4}, floating=False)
        self.assertEqual(bwm_windows.remembered_box(self.saved,moved,self.mon,self.borders),(250,180,800,600))
        other = dict(self.mon, id=2, description='Other', x=1920, width=1280, height=720)
        self.assertEqual(bwm_windows.remembered_box(self.saved,self.client,other,self.borders),(2170,116,800,600))
        self.assertEqual(bwm_windows.remembered_box(self.saved,self.client,dict(other,width=640),self.borders),(1924,116,632,600))

    def test_maximized_state_is_remembered_and_restored(self):
        maximized = dict(self.client, at=[4, 28], size=[1912, 1048], tags=['bwm-max-v', 'bwm-max-h', 'bwm-maximized', 'user-rule', 'snapped_static*'])
        bwm_windows.remember_traditional('plasma', [maximized])
        saved = json.loads(self.path.read_text())
        tiled = dict(maximized, floating=False, tags=[], at=[960, 0], size=[960, 1080])
        self.assertEqual(bwm_windows.remembered_tags(saved, tiled, self.mon), ['bwm-max-v', 'bwm-max-h', 'bwm-maximized'])
        self.assertEqual(bwm_windows.remembered_tags(saved, tiled, dict(self.mon, description='Other')), [])
        with patch.object(bwm_windows, 'dispatch') as dispatch:
            self.assertEqual(bwm_windows.float_in_place('plasma', [tiled]), 1)
        code = dispatch.call_args_list[0].args[0][0]
        self.assertIn('x = 4, y = 28', code)
        self.assertIn('"+bwm-max-v"', code)
        self.assertNotIn('user-rule', code)
        self.assertTrue(code.rstrip().endswith('end'))

    def test_window_floating_in_tiling_also_returns_to_its_breeze_frame(self):
        floating = dict(self.client, at=[10, 10], size=[400, 300])
        with patch.object(bwm_windows, 'dispatch') as dispatch:
            self.assertEqual(bwm_windows.float_in_place('plasma', [floating]), 1)
        self.assertIn('x = 250, y = 180', dispatch.call_args_list[0].args[0][0])
        unknown = dict(floating, address='0x99')
        with patch.object(bwm_windows, 'dispatch') as dispatch:
            self.assertEqual(bwm_windows.float_in_place('plasma', [unknown]), 0)

    def test_fullscreen_minimized_pinned_are_not_overwritten(self):
        for override in ({'fullscreen': 2},{'workspace': {'id': -98}},{'pinned': True}):
            client = dict(self.client,**override)
            self.assertIsNone(bwm_windows.remembered_box(self.saved,client,self.mon,self.borders))
            bwm_windows.remember_traditional('plasma',[client])
            self.assertEqual(json.loads(self.path.read_text()),{})


class LeaveTraditionalTests(unittest.TestCase):
    def test_every_window_returns_to_tiling_except_omarchy_floating_workspaces(self):
        spec = importlib.util.spec_from_file_location('bwm_theme_manager', SCRIPTS / 'bwm-theme-manager.py')
        manager = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(manager)
        base = {'mapped': True, 'floating': True, 'workspace': {'id': 1}, 'at': [0, 0], 'size': [800, 600], 'tags': []}
        clients = [dict(base, address='0x1', pid=1, **{'class': 'firefox-bin'}),
                   dict(base, address='0x2', pid=2, **{'class': 'steam'}, tags=['snapped', 'snapped_left']),
                   dict(base, address='0x3', pid=3, **{'class': 'kitty'}, tags=['omarchy-floating-workspace'])]
        calls = []
        def run(cmd, *a, **k):
            calls.append(cmd)
            class R: stdout = json.dumps(clients) if cmd[:2] == ['hyprctl', 'clients'] else '{"int": 0}'
            return R()
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(bwm_windows, 'traditional_cache', return_value=Path(tmp) / 'none.json'), \
                patch.object(bwm_windows, 'hypr_json', return_value=[]), \
                patch.object(manager.subprocess, 'run', side_effect=run):
            manager.sync_floating_windows('retro', 'plasma', clients)
        lua = next(c[2] for c in calls if c[:2] == ['hyprctl', 'dispatch'])
        self.assertIn('address:0x1', lua)
        self.assertIn('address:0x2', lua)
        self.assertIn('"-snapped_left"', lua)
        self.assertEqual(lua.count('action = "disable"'), 2)
        self.assertNotIn('address:0x3"); if win and win.pid == 3 then hl.dispatch(hl.dsp.window.float', lua)


class StackingAndTilingMemoryTests(unittest.TestCase):
    def setUp(self):
        self.mon = {'id': 1, 'description': 'Stable monitor', 'x': 0, 'y': 0,
                    'width': 1920, 'height': 1080, 'scale': 1}
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        root = Path(self.directory.name)
        self.state = {'clients': [], 'activewindow': {}}
        for patcher in (patch.object(bwm_windows, 'traditional_cache', side_effect=lambda key: root / f'{key}.json'),
                        patch.object(bwm_windows, 'process_generation', side_effect=lambda pid: f'gen-{pid}'),
                        patch.object(bwm_windows, 'hypr_json', side_effect=lambda what: [self.mon] if what == 'monitors' else self.state[what]),
                        patch.object(bwm_windows, 'titlebars', return_value={})):
            patcher.start(); self.addCleanup(patcher.stop)

    def win(self, addr, pid, **kw):
        base = {'address': addr, 'pid': pid, 'mapped': True, 'floating': True, 'monitor': 1,
                'workspace': {'id': 1}, 'at': [100 * pid, 100], 'size': [800, 600], 'tags': []}
        return {**base, **kw}

    @staticmethod
    def raised(blocks):
        return [b.split("address:")[1].split("'")[0] for b in blocks]

    def test_breeze_restores_stacking_with_new_windows_on_top(self):
        firefox, kate, vesktop = self.win('0x1', 1), self.win('0x2', 2), self.win('0x3', 3)
        self.state['activewindow'] = firefox
        # Hyprland lists clients bottom to top: Firefox was on top in Breeze.
        bwm_windows.remember_traditional('plasma', [kate, vesktop, firefox])
        newcomer = self.win('0x9', 9)
        self.state['clients'] = [firefox, kate, vesktop, newcomer]  # float order after re-floating
        saved = bwm_windows.read_memory('plasma')
        self.assertEqual(self.raised(bwm_windows.stacking_lua(saved, self.state['clients'], raise_new=True)),
                         ['0x2', '0x3', '0x1', '0x9'])
        # Focus moved to Kate meanwhile: the active window ends up on top, like activating it.
        self.state['activewindow'] = kate
        self.assertEqual(self.raised(bwm_windows.stacking_lua(saved, self.state['clients'], raise_new=False)),
                         ['0x3', '0x1', '0x2'])
        # A reopened window (new process start) keeps nothing.
        with patch.object(bwm_windows, 'process_generation', return_value='other'):
            self.assertEqual(bwm_windows.stacking_lua(saved, self.state['clients'], raise_new=False), [])

    def test_alt_q_float_survives_a_trip_through_breeze(self):
        floated = self.win('0x4', 4, at=[300, 200], size=[900, 500])
        tiled = self.win('0x5', 5, floating=False)
        retro_ws = self.win('0x6', 6, tags=['omarchy-floating-workspace'])
        self.state['activewindow'] = floated
        bwm_windows.remember_tiling([tiled, floated, retro_ws])
        self.assertEqual(set(bwm_windows.read_memory('tiling')), {'0x4'})
        in_breeze = dict(floated, at=[0, 28], size=[1920, 1052], tags=['bwm-max-v', 'bwm-max-h'])
        in_breeze_tiled = dict(tiled, floating=True)
        clients = [in_breeze_tiled, in_breeze]
        self.assertEqual(bwm_windows.tiling_float_ids(clients), {('0x4', 4)})
        self.state['clients'] = clients
        with patch.object(bwm_windows, 'dispatch') as dispatch:
            self.assertEqual(bwm_windows.restore_tiling_floats([in_breeze]), {('0x4', 4)})
        code = dispatch.call_args_list[0].args[0][0]
        self.assertIn("action = 'enable'", code)
        self.assertIn('x = 300, y = 200', code)
        self.assertIn('x = 900, y = 500', code)
        with patch.object(bwm_windows, 'process_generation', return_value='reopened'):
            self.assertEqual(bwm_windows.tiling_float_ids(clients), set())


if __name__ == '__main__':
    unittest.main()
