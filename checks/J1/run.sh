#!/usr/bin/env bash
# J1's "Finished when": Mojo builds with a patched LLVM. Runs on the host: mojo/check.sh starts J1's own container.
. "$(dirname "$0")/../lib/steps.sh"
export CLEAN=$((1 - QUICK))
step "the patched build, from clean, holds the change to LLVM" mojo/check.sh patched
step "unmodified Mojo does not" mojo/check.sh base
manual "mojo/README.md answers items 3 and 5 of the brief with file and line references"
finish
