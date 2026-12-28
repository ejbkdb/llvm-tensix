#!/usr/bin/env bash
# D1's "Finished when": documents and traceability.
. "$(dirname "$0")/../lib/steps.sh"
step "every ID, link and evidence file holds together" tools/trace/trace.py --check
step "the evidence library's own tests" tools/trace/test_evidence.py
step "each planted fault is found: broken link, missing source, unchecked entry, private path" tools/trace/test_trace.py
step "the traps in docs/findings.md can still be reproduced" docs/repro/traps.py
manual "every fixed decision has a record; an agent with only the documents builds, compiles, runs, and answers ten questions"
finish
