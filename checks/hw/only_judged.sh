#!/usr/bin/env bash
# Makes a clang++ that links only programs which the gate has already judged and allowed. For a server that builds its kernels itself while it holds the card (V7).
#   only_judged.sh <new folder> <clang++> <list>        then use <new folder>/bin/clang++ as --cc. <list>: from gate_compare.py --allowed=
# The gate itself cannot stand there: the model's image lacks what the checker needs, and some programs may run only because all three compute programs of their kernel were judged together.
# So the same kernels are built and judged before, without the card (V5's build of them), and here the bytes that would be loaded are compared, by their digest. A program that is not on the
# list is deleted and the link fails, as with a fault. That a server's own build gives the same bytes as V5's is therefore no assumption: if it does not, nothing runs.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
[ $# = 3 ] && [ ! -e "$1" ] && [ -s "$3" ] || { sed -n '3p' "$0"; exit 2; }
CC=$(cd "$(dirname "$2")" && pwd)/$(basename "$2")
mkdir -p "$1/bin"
D=$(realpath "$1")
cp "$3" "$D/allowed"; cp "$ROOT/checks/hw/loaded.py" "$D/"
echo "$CC" > "$D/bin/judges"      # for compiler.py: whose commit a record has to name. V7 mounts the folder of this compiler too
for x in "$(dirname "$CC")"/*; do [ "${x##*/}" = clang++ ] || ln -s "$x" "$D/bin/"; done      # tools/link and checks/cc look for the other tools beside the compiler
cat > "$D/bin/clang++" <<E
#!/usr/bin/env bash
D='$D' CC='$CC'
E
cat >> "$D/bin/clang++" <<'E'
out="" prev=""
for a in "$@"; do [ "$prev" = -o ] && out=$a; prev=$a; done
"$CC" "$@" || exit
[ -n "$out" ] && [ -f "$out" ] && [ "$(od -An -tx1 -N18 -v "$out" | tr -d ' \n' | cut -c1-8,33-36)" = 7f454c460200 ] || exit 0      # an ELF file of the kind EXEC is a program
digest=$(python3 -B "$D/loaded.py" "$out") && grep -qx "$digest" "$D/allowed" && exit 0
rm -f "$out"
echo "gate: error: refused, not among the judged programs: $out ${digest:-has no digest}" >&2
exit 1
E
chmod +x "$D/bin/clang++"
