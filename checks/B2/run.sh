#!/usr/bin/env bash
# B2's "Finished when": the RISC-V side. Readers and writers run on brisc and ncrisc.
. "$(dirname "$0")/../lib/steps.sh"
llvm
if [ $MERGED = 0 ]; then
  step "V5 readers and writers link, load, and total at most 10% above GCC's size" checks/v5/run.py --cc "$CLANG" $SAMPLE \
    --sets inkling,qwen,recursive_tbd --procs brisc,ncrisc --max-total 1.10 --sizes "$OUT/sizes-b2.tsv"
  step "types, layout, sections and calls as GCC" checks/B2/abi.py --cc "$CLANG" --count "$(n 2000)" --seed "$SEED"
  step "floating point and optimize(\"Os\") as GCC" checks/B2/fp.py --cc "$CLANG"
  step "programs that hold addresses of code, moved by tt-metal's loader" checks/B2/moved.py --cc "$CLANG"
  step "bytes of structures that are read as words, also with -flto" checks/B2/char_member.py --cc "$CLANG"
  step "the same on the simulator" checks/v3/run.py checks/B2/char_member --expect checks/B2/char_member/expect.py --cc "$CLANG" --seed "$SEED"
  step "words of instructions with a run-time immediate" checks/B2/runtime_words.py --cc "$CLANG" --seed "$SEED"
  step "helper objects of tt-metal, rebuilt" checks/B2/helpers.sh "$CLANG"
  step "V4b, LLVM builds the readers and writers" checks/v4/metal.py --cc "$CLANG" --procs brisc,ncrisc
  step "tt-lab's search for banned instructions, with our objdump and SFPI's" checks/B2/objdump.py --cc "$CLANG"
  # tt-lab's build stops a step if the compiler prints anything, so clang's warnings are off.
  step "tt-lab firmware, with its own size and banned-instruction checks" env CC_LAST_ARGS=-w checks/v5/run.py --cc "$CLANG" $SAMPLE --sets ttlab
else
  step "V4a, every program built by LLVM" checks/v4/llk.py --cc "$CLANG" $SAMPLE
  step "recursive_tbd reader, writer, unpack and pack link within memory" checks/v5/run.py --cc "$CLANG" --full \
    --sets recursive_tbd --procs brisc,ncrisc,trisc0,trisc2
fi
finish
