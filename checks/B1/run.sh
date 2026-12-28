#!/usr/bin/env bash
# B1's "Finished when": assembler and disassembler. "Merged" is V1 again.
# The last three steps take random samples. Run one of them alone with --all to try everything, for example
#   ./dev.sh B1 bash -c 'checks/B1/asmcmp.py --all'
. "$(dirname "$0")/../lib/steps.sh"
B=checks/B1
llvm
step "V1" checks/v1/run.py --cc "$CLANG" --seed "$SEED"
if [ $MERGED = 0 ]; then
  step "disassembly of every kernel GCC built" checks/v1/run.py --cc "$CLANG" --elfs /ref/kernels/inkling /ref/kernels/qwen

  step "GCC's own assembly text through both assemblers" $B/asmcmp.py --cc "$CLANG" --seed "$SEED" --count "$(n 300)"
  # One program of a model besides those with a far branch is enough: every text has the attribute, and most have a negative word.
  bad() { caught "asmcmp: $2" "$3" env FAULT="$1" $B/asmcmp.py --cc $B/bad/clang++ --seed "$SEED" --count 1 --sets "$4"; }
  bad arch "version 2.0 of the base ISA is refused" "refuses it: planted fault: arch" qwen
  bad negative "a negative .ttinsn is refused" "refuses it: planted fault: negative" qwen
  bad far "a far branch has the opposite condition" "FAIL qwen/chunk_gdn_scan/18219547776370772243/trisc0: other bytes" qwen
  bad call "call t0 keeps the return address in t1" "FAIL ttlab/.*: other bytes" ttlab

  step "any word through both disassemblers" $B/distest.py --cc "$CLANG" --seed "$SEED"
  caught "distest: a destination register loses its top bit" "FAIL sfpabs: other operands" \
    $B/distest.py --cc "$CLANG" --objdump $B/bad/llvm-objdump --seed "$SEED"

  step "every inline assembly statement through both assemblers" $B/inline.py --cc "$CLANG" --seed "$SEED"
  caught "inline: a negative .ttinsn is refused" "refused by the assembler under test only: planted fault: negative" \
    env FAULT=negative $B/inline.py --cc $B/bad/clang++ --seed "$SEED"
fi
finish
