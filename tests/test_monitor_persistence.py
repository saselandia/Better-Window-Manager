"""Physical monitor profiles survive all-screens-off FALLBACK and connector renumbering."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from test_monitor_mirror import load_module, screen
from test_monitor_scale import hypr_monitor

MAIN='desc:Maker Main 1'
SIDE='desc:Maker Side 4K'

class Persistence(unittest.TestCase):
    def setUp(self):
        self.mm=load_module();self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        for attr,name in [('CONFIG_PATH','monitors.lua'),('WORKSPACE_RULES_PATH','workspaces.json'),('LAYOUT_PATH','layout.json')]:setattr(self.mm,attr,str(self.root/name))
        self.run=mock.patch.object(self.mm.subprocess,'run');self.run.start();self.addCleanup(self.run.stop)
        self.main=screen('DP-2',MAIN[5:],is_primary=True,workspaces='1-9',width=2560,height=1440,y=288,refreshRate=240)
        self.side=screen('DP-1',SIDE[5:],width=3840,height=2160,x=2560,scale=1.25)
        self.mm.write_monitors_lua([self.main,self.side])

    def snapshot(self):return {p.name:p.read_bytes() for p in self.root.iterdir()}
    def lua(self):return Path(self.mm.CONFIG_PATH).read_text()
    def layout(self):return json.loads(Path(self.mm.LAYOUT_PATH).read_text())

    def test_emergency_fallback_and_test_outputs_cannot_replace_profile(self):
        before=self.snapshot()
        for name in ('FALLBACK','BWM-SHADOW-HOST-1','HEADLESS-1','WL-1'):
            fake=screen(name,'',is_primary=True,workspaces='1-9')
            self.assertFalse(self.mm.write_monitors_lua([fake]))
            self.assertEqual(self.mm.adopt_new_monitors([fake]),[])
            self.assertEqual(self.snapshot(),before)

    def test_editing_one_screen_keeps_disconnected_screen_rules(self):
        self.side['width']=2560;self.side['height']=1440
        self.mm.write_monitors_lua([self.side])
        self.assertIn('output   = "'+MAIN+'"',self.lua())
        self.assertIn('mode     = "2560x1440@240"',self.lua())
        self.assertIn('position = "0x288"',self.lua())
        self.assertEqual(json.loads(Path(self.mm.WORKSPACE_RULES_PATH).read_text())['primary_monitor'],MAIN)

    def test_new_screen_does_not_save_transient_geometry_of_known_screens(self):
        live=[hypr_monitor('DP-1',SIDE[5:],3840,2160,700,400,x=0,scale=1),
              hypr_monitor('HDMI-A-1','Maker New 3',1920,1080,530,300,x=3840)]
        before=self.layout()
        with mock.patch.object(self.mm.subprocess,'check_output',return_value=json.dumps(live).encode()):
            self.assertEqual(self.mm.adopt_new_monitors(live),[{'monitor':'HDMI-A-1','scale':1.0}])
        self.assertEqual(self.layout()[SIDE],before[SIDE])
        self.assertEqual(self.layout()[MAIN],before[MAIN])
        self.assertIn('position = "2560x0"',self.lua())
        self.assertIn('scale    = "1.25"',self.lua())

    def test_connector_renumbering_preserves_primary_workspaces_and_layout(self):
        live=[hypr_monitor('DP-1',MAIN[5:],2560,1440,590,330,x=3840),
              hypr_monitor('DP-2',SIDE[5:],3840,2160,700,400,x=0)]
        with mock.patch.object(self.mm.subprocess,'check_output',return_value=json.dumps(live).encode()):
            listed=self.mm.get_monitors()
            self.assertTrue(next(m for m in listed if m['description']==MAIN[5:])['is_primary'])
            self.assertEqual(next(m for m in listed if m['description']==SIDE[5:])['workspaces'],'10')
            self.mm.restore_saved_layout()
        self.assertEqual(self.layout()[MAIN]['name'],'DP-1')
        self.assertEqual(self.layout()[SIDE]['name'],'DP-2')
        self.assertIn('position = "0x288"',self.lua())
        self.assertIn('position = "2560x0"',self.lua())
        self.assertIn('mode     = "2560x1440@240"',self.lua())

    def test_identical_repair_does_not_reload_forever(self):
        live=[hypr_monitor('DP-2',MAIN[5:],2560,1440,590,330,y=288),hypr_monitor('DP-1',SIDE[5:],3840,2160,700,400,x=2560)]
        with mock.patch.object(self.mm.subprocess,'check_output',return_value=json.dumps(live).encode()):
            self.mm.restore_saved_layout()
            with mock.patch.object(self.mm.subprocess,'run') as command:
                self.assertFalse(self.mm.restore_saved_layout())
                command.assert_not_called()

    def test_all_off_then_screens_return_in_different_order(self):
        before=self.snapshot()
        side=hypr_monitor('DP-2',SIDE[5:],3840,2160,700,400,x=0,scale=1)
        main=hypr_monitor('DP-1',MAIN[5:],2560,1440,590,330,x=3840)
        for data in ([],[screen('FALLBACK','')],[side],[side,main],[main,side]):
            self.assertEqual(self.mm.adopt_new_monitors(data),[])
            self.assertEqual(self.snapshot(),before)

    def test_repair_existing_fallback_corruption_uses_physical_preferences(self):
        Path(self.mm.WORKSPACE_RULES_PATH).write_text(json.dumps({'primary_monitor':'FALLBACK','monitor_workspaces':{'FALLBACK':'1-9','DP-1':'10','DP-2':'1-9'}}))
        Path(self.mm.CONFIG_PATH).write_text('hl.monitor({output="FALLBACK",position="0x0"})')
        live=[hypr_monitor('DP-1',SIDE[5:],3840,2160,700,400,x=0),hypr_monitor('DP-2',MAIN[5:],2560,1440,590,330,x=3840)]
        with mock.patch.object(self.mm.subprocess,'check_output',return_value=json.dumps(live).encode()):
            self.assertTrue(self.mm.restore_saved_layout())
        self.assertNotIn('FALLBACK',self.lua())
        self.assertIn('position = "0x288"',self.lua())
        self.assertIn('position = "2560x0"',self.lua())
        self.assertEqual(json.loads(Path(self.mm.WORKSPACE_RULES_PATH).read_text())['primary_monitor'],MAIN)

    def test_old_disconnected_device_cannot_steal_workspace_bindings_via_connector(self):
        layout=self.layout();layout['desc:Retired Screen']={**layout[MAIN],'name':'DP-2'}
        Path(self.mm.LAYOUT_PATH).write_text(json.dumps(layout))
        self.mm.write_monitors_lua([self.side])
        self.assertIn('output   = "desc:Retired Screen"',self.lua())
        self.assertNotIn('monitor   = "desc:Retired Screen"',self.lua())

if __name__=='__main__':unittest.main()
