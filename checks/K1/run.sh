#!/usr/bin/env bash
# K1's "Finished when": the skeleton.
. "$(dirname "$0")/../lib/steps.sh"
llvm
step "one vector multiply, from C++ to the simulator" checks/v3/run.py checks/K1/multiply --expect checks/K1/multiply/expect.py --cc "$CLANG" --seed "$SEED"
step "one value kept through a v_if, in every lane" checks/v3/run.py checks/K1/v_if --expect checks/K1/v_if/expect.py --cc "$CLANG" --seed "$SEED"
step "the generated LLVM files follow from the tables in spec/" python3 checks/K1/gen.py --check
step "clang's encodings match Tenstorrent's assembler" checks/v1/run.py --cc "$CLANG" --seed "$SEED"
step "LLVM's RISC-V tests still pass" ninja -C "$LLVM_BUILD" check-llvm-codegen-riscv check-llvm-mc-riscv check-clang-codegen-riscv check-clang-driver
manual "spec/ownership.md covers every item in the briefs of B1 to B6 and C1 to C3"
finish
