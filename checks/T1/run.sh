#!/usr/bin/env bash
# T1's "Finished when": the program generator and the mask model.
. "$(dirname "$0")/../lib/steps.sh"
step "GCC -O2 against GCC -O2 with passes off, every defined lane" checks/v3/gen/run.py --stages --count "$(n 10000)" --seed "$SEED"
step "V3 with GCC on both sides" checks/v3/gen/run.py --conditions 6 --count "$(n 10000)" --seed "$SEED"
step "V3 with GCC on both sides, loads of one half of a register" checks/v3/gen/run.py --kind half --count "$(n 3000)" --seed "$SEED"
# GCC does not hold a register over a statement without a vector result (FND-069). Its programs with that fault are counted apart and named, by batch.hold_ended.
step "programs with values in fixed registers mean what GCC builds, but for FND-069" checks/v3/gen/run.py --lregs --count "$(n 3000)" --seed "$SEED"
# LLVM. Fails while raw code in a form of points 1 to 5 (spec/interfaces.md, section 8) gives a wrong result, and prints the forms, and while LLVM refuses a program that
# GCC builds right. 3,000 programs with --quick too: 60 would show little.
step "LLVM: raw code beside SFPI, many registers in use" checks/v3/gen/run.py --raw --shrink 0 --cc "$CLANG" --count 3000 --seed "$SEED"
step "LLVM: raw code beside SFPI, with words chosen at run time" checks/v3/gen/run.py --raw chosen --shrink 0 --cc "$CLANG" --count 3000 --seed "$SEED"
step "LLVM: raw code beside SFPI, with an if/else around each raw word" checks/v3/gen/run.py --raw branched --shrink 0 --cc "$CLANG" --count 3000 --seed "$SEED"
step "LLVM: raw code beside SFPI, in the sizes of real kernels" checks/v3/gen/run.py --raw kernel --shrink 0 --cc "$CLANG" --count 3000 --seed "$SEED"
step "LLVM: raw code with recordings, MOPs, assembly text and unseen calls" checks/v3/gen/run.py --raw replay --shrink 0 --cc "$CLANG" --count 3000 --seed "$SEED"
step "LLVM: vector values that live across a call" checks/v3/gen/run.py --raw call --shrink 0 --cc "$CLANG" --count 3000 --seed "$SEED"
step "the mask model agrees with the simulator" checks/masks/run.py --count "$(n 10000)" --seed "$SEED"
step "every planted fault is found" checks/v3/gen/run.py --faults
step "faults of GCC found by random programs" checks/v3/gen/found.py
step "LLVM IR from the generator means the same" env HOST_CLANG=clang checks/v3/gen/test_ir.py
step "the check of merging accepts no other difference" checks/v3/gen/test_merge.py --cc "$CLANG"
step "a run without the conditions it asked for fails" checks/v3/gen/test_draw.py
step "refusals for registers are counted apart, and stay failures" checks/v3/gen/test_counts.py
step "the count of seams finds each planted form" checks/v3/gen/test_seams.py
step "failing programs get smaller and still fail" checks/v3/gen/test_shrink.py
step "results never change places when programs of a group fail" checks/v3/gen/test_groups.py
step "a reference that is not repeatable is no reference, and LLVM is repeatable" checks/v3/gen/test_repeat.py --cc "$CLANG"
step "what the program puts in L11 makes no difference, headers of 7.67.0" checks/v3/gen/l11.py --cc "$CLANG" --count "$(n 1000)" --seed "$SEED"
step "LLVM and GCC 7.67.0 do what the headers of 7.67.0 say, every single form" checks/v3/gen/test_old.py --cc "$CLANG"
step "the same with 7.76.0" checks/v3/gen/test_old.py --cc "$CLANG" --sfpi 7.76.0
finish
