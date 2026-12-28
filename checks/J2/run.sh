#!/usr/bin/env bash
# J2's "Finished when": Mojo code on the vector unit.
. "$(dirname "$0")/../lib/steps.sh"
step "LLVM IR programs equal SFPI" checks/v3/gen/run.py --cc "$CLANG" --ir --count "$(n 10000)" --seed "$SEED"
step "functions written in both Mojo and SFPI, and a call into the C++ kernel library" checks/J2/functions.sh
finish
