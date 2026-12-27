#!/usr/bin/env python3
"""Sync the Showdown Polished Crystal mod data with a Polished Crystal checkout.

Usage:
    python update.py <polished_dir> <mod_dir> [--check] [--only dex,moves,learnsets,changelog]

Without --only it runs the whole chain: pokedex.ts, moves.ts, learnsets.ts,
unique-moves.ts and the per-version changelog in <mod_dir>/changes.
"""

import sys

from pcdata.update import main

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
