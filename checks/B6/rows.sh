#!/usr/bin/env bash
# S1's checker on LLVM's output: every row of spec/hazards.md, then random programs with branches, loops, calls and replays.
#   rows.sh [programs]    default 10000, with the seed $SEED. Without one, a new seed for each run
# Both parts also judge the output with the pass switched off, and fail if the checker finds nothing there to repair.
# What a pass proves and does not prove is written at the top of rows.py and fuzz.py.
set -euo pipefail
cd "$(dirname "$0")"
python3 rows.py
python3 fuzz.py --count "${1:-10000}" ${SEED:+--seed "$SEED"}
