# Shared by every checks/<ID>/run.sh. Source it; then list steps, and end with `finish`.
#
#   step   <name> <command...>             the command must succeed
#   caught <name> <pattern> <command...>   the command must fail, and say why in words that match the pattern
#   manual <name>                          a condition no script can judge. Printed every time, never counted as passed
#
# All steps run even after a failure. A tool that does not exist yet is a failed step, not a skipped one.
# Options of every run.sh: --quick (smaller samples), --merged (the "Merged" list of a phase 3 package), --only <text in the name>.
#
# Commands these scripts expect from other packages:
#   S1  checks/hazards/{encoding,lint,test_check}.py
#       checks/hazards/kernels.py --out <folder> [--judge] <folder of ELFs>   with --judge: exit 1 and a line with "compiler" if a wait is
#       missing in code that the compiler generated
#   B6  checks/B6/rows.sh: compiles its tests for every row of spec/hazards.md and runs checks/hazards/check.py on them
#   S2  checks/S2/examples.py <spec files>
#   T1  checks/v3/gen/run.py --count n [--seed n] [--cc c] [--ir] [--conditions depth] [--live n] [--stages] [--faults]
#       checks/masks/run.py --count n [--seed n] [--cc c]
#   H1  checks/v2/run.py; checks/v2/test.py for its planted faults
#   D1  tools/trace/trace.py --check, tools/trace/test_trace.py
#   J1  mojo/check.sh patched|base, on the host
#   J2  checks/J2/functions.sh: functions in Mojo and SFPI side by side, and the call into the kernel library
#   HW  checks/hw/test_probe.py, checks/v6/run.py, checks/v7/run.py, checks/v8/run.py
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[1]}")/../.."
PKG=${PKG:-$(basename "$(dirname "$(realpath "${BASH_SOURCE[1]}")")")}
if [ -z "${OUT:-}" ]; then ROOT_=$(pwd -P); OUT="${ROOT_%%/work/wt/*}/work/out/$PKG"; mkdir -p "$OUT"; fi     # on the host
QUICK=0 MERGED=0 ONLY="" FAILED=() CAUGHT=0 PASSED=0 MANUAL=()
while [ $# -gt 0 ]; do
  case "$1" in
    --quick) QUICK=1 ;; --merged) MERGED=1 ;; --only) ONLY=$2; shift ;;
    *) echo "unknown option $1. Options: --quick, --merged, --only <text>" >&2; exit 2 ;;
  esac; shift
done
GXX=/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++
CLANG=${LLVM_BUILD:-/none}/bin/clang++
SEED=${SEED:-$(date +%s)}                 # new programs in every run; printed, so that a failure can be repeated
SAMPLE=--full; [ "$QUICK" = 1 ] && SAMPLE=--quick
n() { [ "$QUICK" = 1 ] && echo $(($1 / 50)) || echo "$1"; }      # number of random programs
wanted() { [ -z "$ONLY" ] || [[ $1 == *"$ONLY"* ]]; }

step() {
  local name=$1; shift; wanted "$name" || return 0
  echo; echo "== $name"; echo "   $*"
  local r=0; "$@" || r=$?
  if [ $r = 0 ]; then PASSED=$((PASSED + 1)); else echo "== FAILED (exit $r): $name"; FAILED+=("$name"); fi
}
caught() {
  local name=$1 pattern=$2 log r; shift 2; wanted "$name" || return 0
  log="${OUT:?}/caught-$(echo "$name" | tr -c 'A-Za-z0-9\n' _).log"
  echo; echo "== planted fault: $name"; echo "   $*"
  EVIDENCE=off "$@" > "$log" 2>&1; r=$?
  if [ $r = 0 ]; then echo "== NOT FOUND: $name (log $log)"; FAILED+=("planted fault not found: $name")
  elif ! grep -qE -- "$pattern" "$log"; then
    tail -5 "$log"; echo "== FAILED FOR ANOTHER REASON: $name (log $log)"; FAILED+=("planted fault, wrong reason: $name")
  else echo "   found: $(grep -m1 -E -- "$pattern" "$log" | cut -c1-200)"; CAUGHT=$((CAUGHT + 1)); fi
}
manual() { MANUAL+=("$1"); }
llvm() { step "LLVM builds" container/llvm-build.sh "$@"; }
finish() {
  echo; for m in "${MANUAL[@]}"; do echo "NOT CHECKED HERE: $m"; done
  if [ $((PASSED + CAUGHT + ${#FAILED[@]})) = 0 ]; then echo "$PKG FAIL: nothing ran"; exit 1; fi
  if [ ${#FAILED[@]} = 0 ]; then echo "$PKG PASS: $PASSED steps, $CAUGHT planted faults found, seed $SEED"; exit 0; fi
  echo "$PKG FAIL: $PASSED steps passed, $CAUGHT planted faults found, ${#FAILED[@]} failed, seed $SEED"; printf '  %s\n' "${FAILED[@]}"; exit 1
}
