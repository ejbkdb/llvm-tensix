#!/usr/bin/env bash
# H0's "Finished when": each check passes with GCC on both sides, and fails when it should.
. "$(dirname "$0")/../lib/steps.sh"
step "V1" checks/v1/run.py --seed "$SEED"
step "V1 on every kernel in the model caches" checks/v1/run.py --elfs /ref/kernels/inkling /ref/kernels/qwen
step "V3, 20 hand-written programs" checks/v3/run.py --expect checks/v3/programs/expect.py --seed "$SEED"
step "V4a: a test is excused only if it ends the same way with GCC on the same target" checks/v4/test_judge.py
step "V4a" checks/v4/llk.py $SAMPLE
step "V4b" checks/v4/metal.py
step "V5" checks/v5/run.py $SAMPLE
step "the stand-in for the compiler: who builds what, and an unknown file is an error" checks/cc/test_choice.sh
. checks/H0/negative.sh
manual "git status in ~/projects/tenstorrent is unchanged. The container cannot see it: compare on the host"
finish
