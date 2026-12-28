#!/usr/bin/env bash
# The runs for G1 with one released compiler, in one card session.
#   until checks/hw/probe | grep -q "model-idle\|^free"; do sleep 3; done; checks/hw/card session checks/hw/g1.sh        in the environment: CC=<clang++> NAME=<short name>, NOTE=<what this run is>
# `card session` stops the user's model when it is idle and starts it again at the end, also after a failure.
#   1. foreign.py: `where` 20 times, no SFPNOP in its unpack program (FND-043)      2 minutes
#   2. V4b: all 19 programs, all five processors                                     1 minute
#   3. the waits that LLVM puts in itself: own_waits and late, three seeds each     2 minutes
#   4. recursive_tbd, every kernel from LLVM, tt-metal's dispatch kernels too: 2,400 frames, 3 runs in each mode, GCC and LLVM in turn     7 minutes on a quiet host
#   5. each of its five k22 programs alone from LLVM, the rest from GCC, resident: where the cycles go. One run, since the cycles do not vary      5 minutes
# A failure of 1 to 3, or a wrong result in 4, stops everything. If only the speed is missed in 4, 5 still runs. Two verdicts at the end, results and speed; exit code 1 if either fails.
# 2, 4 and 5 go through the gate. 4 judges frames a second, which needs a quiet host. Before each job the runner waits until its memory is free, 14 GB and
# 8 more, and the free memory and the load stand in the notes of 2, 4 and 5 and, for every job, in its first line here and in work/hw/jobs.jsonl.
# The gate folders of GCC are from gate_again.py, with today's checker: GCC_V6 and GCC_V4B name them, as release.sh does. If a program fails that has pairs "written by the source", they are printed: look at those first.
# If 4 differs: V6 with --procs and --kernels, one program at a time in the order of packages/G1.md.
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
: "${CC:?} ${NAME:?}"
OUT=$(cd ../../out/HW && pwd) LOGS=$(cd ../../hw/logs && pwd) NOTE=${NOTE:-rehearsal of G1}
run() { local n=$1 k=$2 first=$3 check=$4; shift 4; LOG=$LOGS/$(date -u +%Y%m%dT%H%M%SZ)-g1-$NAME-$n.log
  checks/hw/card run --name "g1-$NAME-$n" --kind "$k" --check "$check" --first "$first" --log "$LOG" -e "LLVM_SYMBOLIZER=${LLVM_SYMBOLIZER:-$OUT/tools/llvm-symbolizer}" "$@"; }      # gate.sh takes the one beside the compiler if there is one
stop() { echo "G1 ($NOTE): $1. See $LOG. Stopped"; exit 1; }
host() { echo "The host before it: $(awk '/^MemAvailable/ {print int($2 / 1048576)}' /proc/meminfo) GB of memory free, load $(cut -d' ' -f1-3 /proc/loadavg)"; }
tbd() { local n=$1 what=$2; shift 2
  run "$n" v6 600 v6 -v "$HOME/projects/tenstorrent/recursive_tbd/tt:/tbd:ro" -- checks/hw/gated.py --cc "$CC" --gcc "${GCC_V6:-$OUT/v6-gcc-7}" --gate "$OUT/g1-$NAME-$n" --target card \
    --notes "$NOTE. $what from LLVM, no options; tt-metal's firmware is from GCC (ADR-011). $(host)" -- checks/v6/run.py --tbd /tbd "$@"; }
on() { [[ " ${STEPS:-foreign metal waits tbd} " = *" $1 "* ]]; }      # STEPS="tbd": only 4 and 5, after a run in which the others passed with the same compiler. release.sh asks for them one by one
if on foreign; then
run foreign foreign 300 hazards_foreign -- checks/hw/hazards/foreign.py --cc "$CC" --times 20 || stop "foreign.py failed"
grep -q "^llvm: 20 of 20 right" "$LOG" && grep -q "^llvm: 0 SFPNOP" "$LOG" || stop "where is wrong with LLVM, or has an SFPNOP"
fi
if on metal; then
run v4b v4b 300 v4b -- checks/hw/gated.py --cc "$CC" --gcc "${GCC_V4B:-$OUT/again-gcc-7}" --gate "$OUT/g1-$NAME-v4b" --target card --notes "$NOTE. All 19, all five processors. $(host)" -- checks/v4/metal.py --card || stop "V4b failed"
fi
if on waits; then
for s in 11 12 13; do
  run "own-waits-$s" v3 300 own_waits -- checks/hw/own_waits/run.py --card --cc "$CC" --seed $s || stop "LLVM's own waits, seed $s"
  run "late-$s" v3 300 llvm_late -- checks/hw/late/run.py --card --cc "$CC" --seed $s || stop "late, seed $s"
done
run increment v3 300 llvm_increment -- checks/hw/increment/run.py --card --cc "$CC" || stop "dst_reg++ behind a multiply-add (FND-053)"
fi
on tbd || { echo "G1 ($NOTE) steps $STEPS PASS"; exit; }
tbd all "Every kernel" --runs 3
grep -q "^V6 results PASS" "$LOG" || stop "recursive_tbd: results differ or are missing"
if [ "${ONLY:-}" = 4 ]; then grep "^V6 .*Mcyc\|^V6 speed" "$LOG"; echo "G1 ($NOTE) results PASS for step 4 alone"; exit; fi      # ONLY=4 with STEPS=tbd: the time on a quiet host
speed=$(sed -n 's/^V6 speed //p' "$LOG") table=$(grep "^V6 resident .*Mcyc" "$LOG" | sed 's/^/  every kernel   /')
for x in ${ALONE:-writer:brisc reader:ncrisc unpack:trisc0 math:trisc1 pack:trisc2}; do      # ALONE=math:trisc1: only this one
  set -- ${x/:/ }
  tbd "$1" "The $1 program alone" --runs 1 --mode resident --kernels 'k22*' --procs "$2"
  grep -q "^V6 results PASS" "$LOG" || stop "the $1 program alone: results differ or are missing"
  table+=$'\n'$(grep "^V6 resident .*Mcyc" "$LOG" | sed "s/^/  $1 alone   /")
done
echo "$table"
echo "G1 ($NOTE) results PASS: every step equal to GCC, with $CC. Kernels from LLVM, tt-metal's firmware from GCC (ADR-011)"
echo "G1 ($NOTE) speed $speed"
[ "$speed" = PASS ]
