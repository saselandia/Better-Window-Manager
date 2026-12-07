"""Del escritorio tradicional al mosaico: posición, primer plano y tamaño (bwm_tile_plan)."""
import importlib.util
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / 'config/hypr/scripts'
sys.path.insert(0, str(SCRIPTS))
import bwm_tile_plan as tp
import bwm_windows

BOX = (0, 0, 2560, 1440)


def win(key, x, y, w, h, stack, tile=True):
    return {'key': key, 'rect': (x, y, w, h), 'stack': stack, 'tile': tile}


def leaves(tree):
    if isinstance(tree, dict):
        return leaves(tree['first']) + leaves(tree['second'])
    return [tree]


def regions(tree, region=(0.0, 0.0, 1.0, 1.0)):
    """Rectángulo final (0..1) de cada hoja, como lo repartiría dwindle."""
    if not isinstance(tree, dict):
        return {tree: region}
    x, y, w, h = region
    s = tree['share']
    if tree['axis'] == 'x':
        a, b = (x, y, w * s, h), (x + w * s, y, w * (1 - s), h)
    else:
        a, b = (x, y, w, h * s), (x, y + h * s, w, h * (1 - s))
    return {**regions(tree['first'], a), **regions(tree['second'], b)}


class PlanTests(unittest.TestCase):
    def setUp(self):
        # Breeze: dos pequeñas detrás arriba, una mediana abajo a la izquierda y una grande delante en medio
        self.wins = [win('topleft', 20, 30, 700, 450, 0), win('topright', 1840, 30, 700, 450, 1),
                     win('bottomleft', 20, 610, 1100, 780, 2), win('front', 640, 210, 1300, 1000, 3)]
        self.tree = tp.plan(self.wins, BOX, 2560 / 1440)
        self.rects = regions(self.tree)

    def test_every_window_gets_one_tile(self):
        self.assertEqual(sorted(leaves(self.tree)), sorted(w['key'] for w in self.wins))
        area = sum(w * h for _, _, w, h in self.rects.values())
        self.assertAlmostEqual(area, 1.0, places=6)

    def test_front_window_is_the_largest_tile(self):
        sizes = {k: w * h for k, (_, _, w, h) in self.rects.items()}
        self.assertEqual(max(sizes, key=sizes.get), 'front')
        self.assertGreater(sizes['front'], sizes['topleft'])
        self.assertGreater(sizes['front'], sizes['topright'])

    def test_tiles_keep_their_relative_positions(self):
        center = {k: (x + w / 2, y + h / 2) for k, (x, y, w, h) in self.rects.items()}
        self.assertLess(center['topleft'][0], center['front'][0])
        self.assertLess(center['topleft'][0], center['topright'][0])
        self.assertLess(center['topleft'][1], center['bottomleft'][1])
        self.assertLess(center['topright'][1], center['bottomleft'][1])
        self.assertLess(center['topleft'][0], 0.5)
        self.assertLess(center['topleft'][1], 0.5)

    def test_no_stretched_columns_or_strips_like_dwindle(self):
        # Breeze del usuario (MSI): Firefox delante y grande, Claude a la derecha, Antigravity
        # abajo a la izquierda y Kate tapada en medio. Antes: Kate 469×1388 y Antigravity 1428×364.
        wins = [win('kate', 646, 145, 1268, 1136, 0), win('claude', 1027, 108, 1631, 1168, 1),
                win('antigravity', 0, 206, 1554, 1052, 2), win('firefox', 249, 149, 2057, 1132, 3)]
        rects = regions(tp.plan(wins, BOX, 2560 / 1440))
        for key, (x, y, w, h) in rects.items():
            aspect = (w * 2560) / (h * 1440)
            self.assertTrue(0.7 <= aspect <= 2.1, (key, aspect))
        sizes = {k: w * h for k, (_, _, w, h) in rects.items()}
        self.assertEqual(max(sizes, key=sizes.get), 'firefox')
        for key, (x, y, w, h) in self.rects.items():
            aspect = (w * 2560) / (h * 1440)
            self.assertTrue(0.7 <= aspect <= 2.1, (key, aspect))

    def test_hidden_or_smaller_windows_get_smaller_tiles_but_stay_usable(self):
        weights = tp.weights(self.wins, BOX)
        self.assertGreater(weights['front'], weights['bottomleft'])
        self.assertGreater(weights['bottomleft'], weights['topleft'])
        for x, y, w, h in self.rects.values():
            self.assertGreaterEqual(min(w, h), 0.25)

    def test_occluded_window_shrinks_and_non_tiled_windows_only_cover(self):
        behind = [win('back', 500, 300, 1500, 900, 0), win('front', 600, 350, 1300, 800, 1)]
        weights = tp.weights(behind, BOX)
        self.assertLess(weights['back'], weights['front'])
        covered = [win('back', 500, 300, 1500, 900, 0), win('keeps-floating', 600, 350, 1300, 800, 1, tile=False)]
        self.assertEqual(set(tp.weights(covered, BOX)), {'back'})

    def test_axis_follows_the_shape_like_dwindle(self):
        # Una encima de otra en un monitor ancho: sin preserve_split dwindle parte lado a lado
        stacked = [win('up', 600, 30, 1300, 600, 0), win('down', 600, 760, 1300, 600, 1)]
        self.assertEqual(tp.plan(stacked, BOX, 2560 / 1440, free_axis=False)['axis'], 'x')
        # Con preserve_split también gana la forma (dos franjas de 2560×720 se estirarían): la de
        # arriba queda a la izquierda, primera, como abre dwindle
        tree = tp.plan(stacked, BOX, 2560 / 1440, free_axis=True)
        self.assertEqual((tree['axis'], tree['first']), ('x', 'up'))
        # En un monitor vertical sí van una encima de otra
        self.assertEqual(tp.plan(stacked, BOX, 1440 / 2560, free_axis=True)['axis'], 'y')

    def test_operations_split_an_already_placed_window(self):
        ops = tp.operations(self.tree)
        placed = {ops[0][0]}
        self.assertIsNone(ops[0][1])
        for new, target, axis, ratio, center in ops[1:]:
            self.assertIn(target, placed)
            self.assertNotIn(new, placed)
            self.assertTrue(0.1 <= ratio <= 1.9)
            self.assertTrue(all(0 <= c <= 1 for c in center))
            placed.add(new)
        self.assertEqual(placed, set(leaves(self.tree)))

    def test_lua_restores_options_cursor_and_focus(self):
        pids = {k: i + 10 for i, k in enumerate(leaves(self.tree))}
        options = {'force_split': 0, 'default_split_ratio': 1.0, 'split_width_multiplier': 1.0}
        lua = tp.lua_build([{'ops': tp.operations(self.tree), 'pids': pids}], options, True)
        self.assertTrue(lua.startswith('(function()') and lua.rstrip().endswith('end)()'))
        self.assertEqual(lua.count("action = 'disable'"), len(pids))
        self.assertIn('force_split = 0, default_split_ratio = 1.0, split_width_multiplier = 1.0', lua)
        self.assertIn('hl.dsp.cursor.move({ x = cursor.x, y = cursor.y })', lua)
        self.assertIn("first.layout.name == 'dwindle'", lua)  # otros layouts: sólo se quita la flotación
        without_preserve = tp.lua_build([{'ops': tp.operations(self.tree), 'pids': pids}], options, False)
        self.assertNotIn('split_width_multiplier = 100', without_preserve)


