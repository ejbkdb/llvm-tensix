#!/usr/bin/env bash
# Makes a clang++ that lets S1's checker judge every program it links, before anything can run it.
#   gate.sh <new folder> <clang++> [refuse|record|objects[:HAZ-NNN]|<gate folder of GCC>]        then use <new folder>/clang++ as --cc of any check
# For each linked program one line in <new folder>/log: findings that are certain, findings that are possible, sha256 of the file, its path, tab-separated.
# Each build that fails gets a line in <new folder>/failed: what it should have made, and the first error. A check can hide it behind a refused program of the same test.
# The findings themselves go to <new folder>/found/<sha256>, and the program beside them, <sha256>.elf. <sha256>.<first 12 digits of the SHA-256 of the path's line>.verdict is what gate_compare.py said. refuse (the default): a program with a certain finding is deleted and the link fails, so no
# check can put it on the card. A folder of GCC's findings, made with `record`: gate_compare.py decides, with the integrator's rule for certain and possible findings. A checker that ends without a verdict counts as a finding.
# objects: for V2 and V3, which never link through the compiler. Every object is judged as it is compiled, and one with any finding, certain or possible, is deleted and the compile fails.
#   objects:HAZ-030 leaves out that row, for programs whose frame waits by the clock, which the checker cannot follow (checks/v2/frame.py: 2,000 cycles after the seed). It stays in found/ and log.
# A compiler whose folder has a file DO-NOT-USE builds nothing. A file ONLY-FOR there has the processors in its first line, for example `brisc ncrisc`: a program for another one is refused.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
[ $# -ge 2 ] && [ ! -e "$1" ] || { sed -n '3p' "$0"; exit 2; }
mkdir -p "$1/found"
: > "$1/failed"
D=$(realpath "$1") CC=$(cd "$(dirname "$2")" && pwd)/$(basename "$2") HOW=${3:-refuse}
[ "$HOW" = refuse ] || [ "$HOW" = record ] || [[ $HOW =~ ^objects(:HAZ-[0-9]{3})?$ ]] || { [ -f "$HOW/log" ] && HOW=$(realpath "$HOW"); } || { echo "gate: $HOW has no log" >&2; exit 2; }
echo "$CC" > "$D/judges"      # for compiler.py: whose commit a record has to name
cat > "$D/clang++" <<S
#!/usr/bin/env bash
D='$D' CC='$CC' HOW='$HOW' READ='$ROOT/checks/hw/gate_read.py' COMPARE='$ROOT/checks/hw/gate_compare.py'
S
cat >> "$D/clang++" <<'S'
for d in "$(dirname "$CC")" "$(dirname "$(dirname "$CC")")" "$(dirname "$(dirname "$(realpath "$CC")")")"; do      # at every call: the integrator can add it at any time
  [ ! -e "$d/DO-NOT-USE" ] || { echo "gate: refused, $d/DO-NOT-USE: $(cat "$d/DO-NOT-USE")" >&2; exit 1; }
done
out="" prev=""
for a in "$@"; do [ "$prev" = -o ] && out=$a; prev=$a; done
err=$(mktemp) rc=0
"$CC" "$@" 2> "$err" || rc=$?
cat "$err" >&2      # a test harness that builds several programs at a time may show only one of their errors, so each failed build is written down here
[ "$rc" = 0 ] || printf '%s\t%s\n' "$([ -z "$out" ] || realpath -m "$out")" "$(grep -m1 'error:\|undefined reference\|will not fit' "$err" | tr '\t' ' ' | cut -c1-300)" >> "$D/failed"
rm -f "$err"
[ "$rc" = 0 ] || exit "$rc"
printf '%q ' "$PWD" "$@" >> "$D/commands"; echo >> "$D/commands"      # to build a program again without the card
out="" prev="" link=1
for a in "$@"; do
  [ "$prev" = -o ] && out=$a
  case "$a" in -c|-E|-S|--version|-v|-dump*|-print*|-fsyntax-only) link=0 ;; *.h|*.hpp) [ "$prev" = -include ] || link=0 ;; esac
  prev=$a
done
case "$HOW $out" in objects*.o) link=1 ;; objects*) link=0 ;; esac
[ "$link" = 1 ] && [ -f "$out" ] || exit 0
tool=$(dirname "$(realpath "$CC")")/llvm-symbolizer      # the checker needs it for LLVM's line tables, and on the card there is no build of LLVM to take it from
[ ! -x "$tool" ] || export LLVM_SYMBOLIZER=$tool
only="$(dirname "$(dirname "$CC")")/ONLY-FOR" p=$(realpath "$out") proc=?
if [ -e "$only" ]; then
  if [[ $p =~ /kernels/[^/]+/[0-9]+/([a-z0-9_]+)/ ]] || [[ $p =~ /_out/([a-z]+[0-9]?)[a-z0-9_]*\.elf$ ]]; then proc=${BASH_REMATCH[1]}; fi
  grep -qwF -- "$proc" <(head -1 "$only") || { echo "gate: refused, $only names \"$(head -1 "$only")\" and $out is for $proc" >&2; rm -f "$out"; exit 1; }
fi
sum=$(sha256sum "$out" | cut -c1-64)
known=$(grep -m1 -P "^[0-9]+\t[0-9]+\t$sum\t" "$D/log" 2>/dev/null | cut -f1,2) || true      # a refused variant is built again for each of its tests: the same file, the same checker
[ -z "$known" ] || read -r certain possible <<< "$known"
[ -n "$known" ] || read -r certain possible < <(python3 -B "$READ" "$out" "$D/found/$sum"; echo "error 0" 2>/dev/null)      # the second line counts only if the first is missing
cp "$out" "$D/found/$sum.elf"      # the program itself, for whoever has to look into it and for a later version of the checker
printf '%s\t%s\t%s\t%s\n' "$certain" "$possible" "$sum" "$(realpath "$out")" >> "$D/log"
[ "$HOW" = record ] || { [ "$HOW" = refuse ] && [ "$certain" = 0 ]; } || { [[ $HOW = objects* ]] && [ "$certain" != error ] && ! grep "^HAZ-" "$D/found/$sum" | grep -qv "^${HOW#objects:} "; } || { v="$D/found/$sum.$(realpath "$out" | sha256sum | cut -c1-12).verdict"; [ "$HOW" != refuse ] && [[ $HOW != objects* ]] && [ "$certain" != error ] && python3 -B "$COMPARE" --one "$D/found/$sum" "$(realpath "$out")" "$HOW" > "$v" 2>&1; } || no=1
[ ! -s "${v:-}" ] || cat "$v" >&2
[ -n "${no:-}" ] || exit 0
rows=$(grep -oh "^HAZ-[0-9]*\|^vector unit" "$([ -e "${v:-}" ] && echo "$v" || echo "$D/found/$sum")" | sort -u | paste -sd, -)      # "error", because V4a's plugin and people look for that word
echo "gate: error: refused, S1's checker finds a missing wait, ${rows:-no verdict}, in $out, see $D/found/$sum" >&2; rm -f "$out"; exit 1
S
for t in "$(dirname "$CC")"/*; do [ -e "$D/$(basename "$t")" ] || ln -s "$t" "$D/"; done      # checks look for the compiler's other tools beside it
chmod +x "$D/clang++"
