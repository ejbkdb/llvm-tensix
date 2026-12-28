#!/usr/bin/env bash
# The check of package S2. Everything the GCC behaviour specs claim about GCC's output is run again.
#   run.sh [--quick]   --quick leaves out the simulator
# 1. examples.py: every example in spec/masks.md, spec/merging.md, spec/passes/ and spec/builtins.yaml, through the GCC binary.
# 2. predict/compare.py: the predictions of predict/round2, made from spec/masks.md by a reader without GCC's source or output, equal GCC's output.
# 3. waits.py: the waits that GCC inserts and those it forgets, judged by S1's checker, for three versions of SFPI.
# 4. V3 on sim/, on the simulator, against Python functions written from the rules, with GCC on both sides.
# 5. merge_values.py: which results each merge rule of floats changes, on every combination of 16 special values.
# 6. sim.py: the merge rules, GCC's faults, and SFPI 7.67.0, on the simulator.
# Each writes its own evidence, naming only the IDs that it ran and found as the spec says.
# Covers: BLT-*, PAS-*, MSK-*, MRG-*
set -euo pipefail
cd "$(dirname "$0")/../.."
specs=(spec/*.md); [ ! -d spec/passes ] || specs+=($(ls spec/passes/*.md 2>/dev/null || true)); [ ! -f spec/builtins.yaml ] || specs+=(spec/builtins.yaml)
python3 checks/S2/examples.py "${specs[@]}"
python3 checks/S2/predict/compare.py checks/S2/predict/round2
python3 checks/S2/waits.py
[ "${1:-}" != --quick ] || exit 0
# -O3: a chain of 8 v_elseif does not build at -O2 (MSK-064).
python3 checks/v3/run.py checks/S2/sim --opt=-O3 --seed "${SEED:-1}" --expect checks/S2/sim/expect.py
python3 checks/S2/merge_values.py
python3 checks/S2/sim.py
