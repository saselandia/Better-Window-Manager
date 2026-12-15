#!/usr/bin/env python3
"""Live-update Spotify's BWM Spicetify theme without ever closing or restarting Spotify.

Kept as the entry point invoked by `reload-spotify.sh` (matugen / Plasma / Retro hooks).
"""

import sys

import bwm_spotify


def main():
    return bwm_spotify.main(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
