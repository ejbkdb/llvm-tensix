#!/usr/bin/env bash
# G1's "Finished when" is judged by V6, which HW owns. Runs on the host and uses the card: only HW starts it.
. "$(dirname "$0")/../lib/steps.sh"
step "V6 on the card" checks/v6/run.py
finish
