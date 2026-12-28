#!/usr/bin/env bash
# C2's "Finished when": size.
. "$(dirname "$0")/../lib/steps.sh"
llvm
rm -rf "$OUT/v5" "$OUT/hazards"
step "V3" checks/v3/gen/run.py --cc "$CLANG" --conditions 6 --count "$(n 10000)" --seed "$SEED"
step "V5, recursive_tbd fits its memory" checks/v5/run.py --cc "$CLANG" $SAMPLE --keep "$OUT/v5" --sizes "$OUT/sizes.tsv"
step "no missing wait" checks/hazards/kernels.py --judge --out "$OUT/hazards" "$OUT/v5"
step "the recursive_tbd math program is within 10% of GCC's size" checks/v5/run.py --cc "$CLANG" --full --sets recursive_tbd --procs trisc1 --max-total 1.10
manual "total Tensix instructions within 5% of GCC's, and a reason for each program more than 10% worse. C2 writes this report (its item 4)"
finish
