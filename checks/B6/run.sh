#!/usr/bin/env bash
# B6's "Finished when": waits. The simulator cannot judge this: it does not model a missing wait (see checks/H0/negative.sh).
. "$(dirname "$0")/../lib/steps.sh"
llvm
if [ $MERGED = 0 ]; then
  step "one test for each row of spec/hazards.md" ninja -C "$LLVM_BUILD" check-llvm-codegen-riscv
  # clang's tests hold texts of the pass too. The target above does not run them.
  step "clang's tests that name Tensix" bash -c 'cd "$LLVM_BUILD/../src" && "$LLVM_BUILD/bin/llvm-lit" -sv $(grep -rlE "tt-bh-tensix|xtttensix" clang/test | sort)'
  step "S1's checker leaves out no way that a random program takes" env SEED="$SEED" checks/hazards/test_ways.py 5000
  step "S1's checker on LLVM's output for every row" env SEED="$SEED" checks/B6/rows.sh
else
  rm -rf "$OUT/v5-on" "$OUT/v5-off" "$OUT/hazards" "$OUT/hazards-off"
  step "V5 built by LLVM" checks/v5/run.py --cc "$CLANG" $SAMPLE --keep "$OUT/v5-on"
  step "tt-lab has source lines for the same loaded bytes" checks/B6/lines.py "$CLANG" "$OUT/v5-on"
  step "S1's checker finds no missing wait" checks/hazards/kernels.py --judge --most 14 --mem 40 --out "$OUT/hazards" "$OUT/v5-on"      # trisc1_pf of tt-lab needs more than the 4 GB of the default
  step "no SFPNOP in a program without a chosen vector instruction" checks/B6/foreign.py "$OUT/v5-on"
  # All of glue_step: it is the only kernel with pairs that need a wait, and not in each of its programs.
  step "V5 with the pass switched off" checks/v5/run.py --cc checks/B6/no-waits --full --sets inkling --only glue_step --keep "$OUT/v5-off"
  caught "S1's checker without the pass" "compiler" checks/hazards/kernels.py --judge --out "$OUT/hazards-off" "$OUT/v5-off"
fi
finish
