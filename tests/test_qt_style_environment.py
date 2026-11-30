"""Breeze's Qt extension preserves user plugins and is removed between skins."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which('lua'), 'Lua is required')
class QtEnvironmentTest(unittest.TestCase):
    def test_plugin_paths_restore_after_reloads_and_skin_switch(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            library = data/'bwm/plugins/generic/libbwmstylesync.so'
            library.parent.mkdir(parents=True)
            library.touch()
            script = f'''
                package.path = {json.dumps(str(ROOT/'config/hypr/?.lua'))} .. ';' .. package.path
                local env = {{HOME={json.dumps(str(data))}, XDG_DATA_HOME={json.dumps(str(data))},
                    QT_PLUGIN_PATH='/user/plugins', QT_QPA_GENERIC_PLUGINS='userplugin'}}
                os.getenv = function(key) return env[key] end
                hl = {{env=function(key,value) env[key]=value end}}
                package.loaded['modules.theme'] = {{name='plasma'}}
                local module = {json.dumps(str(ROOT/'config/hypr/modules/environment.lua'))}
                dofile(module)
                local paths = env.QT_PLUGIN_PATH
                assert(paths == '/user/plugins:' .. env.XDG_DATA_HOME .. '/bwm/plugins')
                assert(env.QT_QPA_GENERIC_PLUGINS == 'userplugin,bwmstylesync')
                dofile(module)
                assert(env.QT_PLUGIN_PATH == paths)
                assert(env.QT_QPA_GENERIC_PLUGINS == 'userplugin,bwmstylesync')
                for _, skin in ipairs({{'retro','default'}}) do
                    package.loaded['modules.theme'].name = skin
                    dofile(module)
                    assert(env.QT_PLUGIN_PATH == '/user/plugins')
                    assert(env.QT_QPA_GENERIC_PLUGINS == 'userplugin')
                end
                package.loaded['modules.theme'].name = 'plasma'
                os.remove({json.dumps(str(library))})
                dofile(module)
                assert(env.QT_PLUGIN_PATH == '/user/plugins')
                assert(env.QT_QPA_GENERIC_PLUGINS == 'userplugin')
            '''
            reply = subprocess.run(['lua', '-'], input=script, text=True, capture_output=True)
            self.assertEqual(reply.returncode, 0, reply.stderr)
