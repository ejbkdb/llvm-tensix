#!/usr/bin/env bash
# Rebuild the helper objects of tt-metal for Blackhole that ship without machine code.
#   helpers.sh <clang++> <sfpi folder> <tt-metal tree> <folder with noc.c and tdma_xmov.c> <new folder>
#
# substitutes.o, noc.o and tdma_xmov.o hold only GCC's internal data for link-time optimisation, which no other compiler reads.
# tmu-crt0.o in the same folder holds machine code and needs no rebuild.
#
# The new objects are ordinary ones, so that any linker takes them. They hold LLVM's data for link-time optimisation as well, in
# a section that a linker ignores unless told otherwise (lld: --fat-lto-objects). A kernel then has the helpers inlined, as in
# GCC's build. The flags are those of tt_metal/hw/CMakeLists.txt.
#
# The script fails if an object has no machine code or lacks a function that kernels take from it.
set -euo pipefail
[ $# = 5 ] || { sed -n '2,3p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
CC=$1 SFPI=$2 T=$3 SRC=$4 OUT=$5
BIN=$(dirname "$CC") G=$SFPI/compiler
V=$("$G/bin/riscv-tt-elf-g++" -dumpfullversion)
I=$T/tt_metal/hw/inc B=$T/tt_metal/hw/inc/internal/tt-1xx/blackhole L=$T/tt_metal/tt-llk/tt_llk_blackhole
FLAGS=(--target=riscv32-unknown-elf "--gcc-install-dir=$G/lib/gcc/riscv-tt-elf/$V" "--sysroot=$G/riscv-tt-elf"
  -mcpu=tt-bh -std=c++17 -Os -flto -ffat-lto-objects -ffast-math -fno-use-cxa-atexit -fno-exceptions
  -fno-tree-loop-distribute-patterns -Wall -Wno-unknown-attributes -Wno-ignored-attributes -Wno-empty-body -DTENSIX_FIRMWARE
  -I"$T" -I"$T/tt_metal" -I"$T/tt_metal/api" -I"$T/tt_metal/api/tt-metalium" -I"$I" -I"$I/debug"
  -I"$T/tt_metal/hw/firmware/src/tt-1xx" -I"$B" -I"$B/blackhole_defines" -I"$B/noc" -I"$T/tt_metal/hostdevcommon/api"
  -I"$T/tt_metal/hw/ckernels/blackhole/metal/common" -I"$T/tt_metal/hw/ckernels/blackhole/metal/llk_io"
  -I"$L/common/inc" -I"$L/llk_lib")

build() {                      # build <source> <function that must be in the object>...
  local o; o=$OUT/$(basename "${1%.*}").o
  "$CC" "${FLAGS[@]}" -x c++ -c -o "$o" "$1"; shift
  local defined; defined=$("$BIN/llvm-readelf" -sW --demangle "$o" | awk '$4=="FUNC" && $3>0 {$1=$2=$3=$4=$5=$6=$7=""; print}')
  for f in "$@"; do
    grep -qE "(^| )$f(\(|$)" <<< "$defined" || { echo "helpers.sh: $o has no machine code for $f" >&2; exit 1; }
  done
  echo "$o: $(wc -l <<< "$defined") functions"
}
mkdir -p "$OUT"
build "$T/tt_metal/hw/toolchain/substitutes.cpp" atexit exit wzerorange l1_to_local_mem_copy
build "$SRC/noc.c" noc_set_cmd_buf noc_get_cmd_buf
build "$SRC/tdma_xmov.c" tdma_xmov
