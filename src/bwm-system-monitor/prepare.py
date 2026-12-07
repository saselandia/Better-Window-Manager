#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Install minimal BWM adaptations of the two native KDE 6.7.5 sensor faces."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import os
import subprocess
import tempfile


def replace(text, old, new, count=1):
    if text.count(old) != count:
        raise ValueError(f'La interfaz de KDE cambió: no se encontró exactamente {count} veces {old!r}')
    return text.replace(old, new)


def adapt(relative, text):
    if relative.endswith('applicationstable/contents/ui/ApplicationsTableView.qml'):
        text = replace(text, 'import org.kde.ksysguard.process as Process', 'import org.kde.ksysguard.process as Process\nimport org.bwm.monitor as Bwm')
        text = replace(text, 'Process.ApplicationDataModel {\n        id: appModel', 'Bwm.ApplicationModel {\n        id: appModel\n        sourceModel: Process.ApplicationDataModel {}')
    elif relative.endswith('applicationstable/contents/ui/FullRepresentation.qml'):
        text = replace(text, 'info.menuId == "services"', 'info.menuId == "services" || info.menuId == "bwm.desktop"')
    elif relative.endswith('processtable/contents/ui/ProcessTableView.qml'):
        text = replace(text, 'import org.kde.ksysguard.process as Process', 'import org.kde.ksysguard.process as Process\nimport org.bwm.monitor as Bwm')
        text = replace(text, 'property bool flatList', 'property bool flatList\n    property bool bwmOnly: false')
        text = replace(text, 'id: rowFilter\n        sourceModel:', 'id: rowFilter\n        filterPids: view.bwmOnly ? (Bwm.Runtime.pids.length > 0 ? Bwm.Runtime.pids : [-1]) : []\n        sourceModel:')
        # KDE's tree filter auto-accepts descendants of matching parents. In this
        # filter that would include applications launched by the compositor.
        text = replace(text, 'value: view.flatList', 'value: view.bwmOnly ? true : view.flatList')
        text = replace(text, 'treeDecorationVisible: !view.flatList', 'treeDecorationVisible: !view.flatList && !view.bwmOnly')
    elif relative.endswith('processtable/contents/ui/FullRepresentation.qml'):
        text = replace(text, 'icon.name: showGroup.checkedAction.icon.name', 'icon.name: table.bwmOnly ? "preferences-desktop" : showGroup.checkedAction.icon.name')
        text = replace(text, 'showGroup.checkedAction.text)', 'table.bwmOnly ? "BWM" : showGroup.checkedAction.text)')
        text = replace(text, 'checked: root.config.userFilterMode == mode', 'checked: !table.bwmOnly && root.config.userFilterMode == mode', 4)
        text = replace(text, 'visible: table.treeModeSupported', 'visible: table.treeModeSupported && !table.bwmOnly', 2)
        text = replace(text, 'ActionGroup { id: showGroup; onTriggered: root.config.userFilterMode = action.mode }', 'ActionGroup { id: showGroup; onTriggered: action => { table.bwmOnly = false; root.config.userFilterMode = action.mode } }')
        text = replace(text, 'text: i18nc("@item:inmenu", "Own Processes")', 'text: "BWM"\n                checkable: true\n                checked: table.bwmOnly\n                icon.name: "preferences-desktop"\n                onTriggered: table.bwmOnly = true\n            }\n\n            Kirigami.Action {\n                text: i18nc("@item:inmenu", "Own Processes")')
    return text


def install(upstream, prefix):
    version = (upstream / 'CMakeLists.txt').read_text()
    if 'set(PROJECT_VERSION "6.7.5")' not in version:
        raise ValueError('Esta adaptación se ha validado con Plasma System Monitor 6.7.5')
    manifest = {}
    faces = upstream / 'src/faces'
    for name in ('applicationstable', 'processtable'):
        destination = prefix / 'share/ksysguard/sensorfaces' / ('org.kde.ksysguard.' + name)
        shutil.copytree(faces / name, destination, dirs_exist_ok=True)
        for path in destination.rglob('*.qml'):
            relative = str(Path(name) / path.relative_to(destination))
            original = path.read_text(encoding='utf-8-sig')
            adapted = adapt(relative, original)
            if adapted != original:
                path.write_text(adapted)
                manifest[relative] = hashlib.sha256(original.encode()).hexdigest()
    prefix.mkdir(parents=True, exist_ok=True)
    (prefix / 'grouping.json').write_text(json.dumps({'version': 1, 'upstream': '6.7.5', 'sources': manifest}, indent=2) + '\n')
    shutil.copytree(upstream / 'LICENSES', prefix / 'LICENSES', dirs_exist_ok=True)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--upstream',type=Path,required=True)
    parser.add_argument('--prefix',type=Path,required=True)
    parser.add_argument('--build-dir',type=Path)
    args=parser.parse_args()
    if args.build_dir:
        generations=args.prefix.parent / 'system-monitor-integration-builds'
        generations.mkdir(parents=True,exist_ok=True)
        generation=Path(tempfile.mkdtemp(prefix='build-',dir=generations))
        subprocess.run(['cmake','--install',str(args.build_dir),'--prefix',str(generation)],check=True)
        install(args.upstream,generation)
        source=generation / 'sources'
        source.mkdir()
        shutil.copytree(Path(__file__).parent,source / 'bwm-system-monitor',ignore=shutil.ignore_patterns('__pycache__'))
        archive=args.upstream.parent / 'plasma-systemmonitor-6.7.5.tar.xz'
        if archive.is_file():shutil.copy2(archive,source)
        with tempfile.TemporaryDirectory(prefix='.monitor-link-',dir=args.prefix.parent) as tmp:
            link=Path(tmp)/'current'
            link.symlink_to(generation.resolve(),target_is_directory=True)
            os.replace(link,args.prefix)
    else:
        install(args.upstream,args.prefix)
