#!/usr/bin/env bash
# G2's "Finished when" is judged by V7, which HW owns. Runs on the host and uses the card: only HW starts it.
. "$(dirname "$0")/../lib/steps.sh"
step "V7 on the card" checks/v7/run.py
finish
