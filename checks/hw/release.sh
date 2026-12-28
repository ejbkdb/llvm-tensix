#!/usr/bin/env bash
# The card tests of checks/tests.yaml for one compiler, under the names that they have there.
#   release.sh prepare <commit>             without the card: is the compiler there, and are GCC's programs read by today's checker? 7 minutes, or none if the checker is the same
#   release.sh card.vector <commit>         V3, seeds 1 and 2, every object through the gate                                                   5 minutes
#   release.sh card.waits <commit>          foreign.py 20 times, own_waits and late with seeds 11 to 13, increment                             4 minutes
#   release.sh card.metal <commit>          V4b: 19 operations, all five processors                                                            1 minute
#   release.sh card.library <commit>        V4a --quick, all 140 test files, and the count of what ran                                         25 minutes
#   release.sh card.recursive_tbd <commit>  V6 against GCC: every kernel, then each of the five programs alone                                 12 minutes
#   release.sh judge.inkling <commit>       without the card: Inkling's 4,158 programs built, read and judged. Leaves the list of those that may run    1 hour with 8 processors
#   release.sh card.inkling <commit>        V7: 100 answers against GCC's, then the speed, three starts of the server                          1.5 hours
#   release.sh judge.qwen <commit>          without the card: the engine's 17 firmware programs built and judged                               10 minutes
#   release.sh card.qwen <commit>           V8: 600 answers and the speed, three starts with LLVM's firmware and three with GCC's in turn       2 hours
#   release.sh compare <commit> <other>     recursive_tbd with two compilers in turn, resident. For C1's question, no test of its own          25 minutes
# <commit>: the first digits of the LLVM commit, as in work/out/HW/clang-tensix-<commit>. NOTE=<text> goes into the records. The times are from earlier runs.
# card.* and compare run in a card session, from a file in work/hw/queue. card.inkling and card.qwen measure on processors of their own: tell the integrator before, he makes room for them. Each stops at the first wrong result, and its exit code is 1.
# Each test leaves work/out/HW/runs/<commit>/<test>.txt. Together they are scored with: tools/test.py score <that folder>
# A compiler runs on the card only if the integrator has named it for that. His word, with the time, goes into the file FOR-THE-CARD in its folder; without it card.* and compare stop.
# A rerun wants new folders: AGAIN=<word> is put behind their names.
# GCC's programs are judged by the same checker as LLVM's, or the comparison says nothing. `prepare` names their folders by the checker's files, so a changed checker makes new ones, and an
# unchanged one costs nothing. The programs themselves are those that ran on the card on 28 December: V4a 3,950, V4b 95, recursive_tbd 14.
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
[ $# -ge 2 ] || { sed -n '2,14p' "$0"; exit 2; }
WHAT=$1 A=$2 B=${3:-} AGAIN=${AGAIN:-} NOTE=${NOTE:-}
OUT=$(cd ../../out/HW && pwd) LOGS=$(cd ../../hw/logs && pwd) TBD=$HOME/projects/tenstorrent/recursive_tbd/tt
fail() { echo "RELEASE $WHAT $A FAIL: $1"; exit 1; }
CHECKER=$(python3 -B checks/hw/compiler.py checker) || fail "the checker's files cannot be read"
GCC=$OUT/gcc-$CHECKER CC=$OUT/clang-tensix-$A/bin/clang++ RUNS=$OUT/runs/$A$AGAIN
for c in $A $B; do
  d=$OUT/clang-tensix-$c
  [ -x "$d/bin/clang++" ] && [ -f "$d/llvm-commit" ] || fail "$d is not there, or does not say its commit"
  [ ! -e "$d/DO-NOT-USE" ] || fail "$d/DO-NOT-USE: $(cat "$d/DO-NOT-USE")"
  [ "$WHAT" = prepare ] || [[ $WHAT = judge.* ]] || [ -s "$d/FOR-THE-CARD" ] || fail "$d/FOR-THE-CARD is missing: the integrator has not named this compiler for the card"
done

read_again() {      # <GCC's folder> <kind> [more mounts]
  local old=$1 new=$GCC/$2 s=$SECONDS; shift 2
  [ ! -e "$new" ] || return 0
  rm -rf "$new.part"
  docker run --rm --init --name "ttllvm-HW-read-$$-$(basename "$new")" --network none --cpus "${CPUS:-8}" --memory "${MEM:-8g}" --memory-swap "${MEM:-8g}" --oom-score-adj 800 --user "$(id -u):$(id -g)" -e JOBS="${CPUS:-8}" \
    -v "$PWD:$PWD:ro" -v "$OUT:$OUT" "$@" -w "$PWD" tt-llvm-dev:latest checks/hw/gate_again.py "$old" "$new.part" || fail "reading $old again"
  [ "$(wc -l < "$new.part/log")" = "$(wc -l < "$old/log")" ] || fail "$new.part/log has another number of programs than $old/log"
  ! grep -q "^error" "$new.part/log" || fail "a program of GCC without a verdict, $new.part/log"
  mv "$new.part" "$new"; echo "$new: $((SECONDS - s)) s"      # the name without .part says that it is complete
}
ready() { [ -d "$GCC/$1" ] || fail "GCC's programs are not read by today's checker: run release.sh prepare $A"; }
new() { [ ! -e "$1" ] || fail "$1 is there from an earlier run: AGAIN=<word>"; }
log() { LOG=$LOGS/$(date -u +%Y%m%dT%H%M%SZ)-$1.log; }
g1() { CC=$CC NAME=$A$AGAIN NOTE=${NOTE:-release $A} GCC_V6=$GCC/v6 GCC_V4B=$GCC/v4b STEPS=$1 checks/hw/g1.sh; }

scored() {      # <function>: what it prints is what tools/test.py scores. What it writes to 3 is only shown
  local f=$RUNS/$WHAT.txt s=$SECONDS rc
  new "$f"; mkdir -p "$RUNS"
  { { echo "\$ checks/hw/release.sh $WHAT $A"; "$1"; } 3>&4 2>&1 | tee "$f"; rc=${PIPESTATUS[0]}; } 4>&1
  printf '\nexit %d after %d s\n' "$rc" $((SECONDS - s)) >> "$f"
  python3 - "$RUNS" "$CC" <<'E'
import glob, json, os, sys
names = sorted(os.path.basename(f)[:-4] for f in glob.glob(f'{sys.argv[1]}/card.*.txt'))
json.dump({'tests': names, 'seed': 1, 'cc': sys.argv[2], 'pkg': 'HW', 'quick': False}, open(f'{sys.argv[1]}/run.json', 'w'))
E
  echo "RELEASE $WHAT $A $([ "$rc" = 0 ] && echo PASS || echo FAIL)"
  exit "$rc"
}

vector() {
  local s g
  for s in 1 2; do
    g=$OUT/release-$A$AGAIN-v3-$s; new "$g"; log "release-$A-v3-$s"
    checks/hw/card run --name "v3-$A-$s" --kind v3 --check v3 --log "$LOG" -- bash -c "checks/hw/gate.sh $g $CC objects && exec checks/v3/run.py --card --cc $g/clang++ --expect checks/v3/programs/expect.py --seed $s" \
      || fail "V3, seed $s, see $LOG"
  done
}
waits() { g1 "foreign waits"; }
metal() { g1 metal; }
tbd() { g1 tbd; }
library() {
  local g=$OUT/release-$A$AGAIN-v4a r=$OUT/release-$A$AGAIN-v4a-results files part f j x
  new "$g"; new "$r"
  # Every file that GCC's session ran. test_topk_narrow_tag.py is alone: the checker takes up to a minute for each of its programs, and no step of the card shows in that time
  files=$(cat "$OUT"/v4a-card-gcc-results/*.jsonl | sed 's/^{"id": "\([^":]*\)::.*/\1/' | sort -u | grep -vx test_topk_narrow_tag.py)
  [ "$(wc -l <<< "$files")" = 139 ] || fail "$(wc -l <<< "$files") test files in GCC's results, 139 expected"
  mkdir "$r"
  for part in all narrow; do      # refused programs make the check fail, so the count below decides, and only the count is scored
    [ $part = all ] && f=$(paste -sd, <<< "$files") j=16 || { f=test_topk_narrow_tag.py j=8; }
    log "release-$A-v4a-$part"
    checks/hw/card run --name "v4a-$A-$part" --kind "v4a-$([ $part = all ] && echo full || echo narrow)" --check v4a --first 1800 --log "$LOG" -e JOBS=$j -- \
      bash -c "checks/hw/gate.sh $g-$part $CC $GCC/v4a && exec checks/hw/v4a_job.py $r-$part --card --quick --cc $g-$part/clang++ --files $f" >&3 2>&3
    [ -s "$g-$part/log" ] && ls "$r-$part"/*.jsonl > /dev/null || fail "V4a, $part, came to no result, see $LOG"
    cat "$LOG" >> "$r/card-job.txt"; cp "$r-$part"/*.jsonl "$r-$part"/*.log "$r/"      # v4a_ran.py reads the logs too, to tell a refusal from a failed build
  done
  mkdir -p "$g/found"; cp "$g-all/judges" "$g/"
  for x in log failed commands; do cat "$g-all/$x" "$g-narrow/$x" > "$g/$x"; done
  for part in all narrow; do find "$g-$part/found" -type f -exec ln -ft "$g/found" {} +; done
  LLVM_SYMBOLIZER=$OUT/clang-tensix-$A/bin/llvm-symbolizer python3 -B checks/hw/v4a_ran.py --cc "$CC" --log "$r/card-job.txt" "$r" "$OUT/v4a-card-gcc-results" "$g" "$GCC/v4a" --notes "$NOTE Checker $CHECKER"
}

LIST=$OUT/release-$A-inkling-allowed-$CHECKER.txt
CAUSES=$OUT/release-$A-${WHAT#*.}-causes-$CHECKER.txt      # what the gate refuses, from judge.inkling or judge.qwen, for the score of card.inkling and card.qwen
refused() {      # a model needs all of its programs, so one refusal keeps it from the card. Then the causes are the failures of the test
  [ -s "$CAUSES" ] || fail "run release.sh judge.${WHAT#*.} $A first"
  sed -n 's/^  \(HAZ-[0-9]* |\|vector unit |\)/FAIL refused by the gate | \1/p' "$CAUSES"
  fail "the gate refuses programs, nothing ran"
}
judge_inkling() {      # V5 builds the kernels as the model's own launch does, from its options. The server's own build has to come out with the same bytes, or it does not run (only_judged.sh)
  local g=$OUT/release-$A-inkling
  read_again "$OUT/ink-gcc" inkling
  if [ ! -s "$g/complete" ]; then      # building again for another checker is not needed: then the programs are read again
    rm -rf "$g"
    ./dev.sh HW bash -c "checks/hw/gate.sh $g $CC record && checks/v5/run.py --sets inkling --full --cc $g/clang++" || fail "Inkling's kernels do not all build"
    echo "$CHECKER" > "$g/complete"
  fi
  [ "$(cat "$g/complete")" = "$CHECKER" ] || { read_again "$g" "inkling-$A"; g=$GCC/inkling-$A; }
  rm -f "$LIST" "$LIST.part"
  ./dev.sh HW bash -c "checks/hw/gate_compare.py --causes --allowed=$LIST.part $g $GCC/inkling" 2>&1 | tee "$CAUSES" || fail "the gate refuses programs of Inkling, by cause above"
  mv "$LIST.part" "$LIST"      # only if every program may run: the server needs them all
}
judge_qwen() {
  [ -d "$OUT/v8/$A" ] || python3 -B checks/v8/run.py build "$A" --cc "$CC" --args '-w -g' || fail "the engine does not build"
  python3 -B checks/v8/run.py judge "$A" gcc-g 2>&1 | tee "$CAUSES" || fail "the gate refuses firmware of the engine, by cause above"
}
newest() { ls -t $1 2> /dev/null | head -1; }
inkling() {
  local cc=$OUT/release-$A$AGAIN-inkling-cc n=$A$AGAIN v=$OUT/v7 i f=()
  new "$cc"; checks/hw/only_judged.sh "$cc" "$CC" "$LIST" || fail "only_judged.sh"
  python3 -B checks/v7/run.py serve "$n" --cc "$cc/bin/clang++" --rounds 2 >&3 2>&3 || fail "the server with the 50 prompts"
  python3 -B checks/v7/run.py compare "$v/gcc-serve-20261228T003624Z.jsonl" "$(newest "$v/$n-serve-*.jsonl")" --cc "$CC" || fail "answers"
  for i in 1 2 3; do
    python3 -B checks/v7/run.py speed "$n" --cc "$cc/bin/clang++" --keep-cache --rounds 6 >&3 2>&3 || fail "start $i for the speed"
    f+=("$(newest "$v/$n-speed-*.jsonl")")
  done      # GCC's three starts and the one that counts for its spread are of 28 December, with the same set-up
  python3 -B checks/v7/run.py faster --gcc "$v"/gcc-speed-20261228T{134033,140528,142455}Z.jsonl --also "$v/gcc-speed-20261228T132440Z.jsonl" --other "${f[@]}"
}
qwen() {
  local v=$OUT/v8 x of=() with=()
  for x in gcc "$A" "$A" gcc gcc "$A"; do
    python3 -B checks/v8/run.py serve "$x" --rounds 4 >&3 2>&3 || fail "the server with the firmware of $x"
    [ "$x" = gcc ] && of+=("$(newest "$v/gcc-2*.jsonl")") || with+=("$(newest "$v/$x-2*.jsonl")")
  done
  python3 -B checks/v8/run.py compare "${of[0]}" "${with[@]}" --cc "$CC" || fail "answers"
  python3 -B checks/v8/run.py faster --gcc "${of[@]}" --other "${with[@]}"
}

case $WHAT in
prepare)
  mkdir -p "$GCC"
  read_again "$OUT/v6-gcc-8" v6 -v "$TBD:/tbd:ro"
  read_again "$OUT/again-gcc-7" v4b
  read_again "$OUT/v4a-card-gcc-b6b" v4a
  echo "RELEASE prepare $A PASS: $(head -1 "$OUT/clang-tensix-$A/llvm-commit"), checker $CHECKER, GCC's folders in $GCC" ;;
card.vector) scored vector ;;
card.waits) scored waits ;;
card.metal) ready v4b; scored metal ;;
card.library) ready v4a; scored library ;;
card.recursive_tbd) ready v6; scored tbd ;;
judge.inkling) export CPUS=${CPUS:-8} MEM=${MEM:-14g}; judge_inkling; echo "RELEASE $WHAT $A PASS: $(wc -l < "$LIST") different programs may run" ;;
judge.qwen) judge_qwen; echo "RELEASE $WHAT $A PASS" ;;
card.inkling) [ -s "$LIST" ] && scored inkling || scored refused ;;
card.qwen) [ -s "$OUT/v8/$A/judged" ] && scored qwen || scored refused ;;
compare)
  [ -n "$B" ] || fail "compare needs two commits"
  ready v6
  j() {      # <compiler> <name> <what comes from LLVM> <arguments of V6>
    local c=$1 n=$2 what=$3; shift 3; local g=$OUT/release-$c$AGAIN-$n; new "$g"; log "release-$c-$n"
    checks/hw/card run --name "tbd-$c-$n" --kind v6 --check v6 --first 600 --log "$LOG" -e "LLVM_SYMBOLIZER=$OUT/clang-tensix-$c/bin/llvm-symbolizer" -v "$TBD:/tbd:ro" -- checks/hw/gated.py --cc "$OUT/clang-tensix-$c/bin/clang++" --gcc "$GCC/v6" --gate "$g" --target card \
      --notes "$NOTE $A against $B, here $c. $what from LLVM, no options, the rest and tt-metal's firmware from GCC (ADR-011). Load $(cut -d' ' -f1-3 /proc/loadavg)" -- checks/v6/run.py --tbd /tbd --mode resident "$@"
    grep -q "^V6 results PASS" "$LOG" || fail "$c $n: results differ or are missing, see $LOG"
    grep "^V6 .*Mcyc\|^V6 speed" "$LOG" | sed "s/^/COMPARE $c $n   /"
  }
  for r in 1 2; do      # inside a run GCC and LLVM take turns, and the two compilers change their order from round to round
    [ $r = 1 ] && order="$A $B" || order="$B $A"
    for c in $order; do j "$c" "all$r" "Every kernel" --runs 3; done
    for x in math:trisc1 reader:ncrisc writer:brisc unpack:trisc0 pack:trisc2; do
      for c in $order; do j "$c" "${x%:*}$r" "The ${x%:*} program alone" --runs 1 --kernels 'k22*' --procs "${x#*:}"; done
    done
  done
  echo "RELEASE compare $A $B PASS: every result equal to GCC's. The speed is in the lines COMPARE" ;;
*) fail "unknown step" ;;
esac
