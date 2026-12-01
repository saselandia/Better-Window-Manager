#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 BWM contributors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare native KWindowShadow tiles in fresh Hyprland and KWin compositors.

Only the child Hyprland loads the candidate, before clients. Both compositors get
private XDG roots/buses and the same native KDE client. No daily module or shell is
replaced. Captures contain only a controlled gray background and the test rectangle.
"""
import argparse
import configparser
import importlib.util
import json
import os
from pathlib import Path
import shlex
import signal
import subprocess
import tempfile
import time
import shutil

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('r6_nested',Path(__file__).with_name('check-r6-nested.py'))
nested=importlib.util.module_from_spec(spec);spec.loader.exec_module(nested)
hypr=nested.hypr

def stop(p):
    if p is None or p.poll() is not None:return
    try:os.killpg(p.pid,signal.SIGTERM)
    except ProcessLookupError:return
    try:p.wait(5)
    except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait(5)

class _Done(Exception):
    pass

def wait(predicate,message,timeout=15):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        value=predicate()
        if value:return value
        time.sleep(.1)
    raise TimeoutError(message)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--module',type=Path,required=True)
    p.add_argument('--binary',type=Path,default=ROOT/'build/bwm-plasma-host-tests/test-r6-native')
    p.add_argument('--report',type=Path,required=True)
    p.add_argument('--scales',default='1,1.25,1.5,2')
    p.add_argument('--themes',default='breeze-dark,breeze-light,Sweet')
    p.add_argument('--capture-dir',type=Path)
    p.add_argument('--host-output',help='Reuse a disconnected, already saved virtual test output (avoids automatic monitor adoption)')
    p.add_argument('--debugger',action='store_true',help='Run only the private Hyprland under gdb and retain its shutdown backtrace')
    p.add_argument('--trace-plugin',type=Path,help='Private diagnostic plugin; never loaded in the daily compositor')
    p.add_argument('--effects',action='store_true',help='Measure native half-window blur on a private checkerboard')
    p.add_argument('--native-theme-blur',action='store_true',help='Measure an original Plasma window over a pattern, including its own requested blur and alpha')
    p.add_argument('--kwin-blur',action='store_true',help='Enable the candidate region-local KWin blur renderer in the disposable Hyprland only')
    p.add_argument('--blur-strength',type=int,default=15)
    p.add_argument('--blur-saturation',type=int,default=150)
    p.add_argument('--blur-noise',type=int,default=0,help='KWin additive noise strength; zero makes pixel comparisons deterministic')
    p.add_argument('--fixture-size',default='180,120',help='Native popup/dialog logical size W,H (maximum 800,450)')
    p.add_argument('--partial-damage',action='store_true',help='Change a small background patch while the native popup stays open')
    p.add_argument('--disable-native-blur',action='store_true',help='Disable blur in both compositors using the native KDE setting')
    p.add_argument('--svg-prefix',default='dialogs/background',help='Original PlasmaWindow resource, e.g. widgets/tooltip or widgets/background (popup kind)')
    p.add_argument('--qml-policy-import-path',type=Path,help='Test the Quickshell QML adapter with a private org.bwm.kcm build instead of the C++ policy')
    p.add_argument('--kind',choices=('tiles','dialog','popup','decorated','csd'),default='tiles',help='Native tiles, original Dialog/PopupPlasmaWindow, or a server-side decorated window')
    p.add_argument('--gtk-client',type=Path,help='Real GTK CSD fixture, built from tests/client_frame_gtk.cpp')
    p.add_argument('--gtk-theme',default='adw-gtk3-dark')
    p.add_argument('--gtk-theme-dir',type=Path,help='Original GTK theme to copy into the disposable XDG data root')
    p.add_argument('--reference-gtk-theme',help='Use a distinct original GTK theme in KWin to validate a BWM integration against the reference')
    p.add_argument('--reference-gtk-theme-dir',type=Path)
    p.add_argument('--firefox',type=Path,help='Check a fresh offline browser geometry and its side/bottom shadow pixels against KWin')
    p.add_argument('--input-driver',type=Path,help='Guarded tests/traditional_drag_input.cpp fixture for CSD hit testing and gestures')
    p.add_argument('--csd-subsurface',action='store_true',help='Add a real wl_subsurface marker to the private GTK client')
    p.add_argument('--csd-opaque-subsurface',action='store_true',help='Add a frame-sized browser-like subsurface with an opaque content region')
    p.add_argument('--helper',type=Path,default=ROOT/'src/bwm-decorator/bwm-decorator',help='bwm-decorator for the decorated kind (Hyprland side)')
    p.add_argument('--trace',action='store_true',help='Retain only this fixture client protocol log beside its captures')
    p.add_argument('--hypr-blur',default='',help='Extra Lua fields for the nested Hyprland decoration.blur table (e.g. "size=8,passes=4")')
    p.add_argument('--blur-pattern',choices=('checker','edge','color-edge','distant'),default='checker',help='Background behind blur; distant checks contamination outside KWin capture bounds')
    p.add_argument('--user-no-blur',action='store_true',help='Add a user no_blur rule for the decorated window: Hyprland must not blur it even when asked')
    p.add_argument('--backends',default='hyprland,kwin',help='Compositors to run; comparisons need both')
    a=p.parse_args();scales=[float(v) for v in a.scales.split(',')];themes=a.themes.split(',')
    fixture_width,fixture_height=[int(v) for v in a.fixture_size.split(',')]
    if not (1<=fixture_width<=800 and 1<=fixture_height<=450):p.error('Fixture does not fit the private output')
    if a.kind=='csd' and (not a.gtk_client or not a.gtk_client.is_file()):p.error('--kind csd needs --gtk-client')
    if a.csd_opaque_subsurface and a.kind!='csd':p.error('--csd-opaque-subsurface needs --kind csd')
    if a.kind=='csd' and (a.effects or a.native_theme_blur):p.error('CSD fixture tests shadows without blur')
    if a.partial_damage and (not a.native_theme_blur or a.blur_pattern not in ('edge','color-edge')):p.error('--partial-damage needs native theme blur over edge or color-edge')
    if a.native_theme_blur and (a.effects or a.kind not in ('dialog','popup')):p.error('--native-theme-blur needs --kind dialog|popup without --effects')
    if a.effects and a.kind in ('dialog','popup'):p.error('The half-window blur fixture uses the tiles or decorated client; native windows use --native-theme-blur')
    if a.disable_native_blur and not a.native_theme_blur:p.error('--disable-native-blur needs --native-theme-blur')
    if a.kwin_blur and not (a.effects or a.native_theme_blur):p.error('--kwin-blur needs a blur fixture')
    if a.user_no_blur and (not a.effects or a.kind not in ('decorated','csd') or a.backends!='hyprland'):p.error('--user-no-blur needs --effects --kind decorated --backends hyprland')
    module=a.module.resolve();binary=a.binary.resolve()
    if not module.is_file() or not binary.is_file():p.error('Build and atomically install the candidate in build/ first')
    if module.parent==ROOT/'config/hypr/plugins':p.error('Use a separate candidate in build/, never the daily module')
    from PIL import Image,ImageChops,ImageStat,ImageFilter
    before=nested.snapshot();instances={v['instance'] for v in json.loads(hypr('instances','-j'))}
    clients=json.loads(hypr('-j','clients'))
    if any(c.get('class')=='aquamarine' for c in clients):p.error('Another nested compositor is open')
    dialogs={c['pid'] for c in clients if c.get('class')=='hyprland-dialog'}
    host=a.host_output or f'BWM-R6-SURFACES-{os.getpid()}';rule=f'bwm-r6-surfaces-{os.getpid()}';created=False;ruled=False
    if any(m['name']==host for m in json.loads(hypr('-j','monitors'))):p.error('Test host output is already in use')
    report={'version':2,'passed':False,'scope':'Native KDE shadows and effects in isolated compositors',
        'clientKind':a.kind,'effectsFixture':a.effects,'opacityProtocol':'wp_alpha_modifier_v1','cases':[]}
    captures=a.capture_dir.resolve() if a.capture_dir else None
    if captures:captures.mkdir(parents=True,exist_ok=True,mode=0o700)
    processes=[]
    try:
      with tempfile.TemporaryDirectory(prefix='bwm-r6-surface-build-') as b:
        build=Path(b);xml='/usr/share/plasma-wayland-protocols/fake-input.xml'
        subprocess.run(['wayland-scanner','client-header',xml,str(build/'fake-input-client.h')],check=True)
        subprocess.run(['wayland-scanner','private-code',xml,str(build/'fake-input-protocol.c')],check=True)
        subprocess.run(['cc','-fPIC','-c',str(build/'fake-input-protocol.c'),'-o',str(build/'protocol.o')],check=True)
        flags=shlex.split(subprocess.check_output(['pkg-config','--cflags','--libs','Qt6Gui','Qt6DBus','wayland-client'],text=True))
        capture_client=build/'capture'
        subprocess.run(['g++','-std=c++20','-fPIC','-O1','-I'+str(build),str(ROOT/'tests/r5_reference_client.cpp'),str(build/'protocol.o'),'-o',str(capture_client),*flags],check=True)
        hypr('output','create','headless',host);created=True
        hypr('eval','hl.monitor({output='+json.dumps(host)+',mode="2560x1600@60",position="20000x20000",scale=1})')
        monitor=wait(lambda:next((m for m in json.loads(hypr('-j','monitors')) if m['name']==host),None),'Host output missing')
        workspace=monitor['activeWorkspace']['id']
        hypr('eval',f'hl.window_rule({{name="{rule}",match={{class="^aquamarine$"}},workspace="{workspace} silent",no_initial_focus=true}})');ruled=True
        runtime=Path(os.environ.get('XDG_RUNTIME_DIR',f'/run/user/{os.getuid()}'))
        for theme in themes:
          for scale in scales:
            images={};states={};browser_images={}
            for backend in [v for v in ('hyprland','kwin') if v in a.backends.split(',')]:
              with tempfile.TemporaryDirectory(prefix='bwm-r6-surface-') as d:
                root=Path(d)
                for name in ('config','data','cache','state','runtime','defaults'):(root/name).mkdir(mode=0o700)
                color='BreezeLight' if theme=='breeze-light' else 'BreezeDark'
                (root/'config/kdeglobals').write_text(Path(f'/usr/share/color-schemes/{color}.colors').read_text()+'\n[KDE]\nwidgetStyle=Breeze\n')
                (root/'config/plasmarc').write_text('[Theme]\nname='+theme+'\n')
                gtk_name=a.reference_gtk_theme if backend=='kwin' and a.reference_gtk_theme else a.gtk_theme
                gtk_dir=a.reference_gtk_theme_dir if backend=='kwin' and a.reference_gtk_theme_dir else a.gtk_theme_dir
                if a.kind=='csd' and gtk_dir:
                    shutil.copytree(gtk_dir,root/'data/themes'/gtk_name)
                if a.kind=='csd':report.setdefault('fixtureGtkThemes',[]).append({'backend':backend,'theme':gtk_name,'scale':scale})
                theme_roots=[Path(os.environ.get('XDG_DATA_HOME',str(Path.home()/'.local/share'))),*[Path(v) for v in os.environ.get('XDG_DATA_DIRS','/usr/local/share:/usr/share').split(':')]]
                if a.kind in ('decorated','csd'):
                    # Use the original global theme's decoration in BOTH compositors.
                    # Do not silently substitute Breeze for another installed suite.
                    defaults=next((base/'plasma/look-and-feel'/theme/'contents/defaults' for base in theme_roots if (base/'plasma/look-and-feel'/theme/'contents/defaults').is_file()),None)
                    native=configparser.ConfigParser(interpolation=None,strict=False);native.optionxform=str
                    if defaults:native.read(defaults)
                    section='kwinrc][org.kde.kdecoration2'
                    library=native.get(section,'library',fallback='org.kde.breeze')
                    decoration=native.get(section,'theme',fallback='Breeze')
                    if library=='org.kde.kwin.aurorae' and decoration.startswith('__aurorae__svg__'):
                        name=decoration.removeprefix('__aurorae__svg__')
                        aurorae=next((base/'aurorae/themes'/name for base in theme_roots if (base/'aurorae/themes'/name).is_dir()),None)
                        if aurorae is None:raise FileNotFoundError('Original Aurorae decoration is missing: '+name)
                        shutil.copytree(aurorae,root/'data/aurorae/themes'/name)
                    deco=f'library={library}\ntheme={decoration}\n'
                    report.setdefault('fixtureDecorations',[]).append({'backend':backend,'theme':theme,'scale':scale,'library':library,'decoration':decoration})
                    # Two desktops: KDecoration hides «on all desktops» with only one, BWM has several.
                    (root/'config/kwinrc').write_text('[Desktops]\nNumber=2\nRows=1\n\n[Windows]\nPlacement=Centered\n\n[org.kde.kdecoration2]\n'+deco)
                source=next((base/'plasma/desktoptheme'/theme for base in theme_roots if (base/'plasma/desktoptheme'/theme).is_dir()),None)
                if source is None:raise FileNotFoundError('Installed Plasma style is missing: '+theme)
                shutil.copytree(source,root/'data/plasma/desktoptheme'/theme)
                env={k:v for k,v in os.environ.items() if not k.startswith(('DBUS_','QT_','QSG_','BWM_')) and k not in ('DISPLAY','WAYLAND_SOCKET','HYPRLAND_INSTANCE_SIGNATURE')}
                env.update(XDG_CONFIG_HOME=str(root/'config'),XDG_DATA_HOME=str(root/'data'),XDG_CACHE_HOME=str(root/'cache'),XDG_STATE_HOME=str(root/'state'),XDG_CONFIG_DIRS=str(root/'defaults'),
                    XDG_RUNTIME_DIR=str(root/'runtime'),DBUS_SYSTEM_BUS_ADDRESS='unix:path='+str(root/'no-system-bus'),BWM_R6_TEST_ROOT=str(root),
                    QSG_RHI_BACKEND='opengl',LANG='en_US.UTF-8',LANGUAGE='en')
                if a.effects:env['BWM_R6_EFFECTS']='1'
                if a.effects:env['BWM_R6_EFFECTS_PATTERN']=a.blur_pattern
                if a.native_theme_blur:env.update(BWM_R6_NATIVE_THEME_BLUR='1',BWM_R6_EFFECTS_PATTERN=a.blur_pattern)
                env['BWM_R6_CLIENT_KIND']=a.kind
                env.update(BWM_R6_WIDTH=str(fixture_width),BWM_R6_HEIGHT=str(fixture_height))
                env['BWM_R6_SVG_PREFIX']=a.svg_prefix
                if a.disable_native_blur:
                    kwinrc=root/'config/kwinrc'
                    kwinrc.write_text((kwinrc.read_text() if kwinrc.exists() else '')+'\n[Plugins]\nblurEnabled=false\n')
                if a.kwin_blur:
                    kwinrc=root/'config/kwinrc'
                    kwinrc.write_text((kwinrc.read_text() if kwinrc.exists() else '')+f'\n[Effect-blur]\nBlurStrength={a.blur_strength}\nSaturation={a.blur_saturation}\nNoiseStrength={a.blur_noise}\n')
                vendor=Path('/usr/share/glvnd/egl_vendor.d/10_nvidia.json')
                if vendor.is_file():env.update(GBM_BACKEND='nvidia-drm',__EGL_VENDOR_LIBRARY_FILENAMES=str(vendor))
                config=root/'bus.conf';config.write_text('<busconfig><type>session</type><listen>unix:path='+str(root/'runtime/bus')+'</listen><auth>EXTERNAL</auth><policy context="default"><allow own="*"/><allow send_destination="*"/><allow receive_sender="*"/></policy></busconfig>')
                bus=subprocess.Popen(['dbus-daemon','--config-file='+str(config),'--nofork','--print-address=1'],env=env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,start_new_session=True)
                processes.append(bus);env['DBUS_SESSION_BUS_ADDRESS']=bus.stdout.readline().strip()
                def launch(argv,name,child_env=None):
                    with (root/(name+'.log')).open('w') as log:child=subprocess.Popen([str(v) for v in argv],env=child_env or env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
                    processes.append(child);return child
                def run(argv,timeout=10):
                    r=subprocess.run([str(v) for v in argv],env=env,capture_output=True,text=True,timeout=timeout)
                    if r.returncode:raise RuntimeError(' '.join(str(v) for v in argv[:2])+': '+r.stdout[-1000:]+r.stderr[-1000:])
                    return r.stdout
                try:
                  width,height=round(1280*scale),round(800*scale)
                  if backend=='hyprland':
                    env.update(XDG_RUNTIME_DIR=str(runtime))
                    if a.kind in ('decorated','csd'):
                        helper_env=dict(env,QT_QPA_PLATFORM='offscreen');env['BWM_DECORATOR_SOCKET']=str(root/'deco.sock')
                        launch([a.helper.resolve(),'--socket',root/'deco.sock'],'helper',helper_env)
                        wait(lambda:(root/'deco.sock').exists(),'Disposable decorator socket missing')
                    config=root/'hyprland.lua';config.write_text(f'hl.monitor({{output="",mode="{width}x{height}",position="0x0",scale={scale}}})\n'+
                      ('hl.window_rule({name="fixture",match={class="^(bwm-r6-decorated|bwm-csd-native)$"},float=true,center=true,no_shadow=false})\n' if a.kind in ('decorated','csd') else '')+
                      ('hl.window_rule({name="user-no-blur",match={class="^(bwm-r6-decorated|bwm-csd-native)$"},no_blur=true})\n' if a.user_no_blur else '')+
                      'hl.config({general={border_size=0},misc={disable_hyprland_logo=true,disable_splash_rendering=true},animations={enabled=false},xwayland={enabled=false},input={follow_mouse=0},decoration={shadow={enabled=false},blur={enabled='+('true' if (a.effects or a.native_theme_blur) and not a.disable_native_blur else 'false')+(','+a.hypr_blur if a.hypr_blur else '')+'}}})\n')
                    argv=['Hyprland','--config',config]
                    if a.debugger:argv=['gdb','--batch','-ex','set pagination off','-ex','set debuginfod enabled off','-ex','handle SIGTERM nostop noprint pass','-ex','run','-ex','thread apply all bt','--args',*argv]
                    compositor=launch(argv,'compositor')
                    def our_instance():
                        for i in json.loads(hypr('instances','-j')):
                            if not a.debugger and i['pid']==compositor.pid:return i
                            if a.debugger and i['instance'] not in instances:
                                try:args=Path(f'/proc/{i["pid"]}/cmdline').read_bytes().split(b'\0')
                                except OSError:continue
                                if str(config).encode() in args:return i
                        return None
                    instance=wait(our_instance,'Nested compositor did not start',30)
                    signature=instance['instance'];env['WAYLAND_DISPLAY']=str(runtime/instance['wl_socket'])
                    outputs=wait(lambda:json.loads(hypr('-j','monitors',instance=signature)),'Nested output missing')
                    if abs(outputs[0]['scale']-scale)>.02:raise AssertionError('Wrong Hyprland scale')
                    if hypr('plugin','load',str(module),instance=signature,timeout=45).strip()!='ok':raise RuntimeError('Candidate load failed')
                    if a.trace_plugin:
                        if hypr('plugin','load',str(a.trace_plugin.resolve()),instance=signature,timeout=45).strip()!='ok':raise RuntimeError('Private diagnostic plugin load failed')
                    hypr('eval','hl.config({plugin={breezebars={enabled=true}}})',instance=signature)
                    if a.kind=='csd':
                        hypr('eval','hl.plugin.breezebars.client_frames({enabled=true})',instance=signature)
                    if a.kwin_blur:
                        settings=root/'state/bwm/plasma/kwin.lua';settings.parent.mkdir(parents=True,exist_ok=True)
                        settings.write_text('return {blur='+('false' if a.disable_native_blur else 'true')+
                            f',blurStrength={a.blur_strength},blurSaturation={a.blur_saturation},blurNoise={a.blur_noise}'+'}\n')
                        hypr('eval','dofile('+json.dumps(str(ROOT/'config/hypr/skins/plasma/hypr/kwin.lua'))+')',instance=signature)
                        status=json.loads(hypr('breezebars-blur',instance=signature))
                        if not status['supported']:raise AssertionError('Native blur hooks unavailable')
                    output=outputs[0]['name']
                    hypr('dispatch','hl.dsp.cursor.move({x=2,y=2})',instance=signature)
                  else:
                    env.pop('WAYLAND_DISPLAY',None)
                    # Plasma runs KWin with the KDE platform theme: title font from kdeglobals
                    # (Noto Sans 10), not the generic Qt fallback.
                    env.update(QT_QPA_PLATFORMTHEME='kde',KWIN_COMPOSE='O2',KWIN_SCREENSHOT_NO_PERMISSION_CHECKS='1',XDG_CURRENT_DESKTOP='KDE',XDG_SESSION_TYPE='wayland')
                    compositor=launch(['kwin_wayland','--virtual','--no-kactivities','--no-global-shortcuts','--width','1280','--height','800','--scale',str(scale),'--socket','r6-reference'],'compositor')
                    wait(lambda:(root/'runtime/r6-reference').exists(),'KWin did not start')
                    env['WAYLAND_DISPLAY']=str(root/'runtime/r6-reference')
                    run(['kscreen-doctor',f'output.Virtual-0.scale.{scale}'])
                    env['BWM_R5_REFERENCE_MARKER']=str(root/'reference.json')
                    (root/'reference.json').write_text(json.dumps({'pid':compositor.pid,'runtime':env['XDG_RUNTIME_DIR'],'display':env['WAYLAND_DISPLAY']}))
                  env.update(QT_QPA_PLATFORM='wayland',QT_QPA_PLATFORMTHEME='kde',BWM_R6_WAYLAND_DISPLAY=env['WAYLAND_DISPLAY'],BWM_R6_COMPOSITOR_PID=str(instance['pid'] if backend=='hyprland' else compositor.pid))
                  if backend=='hyprland':
                    if a.qml_policy_import_path:
                      env['QML_IMPORT_PATH']=str(a.qml_policy_import_path.resolve())
                      env['BWM_R6_QML_THEME_EFFECT_POLICY']=str(ROOT/'config/quickshell/ii/modules/plasma/runtime/NativeThemeEffects.qml')
                    else:env['BWM_R6_THEME_EFFECT_POLICY']='1'
                  fixture_env=dict(env,WAYLAND_DEBUG='client') if a.trace else env
                  if a.kind=='csd':
                    launch([binary],'backdrop',dict(env,BWM_R6_CLIENT_KIND='background'))
                    fixture_env.update(BWM_R6_GTK_THEME=gtk_name,GDK_BACKEND='wayland')
                    if a.csd_subsurface:fixture_env['BWM_R6_CSD_SUBSURFACE']='1'
                    if a.csd_opaque_subsurface:fixture_env['BWM_R6_CSD_OPAQUE_SUBSURFACE']='1'
                  fixture=launch([a.gtk_client.resolve() if a.kind=='csd' else binary],'client',fixture_env)
                  sequence=0;result={};backend_states={}
                  commands=[('plain',{'shadow':False}),('shadow',{'shadow':True}),('recreated',{'recreate':True}),
                    ('small',{'size':[17,11]}),('tiny',{'size':[4,20]}),('docked',{'size':[180,120],'borders':11}),
                    ('unset',{'shadow':False,'borders':15}),('hidden',{'visible':False}),('restored',{'visible':True,'shadow':True}),
                    ('opacity',{'opacity':.5}),('opacity-restored',{'opacity':1.0})]
                  if a.effects:commands=[('plain',{'shadow':False,'blur':False}),('blur',{'blur':True}),('blur-removed',{'blur':False})]
                  elif a.kind in ('decorated','csd'):commands=[('active',{}),('inactive',{'second':True}),('reactivated',{'second':False})]
                  if a.kind=='csd':commands += [('resized',{'size':[500,340]}),('restored-size',{'size':[420,280]}),('minimum',{'size':[1,1]}),('restored-minimum',{'size':[420,280]})]
                  elif a.kind in ('dialog','popup'):commands=[('normal',{}),('recreated',{'recreate':True}),('small',{'size':[17,11]}),('hidden',{'visible':False}),('restored',{'size':[180,120],'visible':True}),('opacity',{'opacity':.5}),('opacity-restored',{'opacity':1.0})]
                  if a.kind in ('dialog','popup'):
                    commands=[(name,dict(command,size=[fixture_width,fixture_height]) if name=='restored' else command) for name,command in commands]
                    if a.partial_damage:commands[2:2]=[('patch',{'patch':True}),('patch-restored',{'patch':False})]
                  for name,command in commands:
                    sequence+=1
                    target=root/'command.json';tmp=root/'next.json';tmp.write_text(json.dumps(dict(command,sequence=sequence)));tmp.replace(target)
                    def ready():
                        if fixture.poll() is not None:raise RuntimeError('Native fixture exited: '+(root/'client.log').read_text()[-2000:])
                        try:
                            state=json.loads((root/'state.json').read_text())
                            return state if state.get('sequence')==sequence else None
                        except (OSError,ValueError):return None
                    state=wait(ready,'Native fixture did not acknowledge command');backend_states[name]=state
                    if not state['created']:raise AssertionError('Native KWindowShadow creation failed')
                    if state['theme']!=(gtk_name if a.kind=='csd' else theme):raise AssertionError('Native Plasma style fell back: '+str(state))
                    if abs(state['dpr']-scale)>.02:raise AssertionError('Wrong client DPR: '+str(state))
                    if backend=='hyprland':
                        state['protocol']=json.loads(hypr('-j','breezebars-shadows',instance=signature))
                        if a.kind in ('decorated','csd'):
                            def decorated():
                                csd=json.loads(hypr('-j','breezebars-csd',instance=signature))
                                report['lastFrameState']=[{k:w.get(k) for k in ('class','pid','kind','shadow','ready','reason')} for w in csd['windows']]
                                own=[w for w in csd['windows'] if w['class']==('bwm-csd-native' if a.kind=='csd' else 'bwm-r6-decorated')]
                                expected=2 if command.get('second') else 1
                                return own if len(own)==expected and all(w['kind']==('none' if a.kind=='csd' else 'kde') for w in own) else None
                            state['decoration']=wait(decorated,'Native KDecoration never arrived')
                    if backend=='hyprland' and a.kind=='csd':
                        state['clientFrame']=json.loads(hypr('breezebars-client-frame',instance=signature))
                        state['clients']=[{k:w[k] for k in ('pid','at','size','xwayland')} for w in json.loads(hypr('-j','clients',instance=signature)) if w['class']=='bwm-csd-native']
                    # The first decorated frame can be followed by a settled one.
                    time.sleep(1.0 if a.kind in ('decorated','csd') and sequence==1 else .25);path=root/(name+'.png')
                    if backend=='hyprland':run(['grim','-o',output,path])
                    else:run([capture_client,'capture',path,'workspace'])
                    if captures:shutil.copy2(path,captures/f'{theme}-{scale}-{backend}-{name}.png')
                    with Image.open(path) as im:
                        # Exclude compositor notifications/cursor, not any shadow:
                        # a 128-logical-pixel margin encloses the complete native tiles.
                        region=tuple(round(v*scale) for v in (192,92,320+fixture_width+128,220+fixture_height+128))
                        rgb=im.convert('RGB')
                        if a.kind in ('decorated','csd') and a.effects:
                            # Translucent #80707070 over the checkerboard. Qt clears with the
                            # straight colour and compositors read it premultiplied: 0x70 + bg/2,
                            # 0x90/0xd0 inside the window, 0x40/0xc0 outside. Found once without
                            # blur; the window does not move.
                            if name=='plain':
                                grey=rgb.convert('L')
                                mask=grey.point(lambda v:1 if abs(v-0x90)<=3 or abs(v-0xd0)<=3 else 0)
                                # Rows and columns crossing the window (360x240 logical); stray
                                # pixels with those values elsewhere never add up to that.
                                data=mask.get_flattened_data();w,h=mask.size;need=round(200*scale)
                                rows=[y for y in range(h) if sum(data[y*w:(y+1)*w])>=need]
                                cols=[x for x in range(w) if sum(data[x::w])>=round(150*scale)]
                                if not rows or not cols:raise AssertionError('Translucent decorated fixture not found')
                                effect_box=(cols[0]-2,rows[0]-2,cols[-1]+3,rows[-1]+3)
                            m=round(128*scale);box=effect_box
                            region=(box[0]-m,box[1]-m,box[2]+m,box[3]+m);state.setdefault('contentBox',list(box))
                        elif a.kind in ('decorated','csd'):
                            # Placement may differ between compositors: align on the
                            # fixture content colour, then keep 128 logical px around it.
                            mask=ImageChops.difference(rgb,Image.new('RGB',rgb.size,(0x2a,0x6f,0x97))).convert('L').point(lambda v:255 if v<=3 else 0)
                            # Erode first: a few cursor pixels can share the fixture colour.
                            box=mask.filter(ImageFilter.MinFilter(5)).getbbox()
                            box=box and (box[0]-2,box[1]-2,box[2]+2,box[3]+2)
                            if not box:raise AssertionError('Decorated fixture content not found in '+name)
                            m=round(128*scale)
                            region=(0,0,rgb.width,rgb.height) if command.get('maximized') else (box[0]-m,box[1]-m,box[2]+m,box[3]+m)
                            state.setdefault('contentBox',list(box))
                        result[name]=rgb.crop(region)
                  images[backend]=result;states[backend]=backend_states
                  if backend=='hyprland' and a.kind=='csd':
                    def client_source(source):
                        wins=json.loads(hypr('-j','breezebars-csd',instance=signature))['windows']
                        return next((w for w in wins if w['class']=='bwm-csd-native' and w['shadow']==source),None)
                    wait(lambda:client_source('client-buffer'),'Native client shadow never arrived')
                    hypr('eval','hl.plugin.breezebars.client_frames({enabled=false})',instance=signature)
                    wait(lambda:client_source('shadow-only'),'Disabling native CSD did not restore the former contract')
                    hypr('eval','hl.plugin.breezebars.client_frames({enabled=true})',instance=signature)
                    wait(lambda:client_source('client-buffer'),'Reenabling native CSD did not restore the client buffer')
                    hypr('reload',instance=signature)
                    if json.loads(hypr('breezebars-client-frame',instance=signature))['enabled']:raise AssertionError('Reload did not reset CSD opt-in')
                    hypr('eval','hl.plugin.breezebars.client_frames({enabled=true})',instance=signature)
                    wait(lambda:client_source('client-buffer'),'Native CSD did not recover after reload')
                    primary=next(w for w in json.loads(hypr('breezebars-client-frame',instance=signature))['windows'] if w['pid']==fixture.pid)
                    if a.input_driver:
                        input_env=dict(env,BWM_TRADITIONAL_NESTED='1',BWM_TRADITIONAL_PEER_PID=str(instance['pid']),BWM_TRADITIONAL_CONFIG=str(config))
                        wrong=subprocess.run([a.input_driver.resolve()],env=dict(input_env,BWM_TRADITIONAL_PEER_PID=str(instance['pid']+1000000)),capture_output=True,timeout=5)
                        if wrong.returncode!=4:raise AssertionError('Input guard accepted the wrong compositor peer')
                        driver=subprocess.Popen([a.input_driver.resolve()],env=input_env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1,start_new_session=True)
                        processes.append(driver)
                        if driver.stdout.readline().strip()!='ready':raise AssertionError('Private input driver did not start')
                        def pointer(command):
                            driver.stdin.write(command+'\n');driver.stdin.flush()
                            if driver.stdout.readline().strip()!='ok':raise AssertionError('Private pointer request failed')
                        def move(x,y):pointer(f'move {round(x)} {round(y)} 1280 800')
                        def current_client():
                            return next(w for w in json.loads(hypr('-j','clients',instance=signature)) if w['address']==primary['address'] and w['pid']==fixture.pid)
                        c=current_client();header=states[backend]['restored-minimum']['headerHeight']
                        move(c['at'][0]+50,c['at'][1]+header+60);pointer('down');pointer('up');time.sleep(.15)
                        sequence+=1;(root/'command.json').write_text(json.dumps({'sequence':sequence}))
                        hit=wait(ready,'GTK did not report the private click')
                        if hit['clicks']!=1 or abs(hit['clickX']-50)>1 or abs(hit['clickY']-60)>1:raise AssertionError('Client shadow margin shifted body input: '+str(hit))
                        before_move=current_client();x,y=before_move['at'];w,h=before_move['size']
                        move(x+w/2,y+20);pointer('down');time.sleep(.1)
                        # GTK starts xdg.move only after crossing its drag threshold.
                        move(x+w/2+40,y+44);time.sleep(.2)
                        drag_start=current_client()
                        for dx,dy in ((70,42),(100,60),(140,84)):
                            move(x+w/2+dx,y+20+dy);time.sleep(.12)
                        pointer('up');time.sleep(.3)
                        after_move=current_client()
                        if after_move['size']!=before_move['size'] or abs(after_move['at'][0]-drag_start['at'][0]-100)>2 or abs(after_move['at'][1]-drag_start['at'][1]-60)>2:raise AssertionError('Native CSD title drag changed size or lost its grab: '+str({key:[drag_start[key],after_move[key]] for key in ('at','size')}))
                        x,y=after_move['at'];w,h=after_move['size']
                        move(x+w+5,y+h+5);time.sleep(.1);pointer('down');time.sleep(.1);move(x+w+85,y+h+45);time.sleep(.2);pointer('up');time.sleep(.4)
                        after_resize=current_client()
                        if after_resize['size'][0]<w+40 or after_resize['size'][1]<h+20:raise AssertionError('Native CSD resize edge did not follow the pointer: '+str([after_move['size'],after_resize['size']]))
                        stop(driver)
                        report.setdefault('clientFrameInput',[]).append({'theme':theme,'scale':scale,'bodyCoordinates':[hit['clickX'],hit['clickY']],
                            'wrongPeerRejected':True,'dragBefore':before_move['at'],'dragAfter':after_move['at'],'resizeBefore':after_move['size'],'resizeAfter':after_resize['size']})
                    for sign in ('+','-'):
                        hypr('eval',f'hl.dispatch(hl.dsp.window.tag({{tag="{sign}bwm-keep-geometry",window=hl.get_window({json.dumps(primary["address"])})}}))',instance=signature)
                        wait(lambda:client_source('shadow-only' if sign=='+' else 'client-buffer'),'CSD geometry opt-out did not reconcile the protocol')
                    for mode in (0,1):
                        for action in ('set','unset'):
                            hypr('eval',f'hl.dispatch(hl.dsp.window.fullscreen({{mode={mode},action="{action}",window=hl.get_window({json.dumps(primary["address"])})}}))',instance=signature)
                            time.sleep(.5)
                            if action=='unset':wait(lambda:client_source('client-buffer'),'Native CSD shadow did not recover after fullscreen/maximize')
                            else:
                                def constrained_frame():
                                    data=json.loads(hypr('breezebars-client-frame',instance=signature))
                                    own=next((w for w in data['windows'] if w['address']==primary['address']),None)
                                    return own if own and own['window']==own['geometry'][2:] and own['geometry'][:2]==[0,0] else None
                                wait(constrained_frame,'Constrained CSD window kept a shadow inset or mismatched geometry')
                    report.setdefault('clientFrameConstraints',[]).append({'theme':theme,'scale':scale,'fullscreenAndMaximizeRestore':True})
                    report.setdefault('clientFrameLifecycle',[]).append({'theme':theme,'scale':scale,'disableEnableReload':True})
                  if a.firefox and a.kind=='csd':
                    # Check actual browser pixels as well as geometry. The generic GTK
                    # fixture cannot stand in for the browser's opaque subsurfaces.
                    # All files, processes, display and bus belong to this test root.
                    # Close gracefully and retain the shutdown check. No previous
                    # fixture may contaminate the browser's uniform background.
                    sequence+=1;(root/'command.json').write_text(json.dumps({'sequence':sequence,'quit':True}))
                    fixture.wait(5)
                    if fixture.returncode:raise AssertionError('Fixture failed before browser test')
                    profile=root/'browser-profile';profile.mkdir()
                    prefs={'browser.shell.checkDefaultBrowser':False,'browser.startup.homepage_override.mstone':'ignore',
                        'browser.aboutwelcome.enabled':False,'termsofuse.bypassNotification':True,
                        'startup.homepage_welcome_url':'about:blank','startup.homepage_welcome_url.additional':'about:blank',
                        'browser.newtabpage.enabled':False,'toolkit.telemetry.reportingpolicy.firstRun':False,
                        'datareporting.policy.dataSubmissionEnabled':False,'extensions.update.enabled':False,
                        'network.proxy.type':1,'network.proxy.http':'127.0.0.1','network.proxy.http_port':9,
                        'network.proxy.ssl':'127.0.0.1','network.proxy.ssl_port':9,'network.trr.mode':5}
                    (profile/'user.js').write_text(''.join(f'user_pref({json.dumps(k)},{json.dumps(v)});\n' for k,v in prefs.items()))
                    page=root/'browser.html';page.write_text('<!doctype html><title>BWM offline shadow fixture</title><style>html,body{margin:0;width:100%;height:100%;background:#d7e9f1;overflow:hidden}</style>')
                    if backend=='hyprland':hypr('eval','hl.window_rule({name="browser-fixture",match={class="^firefox.*$"},float=true,center=true,no_shadow=false})',instance=signature)
                    browser=launch([a.firefox.resolve(),'--no-remote','--profile',profile,'--width','720','--height','500',page.as_uri()],'browser',
                        dict(env,GTK_THEME=gtk_name,MOZ_ENABLE_WAYLAND='1',MOZ_CRASHREPORTER_DISABLE='1'))
                    if backend=='hyprland':
                        def browser_frame():
                            data=json.loads(hypr('breezebars-client-frame',instance=signature))
                            return next((w for w in data['windows'] if w['pid']==browser.pid and w['geometry'][0]>0),None)
                        frame=wait(browser_frame,'Fresh browser did not expose a native client frame',40)
                    def browser_capture():
                        if browser.poll() is not None:raise AssertionError('Private browser exited')
                        path=root/'browser.png'
                        if backend=='hyprland':run(['grim','-o',output,path])
                        else:run([capture_client,'capture',path,'workspace'])
                        with Image.open(path) as image:rgb=image.convert('RGB')
                        if captures:rgb.save(captures/f'{theme}-{scale}-{backend}-browser-fixture.png')
                        mask=ImageChops.difference(rgb,Image.new('RGB',rgb.size,(0xd7,0xe9,0xf1))).convert('L').point(lambda v:255 if v<=1 else 0)
                        box=mask.filter(ImageFilter.MinFilter(5)).getbbox()
                        if not box or box[2]-box[0]<round(400*scale):return None
                        box=(box[0]-2,box[1]-2,box[2]+2,box[3]+2)
                        return rgb,box
                    wait(browser_capture,'Offline browser content did not appear',45);time.sleep(1)
                    rgb,box=browser_capture();m=round(64*scale)
                    # Compare sides and bottom against a uniform native background;
                    # text/toolbars and the separately tested GTK header are excluded.
                    region=(box[0]-m,box[1]+round(24*scale),box[2]+m,box[3]+m)
                    if min(region[:2])<0 or region[2]>rgb.width or region[3]>rgb.height:
                        raise AssertionError('Browser shadow capture extends beyond the test output')
                    ring=rgb.crop(region);ring.paste((128,128,128),(m,0,ring.width-m,ring.height-m))
                    browser_images[backend]=ring
                    if captures:ring.save(captures/f'{theme}-{scale}-{backend}-browser-exterior.png')
                    report.setdefault('browserFrames',[]).append({'backend':backend,'theme':theme,'scale':scale,'contentBox':box,'sideAndBottomSize':ring.size})
                    if backend=='hyprland':
                        for width,height in ((900,560),(700,440),(960,620)):
                            hypr('eval',f'hl.dispatch(hl.dsp.window.resize({{x={width},y={height},relative=false,window=hl.get_window({json.dumps(frame["address"])} )}}))',instance=signature)
                            time.sleep(.8)
                            frame=wait(lambda:(w:=browser_frame()) and w['window']==w['geometry'][2:] and w['reported']==w['window'] and w,
                                'Browser surface and compositor geometry diverged')
                            report.setdefault('browserGeometry',[]).append({'theme':theme,'scale':scale,'requested':[width,height],**frame})
                    stop(browser)
                  if backend=='hyprland' and a.kwin_blur:
                    status=json.loads(hypr('breezebars-blur',instance=signature))
                    report.setdefault('nativeBlur',[]).append(dict(theme=theme,scale=scale,**status))
                    if not a.disable_native_blur and not a.user_no_blur and not status['frames']:raise AssertionError('Native blur renderer was never exercised: '+str(status))
                    if status['shaderFailed'] or status['glError']:raise AssertionError('Native blur shader failed: '+str(status))
                  if backend=='hyprland' and a.native_theme_blur and a.disable_native_blur:
                    cycle=[]
                    for enabled in (True,False):
                      sequence+=1
                      (root/'command.json').write_text(json.dumps({'sequence':sequence,'blurSetting':enabled}))
                      state=wait(ready,'Native selector cycle did not acknowledge configuration')
                      expected=['translucent'] if enabled else []
                      if state['imageSelectors']!=expected:raise AssertionError('Native selector did not follow blur setting: '+str(state))
                      cycle.append({'blurEnabled':enabled,'selectors':state['imageSelectors'],'svgSource':state['svgSource']})
                    report.setdefault('selectorCycles',[]).append({'theme':theme,'scale':scale,'states':cycle})
                  sequence+=1;(root/'command.json').write_text(json.dumps({'sequence':sequence,'quit':True}));fixture.wait(5)
                  if fixture.returncode:raise AssertionError('Fixture failed on shutdown')
                  if backend=='hyprland':
                    def released():
                        state=json.loads(hypr('-j','breezebars-shadows',instance=signature))
                        if a.kwin_blur and json.loads(hypr('breezebars-blur',instance=signature))['captures']:return None
                        return state if not any(state[key] for key in ('surfaces','objects','applied','queued')) else None
                    empty=wait(released,'Shadow resources survived the native client')
                    report.setdefault('resourceCleanup',[]).append(dict(theme=theme,scale=scale,**empty))
                    if a.kind in ('decorated','csd'):
                        stop(compositor)
                        if a.debugger or a.trace_plugin:
                            report['debuggerLog']=(root/'compositor.log').read_text(errors='replace')[-24000:]
                            if 'received signal SIGSEGV' in report['debuggerLog']:raise AssertionError('Private compositor crashed; debugger backtrace retained')
                        if compositor.returncode not in (0,-signal.SIGTERM):raise AssertionError('Compositor failed at shutdown: '+str(compositor.returncode))
                        raise _Done()
                    # A second client remains mapped with a live shadow while the
                    # compositor exits. Plugin teardown must retire every resource
                    # before its callbacks/code are unloaded.
                    (root/'command.json').write_text(json.dumps({'sequence':1,'shadow':True}))
                    (root/'state.json').unlink(missing_ok=True)
                    live=launch([binary],'live-shutdown-client')
                    wait(lambda:(root/'state.json').exists() or live.poll() is not None,'Live shutdown client did not start')
                    if live.poll() is not None:raise AssertionError('Live shutdown client failed')
                    before_exit=json.loads(hypr('-j','breezebars-shadows',instance=signature))
                    if before_exit['applied']<1:raise AssertionError('No live shadow at compositor teardown')
                    stop(compositor)
                    if compositor.returncode not in (0,-signal.SIGTERM):raise AssertionError('Compositor failed at live-shadow shutdown: '+str(compositor.returncode))
                    report.setdefault('liveResourceShutdown',[]).append({'theme':theme,'scale':scale,'passed':True,'resourcesBeforeExit':before_exit})
                except _Done:
                  pass
                except Exception:
                  report['failureLogs']={name:(root/(name+'.log')).read_text(errors='replace')[-1800:] for name in ('compositor','client') if (root/(name+'.log')).exists()}
                  for crash in (root/'cache/hyprland').glob('hyprlandCrashReport*'):
                    trace=crash.read_text(errors='replace');start=trace.find('Backtrace');report['failureTrace']=trace[start:start+2500] if start>=0 else 'No backtrace'
                  raise
                finally:
                  for child in reversed(processes):stop(child)
                  if a.trace and captures and (root/'client.log').exists():shutil.copy2(root/'client.log',captures/f'{theme}-{scale}-{backend}-client.log')
            if len(browser_images)==2:
                original,current=browser_images['kwin'],browser_images['hyprland']
                if original.size!=current.size:raise AssertionError('Browser viewport sizes differ: '+str([original.size,current.size]))
                delta=ImageChops.difference(current,original)
                maximum=max(v[1] for v in delta.getextrema())
                entry={'theme':theme,'scale':scale,'maxChannelError':maximum,'pixelsAboveTwo':sum(max(px)>2 for px in delta.get_flattened_data())}
                report.setdefault('browserShadows',[]).append(entry)
                if maximum>1:raise AssertionError('Actual browser exterior differs from KWin: '+str(entry))
            # Decorated windows sit at different places in each compositor over a fixed pattern:
            # their blur semantics are checked per backend below, not pixel by pixel.
            for name in (name for name,_ in commands if name!='plain' and len(images)==2 and not (a.kind in ('decorated','csd') and a.effects)):
              ref,own=images['kwin'],images['hyprland']
              original,current=ref[name],own[name]
              if original.size!=current.size:raise AssertionError(f'Output sizes differ: {original.size} / {current.size}')
              delta=ImageChops.difference(current,original)
              entry={'theme':theme,'scale':scale,'case':name,'sameSize':True,'maxChannelError':max(v[1] for v in delta.getextrema()),
                'meanChannelError':ImageStat.Stat(delta).mean,'differentPixels':sum(any(v) for v in delta.get_flattened_data()),
                'differenceBounds':delta.getbbox(),'kwin':states['kwin'][name],'hyprland':states['hyprland'][name]}
              report['cases'].append(entry);print(json.dumps({k:v for k,v in entry.items() if k not in ('kwin','hyprland')}),flush=True)
              if a.kind=='csd':
                # Compare the exterior only. Interior cursor/text pixels and the second
                # window are not shadows and must not hide a missing exterior frame.
                exterior=delta.copy();state=states['kwin'][name]
                box=state['contentBox'];cw=box[2]-box[0];ch=box[3]-box[1];m=round(128*scale)
                top=m-round(state['headerHeight']*scale)
                exterior.paste((0,0,0),(m,top,m+cw,m+ch))
                entry['exteriorMaxChannelError']=max(v[1] for v in exterior.getextrema())
                entry['exteriorPixelsAboveTwo']=sum(max(px)>2 for px in exterior.get_flattened_data())
                if entry['exteriorMaxChannelError']>1:raise AssertionError(f'{theme}: exterior CSD shadow differs from KWin in {name}: {entry["exteriorMaxChannelError"]}/255')
                if a.reference_gtk_theme and name!='inactive' and entry['maxChannelError']>1:
                  raise AssertionError('BWM GTK integration changed the original frame/radii/content: '+str(entry['maxChannelError']))
                if a.csd_subsurface:
                  for backend_image in (original,current):
                    marker=ImageChops.difference(backend_image,Image.new('RGB',backend_image.size,(0xe8,0x90,0x37))).convert('L').point(lambda v:255 if v<=1 else 0).getbbox()
                    if not marker:raise AssertionError('Native subsurface marker never appeared')
                    if backend_image is original:marker_ref=marker
                    elif marker!=marker_ref:raise AssertionError('CSD subsurface offset differs from KWin: '+str([marker_ref,marker]))
                  entry['subsurfaceBounds']=list(marker_ref)
              # With blur disabled this is a direct alpha/resource comparison,
              # not a heuristic blur-kernel calibration. A theme may not become
              # more opaque, select a different SVG, or lose transparency.
              if a.native_theme_blur and a.disable_native_blur and states['hyprland'][name]['svgSha256']!=states['kwin'][name]['svgSha256']:
                raise AssertionError(f'{theme}: original theme resource differs from KWin in {name}')
              if a.native_theme_blur and a.disable_native_blur and name!='opacity' and entry['maxChannelError']>1:
                raise AssertionError(f'{theme}: native theme alpha differs from KWin in {name}: {entry["maxChannelError"]}/255')
              if a.kwin_blur and entry['maxChannelError']>((10 if name=='opacity' else 8)+a.blur_noise):
                raise AssertionError(f'{theme}: native blur differs from KWin in {name}: {entry["maxChannelError"]}/255')
            if a.kind in ('decorated','csd') and not a.effects and len(images)==2:
              # Shadow presence must match KWin: some Aurorae themes ship none.
              counts={}
              for backend in images:
                ring=images[backend]['active'].copy();w,h=ring.size;m=round(128*scale)
                ring.paste(Image.new('RGB',(w-2*m+2*round(40*scale),h-2*m+2*round(40*scale)),(0x80,0x80,0x80)),(m-round(40*scale),m-round(40*scale)))
                counts[backend]=sum(any(abs(c-0x80)>2 for c in px) for px in ring.get_flattened_data())
              if (counts['hyprland']>=100)!=(counts['kwin']>=100):raise AssertionError(f'Decoration shadow presence differs from KWin: {counts}')
            for backend in images:
              if a.kind=='csd':
                own=images[backend]
                exterior=[]
                for name in ('active','reactivated'):
                  image=own[name].copy();state=states[backend][name];box=state['contentBox']
                  cw=box[2]-box[0];ch=box[3]-box[1];m=round(128*scale)
                  image.paste((128,128,128),(m,m-round(state['headerHeight']*scale),m+cw,m+ch))
                  exterior.append(image)
                shadow=sum(max(abs(v-128) for v in px)>2 for px in exterior[0].get_flattened_data())
                if shadow<100:raise AssertionError(f'{backend}: native CSD exterior shadow missing')
                if ImageChops.difference(*exterior).getbbox():raise AssertionError(f'{backend}: exterior CSD shadow changes after reactivation')
                report.setdefault('clientFrames',[]).append({'backend':backend,'theme':theme,'scale':scale,'shadowPixels':shadow})
                continue
              if a.kind in ('decorated','csd') and not a.effects:
                own=images[backend];ring=own['active'].copy();w,h=ring.size;m=round(128*scale)
                inner=Image.new('RGB',(w-2*m+2*round(40*scale),h-2*m+2*round(40*scale)),(0x80,0x80,0x80))
                ring.paste(inner,(m-round(40*scale),m-round(40*scale)))
                shadow=sum(any(abs(c-0x80)>2 for c in px) for px in ring.get_flattened_data())
                # The first frame must already be the settled one, as in KWin: a decoration
                # created active once kept an Aurorae shadow sized without its borders.
                moved=sum(max(px)>2 for px in ImageChops.difference(own['reactivated'],own['active']).get_flattened_data())
                if moved:raise AssertionError(f'{backend}: reactivation changed the decorated window ({moved} pixels)')
                if ImageChops.difference(own['inactive'],own['active']).getbbox() is None:raise AssertionError(backend+': focus change did not repaint the decoration')
                report.setdefault('decorationShadows',[]).append({'backend':backend,'theme':theme,'scale':scale,'shadowPixelsOutsideFrame':shadow,'reactivationPixelsAboveTwo':moved})
                continue
              if a.kind in ('dialog','popup'):
                own=images[backend]
                if ImageChops.difference(own['opacity'],own['normal']).getbbox() is None:raise AssertionError(backend+': native opacity was not applied')
                if a.partial_damage:
                  changed=sum(any(v) for v in ImageChops.difference(own['patch'],own['normal']).get_flattened_data())
                  if not changed:raise AssertionError(backend+': patch has no visible effect; choose a translucent fixture style')
                  report.setdefault('partialRepaints',[]).append({'backend':backend,'theme':theme,'scale':scale,'changedPixels':changed})
                lifecycle={}
                for name in ('recreated','restored','opacity-restored',*(['patch-restored'] if a.partial_damage else [])):
                  lifecycle[name]=max(v[1] for v in ImageChops.difference(own[name],own['normal']).getextrema())
                  if lifecycle[name]>1:raise AssertionError(backend+': native dialog lifecycle changed its image: '+name)
                report.setdefault('nativeDialogs',[]).append({'backend':backend,'theme':theme,'scale':scale,
                  'lifecycleExact':not any(lifecycle.values()),'lifecycleMaxChannelErrors':lifecycle})
                continue
              if a.effects:
                own=images[backend];change=ImageChops.difference(own['blur'],own['plain'])
                # Fixture starts at (320,220); crop starts at (192,92). Only
                # its left half requested blur. Exclude the shared boundary.
                inside=tuple(round(v*scale) for v in (132,132,212,244))
                outside=tuple(round(v*scale) for v in (222,132,304,244))
                if a.kind in ('decorated','csd'):
                  # Content box in the crop: 128 logical px margin plus the 2 px detection margin
                  m=round(128*scale);w,h=own['plain'].size;half=m+2+(w-2*m-4)//2;e=round(6*scale)
                  inside=(m+2+e,m+2+e,half-e,h-m-2-e);outside=(half+e,m+2+e,w-m-2-e,h-m-2-e)
                affected=sum(any(v) for v in change.crop(inside).get_flattened_data())
                leaked=sum(any(v) for v in change.crop(outside).get_flattened_data())
                if a.user_no_blur:
                  if affected or leaked:raise AssertionError(f'{backend}: a user no_blur rule must win ({affected} inside, {leaked} outside)')
                elif a.blur_pattern=='distant':
                  # A uniform local background is unchanged in KWin (apart from
                  # its dithering). Record contamination by Hyprland's global blur.
                  if leaked:raise AssertionError(f'{backend}: blur leaked outside its requested region')
                elif affected<100 or leaked:raise AssertionError(f'{backend}: native blur region failed ({affected} inside, {leaked} outside)')
                if ImageChops.difference(own['blur-removed'],own['plain']).getbbox():raise AssertionError(backend+': blur remnants after disabling')
                report.setdefault('blurRegions',[]).append({'backend':backend,'theme':theme,'scale':scale,'changedPixelsInside':affected,'changedPixelsOutside':leaked,'removalExact':True})
                continue
              own=images[backend];changes=ImageChops.difference(own['shadow'],own['plain']);affected=sum(any(v) for v in changes.get_flattened_data())
              if ImageChops.difference(own['opacity'],own['shadow']).getbbox() is None:raise AssertionError(backend+': native opacity was not applied')
              if ImageChops.difference(own['opacity-restored'],own['shadow']).getbbox():raise AssertionError(backend+': opacity restore changed the shadow')
              if affected<100:raise AssertionError(f'{backend}: no measurable shadow ({affected})')
              if ImageChops.difference(own['unset'],own['plain']).getbbox():raise AssertionError(backend+': shadow remnants after unset')
              if ImageChops.difference(own['recreated'],own['shadow']).getbbox():raise AssertionError(backend+': surface recreation changed the shadow')
              if ImageChops.difference(own['restored'],own['shadow']).getbbox():raise AssertionError(backend+': reopening changed the shadow')
              report.setdefault('profiles',[]).append({'backend':backend,'theme':theme,'scale':scale,'changedPixels':affected,'bounds':changes.getbbox(),
                  'horizontalAlphaProfile':[round(max(changes.getpixel((x,round((280-92)*scale))))/128,6) for x in range(round((270-192)*scale),round((550-192)*scale))]})
        report['passed']=True
        report['nativeBlurParityVerified']=bool(a.kwin_blur and len(images)==2 and report['cases'])
        report['gpuParityWithinOneChannelUnit']=all(case['maxChannelError']<=1 for case in report['cases'])
        report['nativeThemeAlphaVerified']=bool(a.native_theme_blur and a.disable_native_blur and len(images)==2
            and all(case['maxChannelError']<=1 for case in report['cases'] if case['case']!='opacity'))
    except Exception as error:report.update(passed=False,error=str(error))
    finally:
        for child in reversed(processes):stop(child)
        # The user may keep working during an isolated render test. Only undo
        # cleanup's own focus/cursor handover if the daily input state was still
        # the original one immediately before removing our temporary output.
        live_before_cleanup=nested.snapshot()
        restore_input=all(live_before_cleanup[key]==before[key] for key in ('focus','cursor'))
        if created:hypr('output','remove',host)
        if ruled:hypr('reload');time.sleep(.4)
        for client in json.loads(hypr('-j','clients')):
            if client.get('class')!='hyprland-dialog' or client['pid'] in dialogs:continue
            try:
                args=Path(f'/proc/{client["pid"]}/cmdline').read_bytes().split(b'\0')
                if any(b'An application aquamarine - WAYLAND-1 - aquamarine is not responding.' in arg for arg in args):os.kill(client['pid'],signal.SIGTERM)
            except (FileNotFoundError,ProcessLookupError):pass
        if restore_input:nested.restore_session(before)
        report['concurrentInputDetected']=not restore_input
        after=nested.snapshot();report['sessionUnchanged']=after==before
        report['sessionDifferences']=[key for key in before if before[key]!=after[key]]
        if before['monitors']!=after['monitors']:
            report['monitorSnapshots']={'before':before['monitors'],'after':after['monitors']}
        report['cleanupVerified']=all(child.poll() is not None for child in processes) and {i['instance'] for i in json.loads(hypr('instances','-j'))}<=instances
        report['configErrors']=hypr('configerrors').strip()
        report['renderChecksPassed']=report['passed']
        report['passed']=report['passed'] and report['sessionUnchanged'] and report['cleanupVerified'] and not report['configErrors']
        a.report.parent.mkdir(parents=True,exist_ok=True);a.report.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps({k:report.get(k) for k in ('passed','error','sessionUnchanged','cleanupVerified')}),flush=True)
    return 0 if report['passed'] else 1

if __name__=='__main__':raise SystemExit(main())
