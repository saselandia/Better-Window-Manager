#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only validation of the actual native tables, in an offscreen Qt window.
Run from the checkout with Breeze active and the integration installed.
"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import sys

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('monitor_check',ROOT/'config/hypr/skins/plasma/scripts/system-monitor.py')
monitor=importlib.util.module_from_spec(spec);spec.loader.exec_module(monitor)
if monitor.current_skin()!='plasma':
    raise SystemExit('La prueba del lanzador necesita Breeze activo; no cambia de skin.')

def check(*args):
    env={**os.environ,'QT_QPA_PLATFORM':'offscreen','QT_QPA_PLATFORMTHEME':'kde',
         'QT_QPA_GENERIC_PLUGINS':'','QT_QUICK_BACKEND':'software','QT_QUICK_CONTROLS_STYLE':'org.kde.desktop'}
    prefix=monitor.data_home()/'bwm/system-monitor-integration'
    with tempfile.TemporaryDirectory(prefix='bwm-monitor-render-') as tmp:
        image=Path(tmp)/'group.png'
        result=subprocess.run([str(ROOT/'build/bwm-system-monitor/check-tables'),
            str(Path(__file__).with_suffix('.qml')),str(image),str(prefix)],
            capture_output=True,text=True,timeout=12,env=env)
        output=result.stdout+result.stderr
        (ROOT/'build/bwm-system-monitor-tables.log').write_text(output)
        lines=[line.split('BWM_NATIVE_TABLE=',1)[1] for line in output.splitlines() if 'BWM_NATIVE_TABLE=' in line]
        if result.returncode or not lines or not image.is_file() or 'Binding loop' in output or 'ReferenceError' in output or 'TypeError' in output:
            print(output,file=sys.stderr);raise SystemExit(result.returncode or 1)
        print(json.dumps(json.loads(lines[-1]),ensure_ascii=False))
        # Optional local preview; the fixture filters out every row except BWM.
        if '--preview' in sys.argv:
            import shutil
            path=ROOT/'build/bwm-system-monitor-group.png';shutil.copy2(image,path);print(path)
monitor.os.execv=check
if monitor.launch([])==1:raise SystemExit(1)
