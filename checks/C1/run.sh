#!/usr/bin/env bash
# C1's "Finished when": instruction merging.
. "$(dirname "$0")/../lib/steps.sh"
llvm
step "every rule of spec/merging.md, applying and not applying" ninja -C "$LLVM_BUILD" check-llvm-codegen-riscv
step "V3 against fully optimised GCC, with conditions" checks/v3/gen/run.py --cc "$CLANG" --conditions 6 --count "$(n 50000)" --seed "$SEED"
step "V2 instruction counts, or a listed reason" checks/v2/run.py --cc "$CLANG" --mode llvm --part counts
step "-g changes no byte that is loaded" checks/C1/debug.py --cc "$CLANG" $SAMPLE
step "MRG-027: -1.0 is L10 with a sign bit, to the bit" checks/C1/minus_one.py
finish
