#!/usr/bin/env bash
# What of HW's "Finished when" a script can judge without the card. Runs on the host.
. "$(dirname "$0")/../lib/steps.sh"
step "the probe reports every state" checks/hw/test_probe.py
step "baselines are recorded" test -s reports/hw/baseline.md
manual "an hw/<ID> tag or a stated reason for every merged package from K1 on; G1, G2 and G3"
finish
