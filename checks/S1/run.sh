#!/usr/bin/env bash
# S1's "Finished when": the instruction table and the hazard checker.
. "$(dirname "$0")/../lib/steps.sh"
step "the table's encodings match Tenstorrent's assembler" checks/hazards/encoding.py --count 1000 --seed "$SEED"
step "a planted violation for every row of spec/hazards.md is found" checks/hazards/test_check.py
rm -rf "$OUT/gcc-v5" "$OUT/hazards"
step "kernels built by GCC" checks/v5/run.py $SAMPLE --keep "$OUT/gcc-v5"
step "every missing wait in them is classified, and none is the compiler's" checks/hazards/kernels.py --judge --out "$OUT/hazards" "$OUT/gcc-v5"
step "the judge of missing waits" checks/hazards/test_judge.py
step "each vector instruction states its use of the lane mask, with a source" checks/hazards/lint.py
manual "each class of missing wait in GCC's kernels has an explanation in spec/hazards.md"
finish