class PlanWorkspacesTests(unittest.TestCase):
    def test_workspaces_with_tiled_windows_use_the_simple_path(self):
        mon = {'id': 1, 'x': 0, 'y': 0, 'width': 2560, 'height': 1440, 'scale': 1, 'transform': 0}
        base = {'mapped': True, 'floating': True, 'monitor': 1, 'size': [800, 600]}
        clients = [dict(base, address='0x1', pid=1, workspace={'id': 1}, at=[0, 0]),
                   dict(base, address='0x2', pid=2, workspace={'id': 1}, at=[900, 0]),
                   dict(base, address='0x3', pid=3, workspace={'id': 2}, at=[0, 0]),
                   dict(base, address='0x4', pid=4, workspace={'id': 2}, at=[0, 0], floating=False)]
        tile = {('0x1', 1), ('0x2', 2), ('0x3', 3)}
        planned, handled = tp.plan_workspaces(clients, tile, [mon], True, 1.0)
        self.assertEqual(handled, {('0x1', 1), ('0x2', 2)})
        self.assertEqual(len(planned), 1)


class LeaveTraditionalPlanTests(unittest.TestCase):
    def test_leaving_breeze_builds_the_planned_tiling(self):
        spec = importlib.util.spec_from_file_location('bwm_theme_manager_plan', SCRIPTS / 'bwm-theme-manager.py')
        manager = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(manager)
        mon = {'id': 1, 'x': 0, 'y': 0, 'width': 2560, 'height': 1440, 'scale': 1, 'transform': 0}
        base = {'mapped': True, 'floating': True, 'monitor': 1, 'workspace': {'id': 3}, 'tags': []}
        clients = [dict(base, address='0x1', pid=1, at=[20, 30], size=[700, 450]),
                   dict(base, address='0x2', pid=2, at=[640, 210], size=[1300, 1000])]
        calls = []

        def run(cmd, *a, **k):
            calls.append(cmd)
            class R:
                stdout = json.dumps(clients) if cmd[:2] == ['hyprctl', 'clients'] else '{"int": 0, "bool": true}'
            return R()
        import tempfile
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(bwm_windows, 'traditional_cache', return_value=Path(tmp) / 'none.json'), \
                patch.object(bwm_windows, 'hypr_json', side_effect=lambda what: [mon] if what == 'monitors' else []), \
                patch.object(manager.subprocess, 'run', side_effect=run):
            manager.sync_floating_windows('default', 'plasma', clients)
        chunks = [c[2] for c in calls if c[:2] == ['hyprctl', 'dispatch']]
        built = [c for c in chunks if 'hl.get_cursor_pos()' in c]
        self.assertEqual(len(built), 1)
        self.assertEqual(built[0].count("action = 'disable'"), 2)
        # Nada se mosaica dos veces por el camino simple
        self.assertFalse(any('action = "disable"' in c for c in chunks))


if __name__ == '__main__':
    unittest.main()
