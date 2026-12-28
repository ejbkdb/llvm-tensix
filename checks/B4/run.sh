#!/usr/bin/env bash
# B4's "Finished when": conditions and the lane mask.
. "$(dirname "$0")/../lib/steps.sh"
llvm
if [ $MERGED = 0 ]; then
  step "every example of spec/masks.md, as LLVM tests" ninja -C "$LLVM_BUILD" check-llvm-codegen-riscv
  step "the lane mask model on random conditions" checks/masks/run.py --cc "$CLANG" --count "$(n 10000)" --seed "$SEED"
  step "instructions that the program pushes itself, in between vector code" checks/B4/pushed.py --cc "$CLANG" --count "$(n 3000)" --seed "$SEED"
  step "pushed instructions among conditions, loops and merges" checks/v3/gen/run.py --pushed --shrink 0 --cc "$CLANG" --count "$(n 3000)" --seed "$SEED"
  step "the same from LLVM IR" checks/v3/gen/run.py --pushed --ir --shrink 0 --cc "$CLANG" --count "$(n 3000)" --seed "$SEED"
else
  step "V3 with conditions up to 6 deep" checks/v3/gen/run.py --cc "$CLANG" --conditions 6 --count "$(n 50000)" --seed "$SEED"
  step "GCC's own condition tests, lane by lane" checks/v2/run.py --cc "$CLANG" --mode llvm --part accept,lanes
fi
finish
