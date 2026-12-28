#!/usr/bin/env bash
# B3's "Finished when": vector arithmetic and registers.
. "$(dirname "$0")/../lib/steps.sh"
llvm
if [ $MERGED = 0 ]; then
  step "LLVM IR programs without conditions" checks/v3/gen/run.py --cc "$CLANG" --ir --count "$(n 10000)" --seed "$SEED"
  for l in 7 8; do
    step "the same with $l live values" checks/v3/gen/run.py --cc "$CLANG" --ir --live $l --count "$(n 10000)" --seed "$SEED"
  done
  step "lookups, swaps and transposes with all registers in use" checks/B3/groups.sh "$CLANG" "$SEED"
  step "values that change places for a group, in every order" checks/B3/orders.py "$CLANG" "$SEED"
  step "GCC's own tests: accepted and rejected as they say" checks/v2/run.py --cc "$CLANG" --mode llvm --part accept
  step "a sum assigned to the variable that holds the product" checks/B3/muladd.sh "$CLANG" "$SEED"
  step "programmable constants that a loop changes, known answers" checks/v3/run.py checks/B3/constants --expect checks/B3/constants/expect.py --cc "$CLANG" --seed "$SEED"
  step "in V4a's kernels the table of a lookup stays in its registers" checks/B3/kernels.sh "$CLANG" "$SAMPLE" --files accuracy/test_sfpu_accuracy.py
  step "LLVM's own tests, too many live values included" ninja -C "$LLVM_BUILD" check-llvm-codegen-riscv
else
  step "V3 from C++ without conditions" checks/v3/gen/run.py --cc "$CLANG" --count "$(n 10000)" --seed "$SEED"
  step "LLVM IR programs with arithmetic in conditions" checks/v3/gen/run.py --cc "$CLANG" --ir --conditions 6 --count "$(n 2000)" --seed "$SEED"
fi
finish
