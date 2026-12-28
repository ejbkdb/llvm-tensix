#!/usr/bin/env bash
# H1's "Finished when": Tenstorrent's own compiler tests.
. "$(dirname "$0")/../lib/steps.sh"
step "V2, both modes, GCC on both sides" checks/v2/run.py --mode both
step "V2 fails for each planted fault" checks/v2/test.py
finish
