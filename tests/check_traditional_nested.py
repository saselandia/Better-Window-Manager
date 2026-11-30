#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the real traditional placement adapter/plugin in an isolated Hyprland.

Only the child compositor loads the candidate at startup. No daily app or physical display
is moved/resized. Optional input is guarded to the child peer. No screenshots.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('bwm_nested_tools',ROOT/'src/breezebars/check-r6-nested.py')
helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
hypr,wait=helper.hypr,helper.wait


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--module',type=Path,required=True)
    parser.add_argument('--client',type=Path,required=True)
    parser.add_argument('--drag-input',type=Path,help='Guarded virtual pointer connected only to this runner child')
    parser.add_argument('--report',type=Path,required=True)
    args=parser.parse_args()
    if not args.module.is_file() or not args.client.is_file():parser.error('Build the module and client first')
    before=helper.snapshot()
    if any(c['class']=='aquamarine' for c in json.loads(hypr('-j','clients'))):
        parser.error('Another nested compositor is open')
    output=f'BWM-GEOMETRY-{os.getpid()}';rule=f'bwm-geometry-{os.getpid()}'
    created=rule_added=False;processes=[];steps=[]
    report={'passed':False,'steps':steps,'inputInjected':False,
            'pluginSha256':hashlib.sha256(args.module.read_bytes()).hexdigest()}
    with tempfile.TemporaryDirectory(prefix='bwm-traditional-') as temporary:
        root=Path(temporary)
        try:
            hypr('output','create','headless',output);created=True
            hypr('eval',f'hl.monitor({{output="{output}",mode="1280x800@60",position="20000x20000",scale=1}})')
            mon=wait(lambda: next((m for m in json.loads(hypr('-j','monitors')) if m['name']==output),None),'temporary output')
            hypr('eval',f'hl.window_rule({{name="{rule}",match={{class="^aquamarine$"}},workspace="{mon["activeWorkspace"]["id"]} silent",no_initial_focus=true,tag="+bwm-keep-geometry"}})');rule_added=True
            config=root/'hyprland.lua'
            config.write_text(f'''package.path={json.dumps(str(ROOT/'config/hypr/?.lua')+';')}..package.path
hl.monitor({{output="",mode="1280x800",position="0x0",scale=1,reserved={{bottom=48}}}})
hl.config({{misc={{disable_hyprland_logo=true,disable_splash_rendering=true}},animations={{enabled=true}},
 xwayland={{enabled=false}},decoration={{blur={{enabled=false}}}},input={{follow_mouse=2}}}})
hl.plugin.load({json.dumps(str(args.module.resolve()))})
hl.config({{plugin={{breezebars={{enabled=true}}}}}})
hl.window_rule({{name="traditional-fixture",match={{class=".*"}},float=true}})
hl.window_rule({{name="explicit-fixture",match={{class="^explicit$"}},size="720 450",move="30 60"}})
package.loaded["skins.plasma.hypr.kwin"]={{placement="Smart"}}
require("skins.plasma.hypr.placement")
hl.bind("ALT + mouse:272",hl.dsp.window.drag(),{{mouse=true}})
hl.bind("ALT + mouse:273",hl.dsp.window.resize(),{{mouse=true}})
''')
            env={k:v for k,v in os.environ.items() if not k.startswith(('QT_','DBUS_','BWM_')) and k not in ('HYPRLAND_INSTANCE_SIGNATURE','WAYLAND_SOCKET','DISPLAY','XDG_ACTIVATION_TOKEN')}
            for variable,name in [('XDG_CONFIG_HOME','config'),('XDG_DATA_HOME','data'),('XDG_CACHE_HOME','cache'),('XDG_STATE_HOME','state')]:
                (root/name).mkdir(mode=0o700);env[variable]=str(root/name)
            env.update(DBUS_SESSION_BUS_ADDRESS='unix:path='+str(root/'no-bus'),BWM_DECORATOR_SOCKET=str(root/'no-decorator.sock'))
            with (root/'hypr.log').open('w') as log:
                nested=subprocess.Popen(['Hyprland','--config',str(config)],env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True);processes.append(nested)
            instance=wait(lambda: next((i for i in json.loads(hypr('instances','-j')) if i['pid']==nested.pid),None),'child compositor')
            signature=instance['instance']
            call=lambda *a: hypr(*a,instance=signature)
            mons=lambda: json.loads(call('-j','monitors'))
            wait(mons,'child monitor')
            assert call('configerrors').strip()=='',call('configerrors')
            runtime=Path(os.environ.get('XDG_RUNTIME_DIR',f'/run/user/{os.getuid()}'))
            client_env=dict(env,WAYLAND_DISPLAY=str(runtime/instance['wl_socket']),HYPRLAND_INSTANCE_SIGNATURE=signature,QT_QPA_PLATFORM='wayland')
            clients=lambda: json.loads(call('-j','clients'))
            def client(cls,w,h,*flags):
                with (root/'client.log').open('a') as log:
                    proc=subprocess.Popen([str(args.client.resolve()),cls,str(w),str(h),*flags],env=client_env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
                processes.append(proc)
                return wait(lambda: next((c for c in clients() if c['pid']==proc.pid and c['title']=='BWM geometry fixture'),None),'client '+cls)
            def fresh(c):return next(w for w in clients() if w['address']==c['address'] and w['pid']==c['pid'])
            def fits(c):
                c=fresh(c);mon=next(m for m in mons() if m['id']==c['monitor'])
                record=next(w for w in json.loads(call('-j','breezebars-csd'))['windows'] if w['address']==c['address'] and w['pid']==c['pid'])
                b=record['borders'] if record['visible'] else dict.fromkeys(('left','top','right','bottom'),0)
                l,t,r,bot=mon['reserved'];mw=round(mon['width']/mon['scale']);mh=round(mon['height']/mon['scale'])
                x,y=c['at'];w,h=c['size']
                return x-b['left']>=mon['x']+l+10 and y-b['top']>=mon['y']+t+10 and x+w+b['right']<=mon['x']+mw-r-10 and y+h+b['bottom']<=mon['y']+mh-bot-10
            large=client('normal-large',4000,2400)
            wait(lambda: fits(large),'oversized main fits');assert fresh(large)['size'][0]<1100
            steps.append('oversized main fits with actual decoration')
            browser=client('normal-alpha',400,250)
            wait(lambda: fresh(browser)['size'][0]>450 and fresh(browser)['size'][1]>280,'normal window gets general initial size')
            other=client('normal-beta',400,250)
            wait(lambda: fresh(other)['size']==fresh(browser)['size'],'same general size regardless of app id')
            steps.append('two unrelated app ids receive identical general initial sizing')
            fixed=client('fixed',360,240,'fixed');time.sleep(.4);assert fresh(fixed)['size']==[360,240]
            dialog=client('dialog-app',700,450,'dialog');time.sleep(.4)
            child=next(c for c in clients() if c['pid']==dialog['pid'] and c['title']=='BWM geometry dialog')
            assert child['size']==[420,280]
            steps.append('fixed utility and real transient keep native sizes')
            explicit=client('explicit',4000,2400);time.sleep(.4);assert fresh(explicit)['size']==[720,450] and fresh(explicit)['at']==[30,60]
            steps.append('explicit geometry rule wins')
            late=client('late-app',700,450,'late');time.sleep(1.3);assert fits(late) and fresh(late)['size'][0]<1100
            steps.append('late client growth is constrained')
            # Add a second child-only Wayland output; move by the normal window/workspace dispatchers.
            call('output','create','wayland','BWM-GEOMETRY-LARGE')
            call('eval','hl.monitor({output="BWM-GEOMETRY-LARGE",mode="2560x1440@60",position="1280x0",scale=1})')
            dest=wait(lambda: next((m for m in mons() if m['name']=='BWM-GEOMETRY-LARGE' and m['width']>0),None),'second child monitor')
            source=next(m for m in mons() if m['id']==fresh(browser)['monitor'])
            original=fresh(browser)['size'];addr=json.dumps('address:'+browser['address'])
            def move(mon):
                call('eval',f'local w=hl.get_window({addr}); hl.dispatch(hl.dsp.window.move({{workspace={mon["activeWorkspace"]["id"]},follow=false,window=w}})); hl.dispatch(hl.dsp.window.move({{x={mon["x"]+100},y={mon["y"]+100},relative=false,window=w}}))')
            move(dest)
            time.sleep(.35)
            assert fresh(browser)['size']==original,'fitting window was enlarged on a larger monitor'
            move(source);time.sleep(.25)
            assert fresh(browser)['size']==original,'fitting window changed on return'
            steps.append('fitting window retains size in both monitor directions')
            move(dest);time.sleep(.15)
            call('eval',f'local w=hl.get_window({addr}); hl.dispatch(hl.dsp.window.resize({{x=2000,y=1000,relative=false,window=w}}))')
            time.sleep(.15)
            move(source)
            wait(lambda: fresh(browser)['size'][0]<2000 and fits(browser),'oversized window only shrinks to fit')
            reduced=fresh(browser)['size']
            move(dest);time.sleep(.25)
            assert fresh(browser)['size']==reduced,'reduced window was proportionally enlarged on return'
            wait(lambda: 'bwm-fitting' not in fresh(browser)['tags'],'temporary animation tag was not removed')
            steps.append('oversized window only shrinks; no proportional expansion; animation tag cleared')
            call('eval',f'hl.dispatch(hl.dsp.window.tag({{tag="+bwm-fitting",window=hl.get_window({addr})}}))')
            call('reload');time.sleep(.25);assert call('configerrors').strip()==''
            assert fresh(browser)['size']==reduced
            assert 'bwm-fitting' not in fresh(browser)['tags']
            steps.append('reload retains size and removes interrupted animation guard')
            if args.drag_input:
                # The reload case intentionally drops runtime monitor rules. Restore the private
                # large output before input; overlapping equal-size outputs are not this test.
                call('eval','hl.monitor({output="BWM-GEOMETRY-LARGE",mode="2560x1440@60",position="1280x0",scale=1})')
                dest=wait(lambda: next((m for m in mons() if m['name']=='BWM-GEOMETRY-LARGE' and m['x']==1280 and m['width']==2560 and m['height']==1440),None),'large output after reload')
                held=client('normal-live-drag',700,500,'drag')
                dragAddr=json.dumps('address:'+held['address'])
                call('eval',f'local w=hl.get_window({dragAddr}); hl.dispatch(hl.dsp.window.move({{workspace={dest["activeWorkspace"]["id"]},follow=false,window=w}})); hl.dispatch(hl.dsp.window.resize({{x=2000,y=1000,relative=false,window=w}})); hl.dispatch(hl.dsp.window.move({{x=1380,y=100,relative=false,window=w}}))')
                time.sleep(.15)
                inputEnv=dict(client_env,BWM_TRADITIONAL_NESTED='1',BWM_TRADITIONAL_PEER_PID=str(nested.pid),BWM_TRADITIONAL_CONFIG=str(config))
                wrong=subprocess.run([str(args.drag_input.resolve())],env=dict(inputEnv,BWM_TRADITIONAL_PEER_PID=str(nested.pid+1000000)),capture_output=True,text=True,timeout=5)
                assert wrong.returncode==4,'private pointer guard accepted the wrong compositor peer'
                report['inputGuardRejectsWrongPeer']=True
                driver=subprocess.Popen([str(args.drag_input.resolve())],env=inputEnv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1,start_new_session=True)
                processes.append(driver)
                assert driver.stdout.readline().strip()=='ready','guarded input driver failed'
                def pointer(command):
                    driver.stdin.write(command+'\n');driver.stdin.flush()
                    assert driver.stdout.readline().strip()=='ok','private pointer request failed'
                def movePointer(x,y):pointer(f'move {x} {y} 3840 1440')
                call('eval','hl.plugin.breezebars.drag_fit({enabled=false,margin=10})')
                movePointer(2380,140);pointer('down');time.sleep(.15)
                movePointer(2300,140);time.sleep(.1)
                assert fresh(held)['at'][0]<1380,'client did not initiate a real native move'
                movePointer(1101,140);time.sleep(.12)
                assert fresh(held)['size']==[2000,1000],'negative control unexpectedly fitted with native hook disabled'
                report['negativeControlRemainsOversizedWhileHeld']=True
                call('eval','hl.plugin.breezebars.drag_fit({enabled=true,margin=10})')
                movePointer(1100,140)
                wait(lambda: fresh(held)['size'][0]<2000,'window did not fit while button is still held')
                beforeRelease=fresh(held)
                report['fitWhileHeld']={'at':beforeRelease['at'],'size':beforeRelease['size'],
                                        'cursor':json.loads(call('-j','cursorpos'))}
                width,height=beforeRelease['size']
                assert width==1134 and height==643,'adapted window should leave 10 percent of each useful dimension'
                live=call('repl',f'(function() local w=hl.get_window({dragAddr}); local s=hl.plugin.breezebars.decoration(w.address,w.pid); return s.geometry.interactive and "held" or "released" end)()')
                assert live.strip()=='held','fit was only observed after release'
                movePointer(1060,150);time.sleep(.1)
                follow=fresh(held)
                report['liveDrag']={'beforeNextMotion':{'at':beforeRelease['at'],'size':beforeRelease['size']},
                                   'afterNextMotion':{'at':follow['at'],'size':follow['size']},
                                   'cursor':json.loads(call('-j','cursorpos'))}
                assert abs(follow['at'][0]-beforeRelease['at'][0]+40)<=2 and abs(follow['at'][1]-beforeRelease['at'][1]-10)<=2,'grab anchor snapped back on next motion'
                pointer('up');time.sleep(.15)
                afterRelease=fresh(held)
                assert afterRelease['size']==follow['size'] and afterRelease['at']==follow['at'],'geometry changed on release'
                # Recover precisely the remembered size, without proportional enlargement.
                movePointer(1060,follow['at'][1]-8);time.sleep(.05)
                pointer('down');time.sleep(.08);movePointer(1050,follow['at'][1]-8);time.sleep(.05)
                movePointer(2300,150);time.sleep(.12)
                assert fresh(held)['size']==[2000,1000],'live move did not restore the original large-monitor size'
                beforeReturnRelease=fresh(held)
                pointer('up');time.sleep(.1)
                assert fresh(held)['at']==beforeReturnRelease['at'] and fresh(held)['size']==[2000,1000],'return move changed on release'
                report['inputInjected']=True
                report['inputScope']='SO_PEERCRED verified disposable child only'
                steps.append('real Wayland move fits while held and restores original size on return without release jump')
                for method in ('bar','alt','alt-threshold'):
                    isAlt=method.startswith('alt')
                    threshold=8 if method=='alt-threshold' else 0
                    call('eval',f'hl.config({{binds={{drag_threshold={threshold}}}}})')
                    test=client('normal-roundtrip-'+method,700,500)
                    testAddr=json.dumps('address:'+test['address'])
                    call('eval',f'local w=hl.get_window({testAddr}); hl.dispatch(hl.dsp.window.move({{workspace={dest["activeWorkspace"]["id"]},follow=false,window=w}})); hl.dispatch(hl.dsp.window.resize({{x=2000,y=1000,relative=false,window=w}})); hl.dispatch(hl.dsp.window.move({{x=1380,y=100,relative=false,window=w}}))')
                    # Hit the rendered 15px bar after the fixture's animated setup settles.
                    call('eval',f'hl.dispatch(hl.dsp.focus({{window=hl.get_window({testAddr})}}))');time.sleep(.8)
                    y=92 if method=='bar' else 450
                    movePointer(2380,y)
                    if isAlt:pointer('alt-down')
                    pointer('down');time.sleep(.1);movePointer(2300,y);time.sleep(.08)
                    movePointer(2290,y);time.sleep(.08)
                    assert fresh(test)['at'][0]<1380,method+' did not initiate native move'
                    movePointer(1100,y);time.sleep(.12)
                    shrunk=fresh(test)
                    assert shrunk['size']==[1134,643],method+' did not fit while held'
                    # Cross back during the SAME gesture, and repeat without cumulative drift.
                    for _ in range(3):
                        movePointer(2300,y);time.sleep(.1)
                        assert fresh(test)['size']==[2000,1000],method+' did not restore during same gesture'
                        movePointer(1100,y);time.sleep(.1)
                        assert fresh(test)['size']==[1134,643],method+' accumulated shrink'
                    beforeUp=fresh(test);pointer('up')
                    if isAlt:pointer('alt-up')
                    time.sleep(.1)
                    assert fresh(test)['at']==beforeUp['at'] and fresh(test)['size']==beforeUp['size'],method+' jumped on release'
                    # A later independent gesture must retain the same memory too.
                    pos=beforeUp['at'];movePointer(pos[0]+500,pos[1]-8 if method=='bar' else pos[1]+250)
                    if isAlt:pointer('alt-down')
                    pointer('down');time.sleep(.08)
                    movePointer(pos[0]+490,pos[1]-8 if method=='bar' else pos[1]+250);time.sleep(.05)
                    movePointer(2300,y);time.sleep(.12)
                    restored=fresh(test)
                    assert restored['size']==[2000,1000],method+' forgot size between gestures'
                    movePointer(2260,y+10);time.sleep(.1)
                    afterMotion=fresh(test)
                    assert abs(afterMotion['at'][0]-restored['at'][0]+40)<=2 and abs(afterMotion['at'][1]-restored['at'][1]-10)<=2,method+' restoration broke anchor'
                    pointer('up')
                    if isAlt:pointer('alt-up')
                    time.sleep(.1)
                    assert fresh(test)['at']==afterMotion['at'] and fresh(test)['size']==[2000,1000],method+' restored geometry changed on release'
                    report[method+'RoundTrip']={'smallSize':shrunk['size'],'restoredSize':restored['size'],'cyclesWhileHeld':3,'restoresAcrossGestures':True,'preservesAnchor':True}
                    steps.append(method+' native drag fits and restores both during and across gestures, without drift')
                    # Leave no obsolete remembered size after a manual/client resize.
                    pos=fresh(test)['at']
                    movePointer(pos[0]+500,pos[1]-8 if method=='bar' else pos[1]+250)
                    if isAlt:pointer('alt-down')
                    pointer('down');time.sleep(.08)
                    movePointer(pos[0]+490,pos[1]-8 if method=='bar' else pos[1]+250);time.sleep(.05)
                    movePointer(1100,y);time.sleep(.12);pointer('up')
                    if isAlt:pointer('alt-up')
                    time.sleep(.1)
                    assert fresh(test)['size']==[1134,643]
                    call('eval',f'hl.dispatch(hl.dsp.window.resize({{x=900,y=500,relative=false,window=hl.get_window({testAddr})}}))');time.sleep(.15)
                    pos=fresh(test)['at'];movePointer(pos[0]+400,pos[1]-8 if method=='bar' else pos[1]+200)
                    if isAlt:pointer('alt-down')
                    pointer('down');time.sleep(.08)
                    movePointer(pos[0]+390,pos[1]-8 if method=='bar' else pos[1]+200);time.sleep(.05)
                    movePointer(2300,y);time.sleep(.12)
                    assert fresh(test)['size']==[900,500],method+' restored obsolete size after manual resize'
                    pointer('up')
                    if isAlt:pointer('alt-up')
                    report[method+'RoundTrip']['manualResizeWins']=True
                driver.stdin.close();driver.wait(timeout=5)
            report['passed']=True
        except Exception as error:
            report['error']=str(error)
            try:
                report['clients']=clients();report['monitors']=mons();report['configErrors']=call('configerrors')
                report['decorations']=json.loads(call('-j','breezebars-csd'))
            except Exception:pass
            if (root/'client.log').exists():report['clientLogTail']=(root/'client.log').read_text(errors='replace')[-1200:]
            if (root/'hypr.log').exists():report['nestedLogTail']=(root/'hypr.log').read_text(errors='replace')[-2200:]
        finally:
            for proc in reversed(processes):
                if proc.poll() is None:
                    os.killpg(proc.pid,signal.SIGTERM)
                    try:proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=5)
            if rule_added:hypr('eval',f'hl.window_rule({{name="{rule}",match={{class="^bwm-geometry-never$"}}}})')
            if created:hypr('output','remove',output)
            helper.restore_session(before)
            after=helper.snapshot()
            report['physicalOutputsUnchanged']=before['monitors']==after['monitors']
            report['dailyPluginsUnchanged']=before['plugins']==after['plugins']
            report['cleanupVerified']=all(p.poll() is not None for p in processes)
            report['pluginUnchangedDuringTest']=hashlib.sha256(args.module.read_bytes()).hexdigest()==report['pluginSha256']
    args.report.parent.mkdir(parents=True,exist_ok=True);args.report.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
    return 0 if report['passed'] and report['physicalOutputsUnchanged'] and report['dailyPluginsUnchanged'] and report['cleanupVerified'] and report['pluginUnchangedDuringTest'] else 1

if __name__=='__main__':raise SystemExit(main())
