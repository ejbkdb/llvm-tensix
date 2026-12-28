#!/usr/bin/env bash
# Builds the kernel of this folder with a compiler of the port, inside tt-metal's own build, and runs it on the simulator.
#   ./dev.sh <ID> docs/examples/own-kernel/run.sh <clang++> [<folder to keep the result in>]
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
CLANG=$1 KEEP=${2:-$(mktemp -d /tmp/own-XXXX)}
TTNN=/opt/venv/lib/python3.10/site-packages/ttnn SFPI=/opt/tenstorrent/sfpi
[ ! -e "$KEEP/root" ] || { echo "$KEEP/root exists already: give a new folder" >&2; exit 2; }

# 1. A tt-metal folder like the installed one, in which only the compiler is another.
mkdir -p "$KEEP/root/runtime"
for f in "$TTNN"/*; do [ "$(basename "$f")" = runtime ] || ln -s "$f" "$KEEP/root/"; done
ln -s "$TTNN/runtime/hw" "$KEEP/root/runtime/hw"

# 2. The toolchain. With "test" GCC builds tt-metal's firmware (ADR-011), and the compiler under test builds every kernel.
"$HERE/../../../checks/cc/setup" "$KEEP/root/runtime/sfpi" "$SFPI" "$CLANG" test "$TTNN"

# 3. tt-metal builds, loads and starts the kernel. The cache starts empty, so that no kernel of another compiler is used.
export TT_METAL_HOME=$KEEP/root TT_METAL_RUNTIME_ROOT=$KEEP/root TT_METAL_CACHE=$KEEP/cache
cd "$KEEP"      # ttnn writes a folder "generated" where it is started
python3 "$HERE/run.py" > "$KEEP/log" 2>&1 || { grep -E ' error: |rror: |values differ' "$KEEP/log" | cut -c1-300 | head -10 || true; echo "FAIL: see $KEEP/log"; exit 1; }
grep 'values differ' "$KEEP/log"

# 4. Which compiler built each program, read from the program itself.
for p in brisc ncrisc trisc0 trisc1 trisc2; do
  f=$(find "$KEEP/cache" -path "*/kernels/*/$p/$p.elf")
  echo "$p: $(strings "$f" | grep -m1 -oE 'clang version [0-9.]+|GCC: \([^)]*\) [0-9.]+')"
done
