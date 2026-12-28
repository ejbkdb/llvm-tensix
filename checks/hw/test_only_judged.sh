#!/usr/bin/env bash
# Does only_judged.sh let the judged programs through, all of them and nothing else? In our container, half a minute.
#   test_only_judged.sh <clang++>
# Builds the 12 programs of one kernel of Inkling, makes the list from them, and builds them again: with the whole list, and with one program taken off it.
# What a pass proves: a second build gives the same bytes, and a program that is not on the list does not link. That Inkling's server builds the same bytes shows only there.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
[ $# = 1 ] || { sed -n '3p' "$0"; exit 2; }
export EVIDENCE=off      # these builds are parts of a test of our own tool
W=$(mktemp -d) K=layernorm
trap 'rm -rf "$W"' EXIT
build() { checks/v5/run.py --sets inkling --full --only "$K" "${@:2}" --cc "$1" > "$W/out" 2>&1; }
build "$1" --keep "$W/kept" || { cat "$W/out"; echo "only_judged FAIL: the kernel does not build at all"; exit 1; }
find "$W/kept" -name '*.elf' -exec checks/hw/loaded.py {} \; | sort -u > "$W/list"
n=$(wc -l < "$W/list")
sed 1d "$W/list" > "$W/short"
checks/hw/only_judged.sh "$W/all" "$1" "$W/list"
checks/hw/only_judged.sh "$W/less" "$1" "$W/short"
build "$W/all/bin/clang++" || { cat "$W/out"; echo "only_judged FAIL: a judged program is refused"; exit 1; }
if build "$W/less/bin/clang++"; then echo "only_judged FAIL: a program that is not on the list links"; exit 1; fi
r=$(grep -c 'refused, not among the judged' "$W/out")
[ "$n" -ge 10 ] && [ "$r" = 1 ] || { cat "$W/out"; echo "only_judged FAIL: $n programs, $r refused where 1 was taken off the list"; exit 1; }
echo "only_judged PASS: $n different programs link again, and the one taken off the list is refused"
