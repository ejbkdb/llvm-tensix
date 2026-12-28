#!/usr/bin/env bash
# groups.sh <compiler> [seed]: instructions with fixed registers while about 8 vectors are live, in C++, compared with GCC.
#
#   groups/agree         both compilers build it, and the results are the same
#   groups/both-refuse   both report that there are too few registers
#   groups/gcc-refuses   GCC reports that, we build it. Nothing checks these results: there is none to compare with
#
# A program in the wrong folder fails, also if it is there because the compiler got better. Move it then.
# Spec: ADR-007
set -uo pipefail
cd "$(dirname "$0")"
CC=$1 SEED=${2:-1} bad=0
../v3/run.py groups/agree --cc "$CC" --seed "$SEED" || bad=1
refused() {   # <folder> <pattern of a line of run.py>
  local out n
  out=$(EVIDENCE=off ../v3/run.py "groups/$1" --cc "$CC" --seed "$SEED" 2>&1)
  for f in "groups/$1"/*.cc; do
    n=$(basename "$f" .cc)
    if grep -qE "^FAIL $n: $2" <<< "$out"; then echo "$1: $n, as expected"
    else echo "FAIL $1: $n"; grep "^FAIL $n:" <<< "$out" | cut -c1-400; bad=1; fi
  done
}
refused both-refuse 'GCC: does not build: .*too few lregs.*under test: does not build: .*more vector values are needed'
refused gcc-refuses 'GCC: does not build: .*too few lregs.*under test: ok'
[ $bad = 0 ] && echo "groups PASS, seed $SEED" || { echo "groups FAIL, seed $SEED"; exit 1; }
