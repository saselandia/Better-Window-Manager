#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Complete missing XDG roles for existing standard folders, without creating/moving folders."""
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess


def missing_roles(config, home, defaults):
    text = config.read_text() if config.exists() else ''
    assigned = set(re.findall(r'^\s*XDG_([A-Z]+)_DIR\s*=', text, re.MULTILINE))
    result = {}
    for line in defaults.splitlines():
        match = re.fullmatch(r'\s*([A-Z]+)\s*=\s*(.*?)\s*', line)
        if not match or match[1] in assigned:
            continue
        try:
            value = shlex.split(match[2], comments=True)
        except ValueError:
            continue
        if len(value) != 1:
            continue
        relative = Path(value[0])
        if relative.is_absolute() or '..' in relative.parts or '$' in str(relative):
            continue
        folder = home/relative
        if folder.is_dir() and folder != home:
            result[match[1]] = str(folder)
    return result


def main():
    if not shutil.which('xdg-user-dirs-update'):
        return 0
    config = Path(os.environ.get('XDG_CONFIG_HOME', Path.home()/'.config'))/'user-dirs.dirs'
    defaults = next((base/'user-dirs.defaults' for base in
                     map(Path, os.environ.get('XDG_CONFIG_DIRS', '/etc/xdg').split(':'))
                     if (base/'user-dirs.defaults').is_file()), None)
    if defaults is None:
        return 0
    additions = missing_roles(config, Path.home(), defaults.read_text())
    for role, folder in additions.items():
        # The native utility preserves existing assignments and quoting. Missing
        # roles only: XDG_FOO_DIR="$HOME" explicitly disables a role and wins.
        subprocess.run(['xdg-user-dirs-update', '--set', role, folder], check=True, timeout=5)
    print(json.dumps({'added': additions}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
