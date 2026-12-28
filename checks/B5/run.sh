#!/usr/bin/env bash
# B5's "Finished when": the C++ front end.
. "$(dirname "$0")/../lib/steps.sh"
llvm
if [ $MERGED = 0 ]; then
  step "one test for each builtin" ninja -C "$LLVM_BUILD" check-clang-codegen-riscv check-clang-sema
  step "V2: rejects and accepts as the tests say, down to LLVM IR" checks/v2/run.py --cc "$CLANG" --mode llvm --ir
  step "V2 to objects: the errors that the back end gives" checks/v2/run.py --cc "$CLANG" --mode llvm --part accept
  step "V5 to LLVM IR with no call to __builtin_rvtt" checks/v5/run.py --cc "$CLANG" $SAMPLE --ir
else
  step "V2 to objects" checks/v2/run.py --cc "$CLANG" --mode llvm --part accept
  step "V5, no undefined Tensix functions" checks/v5/run.py --cc "$CLANG" $SAMPLE
fi
finish
