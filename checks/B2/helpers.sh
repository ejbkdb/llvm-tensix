#!/usr/bin/env bash
# tools/link/helpers.sh gives objects that both linkers take, with the compiler of either side.
#   helpers.sh <clang++>
# A small program that calls into all three is linked by lld and by GNU ld, with and without link-time optimisation.
# Each must link, without anything undefined. With lld and -flto the unused functions must be gone, which shows that
# LLVM's data for link-time optimisation in the objects is used.
# It does not run the program: V4b does that, with kernels.
set -euo pipefail
CC=$1 BIN=$(dirname "$1") T=/ref/models/inkling
S=$T/runtime/sfpi; GXX=$S/compiler/bin/riscv-tt-elf-g++
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
tools/link/helpers.sh "$CC" "$S" "$T" /ref/models/helpers "$W/o"
cat > "$W/k.cc" <<'CC'
#include <cstdint>
uint32_t noc_get_cmd_buf();
void noc_set_cmd_buf(uint32_t);
void l1_to_local_mem_copy(uint32_t *, uint32_t *, int32_t);
void wait_tdma_movers_done(uint32_t);
extern "C" void _start() {
  noc_set_cmd_buf(noc_get_cmd_buf() + 1);
  wait_tdma_movers_done(1);
  l1_to_local_mem_copy((uint32_t *)0xffb00000, (uint32_t *)0x1000, 8);
}
CC
CLANG=("$CC" --target=riscv32-unknown-elf "--gcc-install-dir=$(dirname "$("$GXX" -print-libgcc-file-name)" | sed 's,/bh-ilp32$,,')"
  "--sysroot=$S/compiler/riscv-tt-elf" -fuse-ld=lld -Wl,--image-base=0)
declare -A size
link() {                       # link <name> <compiler and options...>
  local n=$1; shift
  "$@" -mcpu=tt-bh -O2 -nostdlib -Wl,-Ttext=0x2000 "$W/k.cc" "$W"/o/{noc,substitutes,tdma_xmov}.o -o "$W/$n" || { echo "helpers FAIL: $n does not link"; exit 1; }
  [ -z "$("$BIN/llvm-nm" -u "$W/$n")" ] || { echo "helpers FAIL: $n has undefined names"; exit 1; }
  size[$n]=$("$BIN/llvm-size" "$W/$n" | awk 'NR==2 {print $1}')
}
link lld "${CLANG[@]}"
link lld-lto "${CLANG[@]}" -flto
link gnu "$GXX"
link gnu-lto "$GXX" -flto
[ "${size[lld-lto]}" -lt $((size[lld] / 2)) ] || { echo "helpers FAIL: link-time optimisation does not see into the objects"; exit 1; }
echo "helpers PASS: 3 objects, 4 links, bytes of code: $(for n in lld lld-lto gnu gnu-lto; do printf '%s %s  ' $n "${size[$n]}"; done)"
