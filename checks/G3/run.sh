#!/usr/bin/env bash
# G3's "Finished when" is judged by V8, which HW owns. Runs on the host and uses the card: only HW starts it.
. "$(dirname "$0")/../lib/steps.sh"
step "V8 on the card" checks/v8/run.py
step "V6 again with the same compiler" checks/v6/run.py
step "V7 again with the same compiler" checks/v7/run.py
finish
