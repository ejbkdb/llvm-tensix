#!/usr/bin/env bash
# muladd.sh <compiler> [seed]: x = a * b, then x gets a sum. The compiler under test builds the .ll file, GCC the .cc file, and the
# results must be the same. In the programs named *_masked the lanes that are off keep the rounded product, so a merge that drops the
# separate product shows as a wrong lane. In those named *_all the two become one instruction, which rounds once.
#
# run.py wants the compiler's name in each object. LLVM IR has none of its own, so the copies get the name that the compiler gives.
# Spec: MRG-101, MRG-103, MSK-045
set -uo pipefail
cd "$(dirname "$0")"
CC=$1 SEED=${2:-1}
D=$(mktemp -d) && trap 'rm -rf -- "$D"' EXIT
name=$("$CC" --version | head -1)
cp muladd/*.cc "$D"
for f in muladd/*.ll; do
  { cat "$f"; printf '\n!llvm.ident = !{!0}\n!0 = !{!"%s"}\n' "$name"; } > "$D/$(basename "$f")"
done
../v3/run.py "$D" --cc "$CC" --seed "$SEED"
