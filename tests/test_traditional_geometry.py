"""General traditional-window policy: no application names or proportional resize."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest
import tempfile

ROOT=Path(__file__).resolve().parents[1]
SETUP=r'''
local timers,actions,events={},{},{}
hl={on=function(name,fn) events[name]=fn end,
    timer=function(fn,opts) table.insert(timers,fn) end,
    dsp={window={resize=function(a) a.kind="resize";return a end,
                 move=function(a) a.kind="move";return a end,
                 tag=function(a) a.kind="tag";return a end}},
    dispatch=function(a)
        table.insert(actions,a)
        if a.kind=="resize" then a.window.size={x=a.x,y=a.y}
        elseif a.kind=="move" then a.window.at={x=a.x,y=a.y} end
    end}
local g=require("windowing.traditional")
local border={left=4,top=30,right=4,bottom=4}
local big={description="large",x=2560,y=0,width=3840,height=2160,scale=1,reserved={0,0,0,48}}
local small={description="small",x=0,y=720,width=2560,height=1440,scale=1,reserved={0,0,0,48}}
local area=g.area(big,10)
local window={address="0x1",pid=42,stable_id=7,mapped=true,monitor=big,
              at={x=3000,y=200},size={x=1902,y=1012}}
local state={visible=true,borders=border,geometry={normal=true}}
local allowed=true
local function start(opening)
 g.track(window,state,border,area,function() return state end,function() return allowed end,10,opening)
end
local function tick() local fn=table.remove(timers,1);assert(fn,"timer missing");fn() end
local function drain() local n=0;while #timers>0 do n=n+1;assert(n<150,"permanent polling");tick() end end
local function moved() events["window.move_to_workspace"](window) end
local function inside(mon)
 local a=g.area(mon,10)
 assert(window.at.x-border.left>=a.x and window.at.y-border.top>=a.y)
 assert(window.at.x+window.size.x+border.right<=a.x+a.w)
 assert(window.at.y+window.size.y+border.bottom<=a.y+a.h)
end
'''

@unittest.skipUnless(shutil.which('lua'),'Lua required')
class TraditionalGeometryTests(unittest.TestCase):
    def run_lua(self,code):
        prefix='package.path='+json.dumps(str(ROOT/'config/hypr/?.lua')+';')+'..package.path\n'
        result=subprocess.run(['lua','-e',prefix+SETUP+code],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)

    def test_native_drag_geometry_preserves_grab_and_restores_only_remembered_size(self):
        with tempfile.TemporaryDirectory(prefix="bwm-drag-math-") as tmp:
            binary=Path(tmp)/"check"
            subprocess.run(["c++","-std=c++20","-I",str(ROOT/"src/breezebars"),
                            str(ROOT/"tests/traditional_drag_test.cpp"),"-o",str(binary)],check=True,capture_output=True)
            subprocess.run([str(binary)],check=True,capture_output=True)

    def test_live_native_fit_does_not_schedule_a_second_adjustment_on_release(self):
        self.run_lua('''
state.geometry.liveFit=true;start()
actions={};state.geometry.interactive=true;window.monitor=small;moved();drain()
assert(#actions==0 and #timers==0)
-- Native side already fitted while held. A later event after release must not do it again.
window.size={x=2278,y=1200};state.geometry.interactive=false;moved();drain()
assert(#actions==0)
''')

    def test_work_area_all_edges_fractional_and_rotated(self):
        self.run_lua('''
local a=g.area({x=-1200,y=-300,width=3840,height=2160,scale=1.5,transform=1,
 reserved={left=48,top=25,right=32,bottom=60}},10)
assert(a.x==-1142 and a.y==-265 and a.w==1340 and a.h==2455)
local b=g.area({x=-1200,y=-300,width=3840,height=2160,scale=1.5,transform=1,reserved={48,25,32,60}},10)
for k,v in pairs(a) do assert(b[k]==v) end
assert(g.area({x=0,y=0,width=0,height=0,scale=1},10)==nil)
assert(g.area({x=0,y=0,width=100,height=100,scale=1,reserved={0,0,0,100}},10)==nil)
''')

    def test_initial_rule_is_general_and_bounded(self):
        self.run_lua('''
local s=g.size({w=400,h=250},area,border,{}, {maximum=.85,initial=true})
assert(s.w==800 and s.h==500)
local a=g.area({x=0,y=0,width=800,height=600,scale=1,reserved={0,0,0,48}},10)
local tiny=g.size({w=400,h=250},a,border,{}, {maximum=.85,initial=true})
assert(tiny.w+8<=a.w*.85+1 and tiny.h+34<=a.h*.85+1)
local fixed=g.size({w=400,h=250},area,border,{minWidth=400,maxWidth=400,minHeight=250,maxHeight=250},{initial=true})
assert(fixed.w==400 and fixed.h==250)
''')

    def test_oversized_opening_counts_frame_and_panel(self):
        self.run_lua('''
local a=g.area(small,10)
local s=g.size({w=4000,h=2300},a,border,{}, {maximum=.85,initial=true})
local r=g.fit({x=9999,y=9999},a,border,s)
assert(r.x+r.w+4<=a.x+a.w and r.y+r.h+4<=a.y+a.h)
''')

    def test_client_minimum_larger_than_screen_keeps_controls_accessible(self):
        self.run_lua('''
local a={x=10,y=10,w=500,h=300}
local s=g.size({w=4000,h=3000},a,border,{minWidth=800,minHeight=600},{maximum=.85})
assert(s.w==800 and s.h==600)
local r=g.fit({x=-900,y=-900},a,border,s)
assert(r.x==14 and r.y==40)
''')

    def test_fitting_window_never_changes_size_or_position_on_transfer(self):
        self.run_lua('''
start();assert(#timers==0)
for i=1,20 do
 window.monitor=small;window.at={x=2400,y=1400};moved();drain()
 assert(window.size.x==1902 and window.size.y==1012 and window.at.x==2400 and window.at.y==1400)
 window.monitor=big;window.at={x=3000,y=200};moved();drain()
end
assert(#actions==0)
''')

    def test_oversized_transfer_only_shrinks_and_does_not_expand_on_return(self):
        self.run_lua('''
window.size={x=3300,y=1800};start()
window.monitor=small;moved();drain();inside(small)
local w,h=window.size.x,window.size.y
assert(w==2278 and h==1201)
window.monitor=big;window.at={x=3000,y=200};moved();drain()
assert(window.size.x==w and window.size.y==h)
''')

    def test_adjustment_temporarily_disables_animation_without_set_prop(self):
        self.run_lua('''
window.size={x=3300,y=1800};start();window.monitor=small;moved();drain()
assert(actions[1].kind=="tag" and actions[1].tag=="+bwm-fitting")
assert(actions[#actions].kind=="tag" and actions[#actions].tag=="-bwm-fitting")
assert(#timers==0)
''')

    def test_no_adjustment_during_paused_drag(self):
        self.run_lua('''
window.size={x=3300,y=1800};start();state.geometry.interactive=true
window.monitor=small;moved();for i=1,20 do tick() end
assert(#actions==0)
state.geometry.interactive=false;drain();inside(small)
''')

    def test_same_monitor_workspace_and_panel_changes_do_not_enlarge(self):
        self.run_lua('''
start();moved();drain();assert(#actions==0)
big.reserved={0,0,0,0};events["layer.closed"]();drain();assert(#actions==0)
''')

    def test_unconfigured_monitor_is_waited_for(self):
        self.run_lua('''
start();window.monitor={description="pending",x=0,y=0,width=0,height=0,scale=1};moved()
for i=1,5 do tick() end
assert(#actions==0)
window.monitor=small;drain();assert(window.size.x==1902)
''')

    def test_manual_resize_is_preserved_without_normalizing_to_a_ratio(self):
        self.run_lua('''
start();window.size={x=1300,y=800};window.monitor=small;moved();drain()
window.monitor=big;moved();drain();assert(#actions==0 and window.size.x==1300 and window.size.y==800)
''')

    def test_fullscreen_snapped_and_minimized_are_not_mutated(self):
        self.run_lua('''
start();allowed=false;window.monitor=small;window.size={x=3300,y=1800};moved();drain()
assert(#actions==0)
''')

    def test_close_pid_or_stable_id_reuse_cancels_pending_work(self):
        for change in ('window.mapped=false','window.pid=43','window.stable_id=8'):
            with self.subTest(change=change):
                self.run_lua('start();window.monitor=small;moved();'+change+';drain();assert(#actions==0)')

    def test_late_growth_guard_is_bounded_and_interaction_cancels_it(self):
        self.run_lua('''
start(true);window.size={x=4000,y=2500};drain();inside(big)
assert(#timers==0)
window.size={x=4000,y=2500};assert(#timers==0)
''')
        self.run_lua('''
start(true);state.geometry.interactive=true;tick();state.geometry.interactive=false;drain()
window.size={x=4000,y=2500};assert(#timers==0)
''')

    def test_reload_baseline_has_no_timers_or_geometry_changes(self):
        self.run_lua('window.size={x=4000,y=2500};start();assert(#actions==0 and #timers==0)')

if __name__=='__main__':unittest.main()
