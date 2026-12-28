#!/usr/bin/env bash
# C3's "Finished when": everything built by LLVM. V4 and V5 fail by themselves if a binary does not name LLVM as its compiler.
. "$(dirname "$0")/../lib/steps.sh"
llvm
step "V4a" checks/v4/llk.py --cc "$CLANG" $SAMPLE
step "V4b" checks/v4/metal.py --cc "$CLANG"
step "V5" checks/v5/run.py --cc "$CLANG" $SAMPLE
finish
