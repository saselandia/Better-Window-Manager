#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Breeze skin lifecycle: native application visibility and existing panel hook."""
import importlib.util
from pathlib import Path
import sys


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), Path(__file__).with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(args):
    if len(args) != 4 or args[0] != "event" or args[1] not in ("before", "after"):
        return 2
    _, phase, previous, current = args
    result = load("panel-session").main(args)
    if phase == "after":
        load("system-monitor").sync(current)
    return result


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
