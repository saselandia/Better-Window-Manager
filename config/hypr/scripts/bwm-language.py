#!/usr/bin/env python3
"""Selecciona el idioma de la interfaz, compartido por instalación, BWMenu y consola."""
import argparse
import json
import sys

from bwm_language import get_language, language_preference, languages, normalize_language, set_language


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("get")
    commands.add_parser("preference")
    commands.add_parser("list")
    commands.add_parser("set").add_argument("locale")
    commands.add_parser("resolve").add_argument("locale")
    commands.add_parser("choose")
    args = parser.parse_args()
    if args.command == "choose":
        options = languages()
        current = get_language()
        for i, item in enumerate(options, 1):
            print(f"{i:2}. {item['name']} ({item['id']})", file=sys.stderr)
        while True:
            print(f"Idioma de BWM / BWM language [{current}]: ", file=sys.stderr, end="", flush=True)
            answer = sys.stdin.readline().strip()
            if not answer:
                print(current)
                return
            if answer.isascii() and answer.isdecimal() and 1 <= int(answer) <= len(options):
                print(options[int(answer) - 1]["id"])
                return
            try:
                print(normalize_language(answer))
                return
            except ValueError as exc:
                print(exc, file=sys.stderr)
    elif args.command == "list":
        print(json.dumps(languages(), ensure_ascii=False))
    elif args.command == "preference":
        print(language_preference())
    elif args.command == "set":
        print(set_language(args.locale))
    elif args.command == "resolve":
        print(normalize_language(args.locale))
    else:
        print(get_language())


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, TypeError, AttributeError) as exc:
        sys.exit(f"bwm language: {exc}")
