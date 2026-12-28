#!/usr/bin/env bash
# Build tt-metal's helper objects with the compiler under test.
#   helpers.sh <toolchain from setup> <tt-metal tree>
# Flags are those of tt_metal/hw/CMakeLists.txt. The model images lack two of the sources, so these come
# from work/ref/models/helpers (container/setup.sh copies them out of the user's tt-metal checkout).
set -euo pipefail
. "$1/cc.conf"
T=$2; H=${HELPER_SRC:-/ref/models/helpers}
# Clang's objects are made by the script that users run, so the checks link what users link.
if "$TEST" --version | grep -q clang; then
  exec "$(dirname "$0")/../../tools/link/helpers.sh" "$TEST" "$(dirname "$REF")/../.." "$T" "$H" "$HELPERS"
fi
I=$T/tt_metal/hw/inc; B=$I/internal/tt-1xx/blackhole; L=$T/tt_metal/tt-llk/tt_llk_blackhole
mkdir -p "$HELPERS"
for s in "$T/tt_metal/hw/toolchain/substitutes.cpp" "$H/noc.c" "$H/tdma_xmov.c"; do
  o=${s##*/}; std=(-std=c++17)
  # shellcheck disable=SC2086
  "$TEST" $TEST_ARGS -mcpu=tt-bh "${std[@]}" -flto=auto -ffast-math -fno-use-cxa-atexit -fno-exceptions -Wall \
    -Wno-deprecated-declarations -Wno-unknown-pragmas -Os -fno-tree-loop-distribute-patterns -DTENSIX_FIRMWARE \
    -I"$T" -I"$T/tt_metal" -I"$T/tt_metal/api" -I"$T/tt_metal/api/tt-metalium" -I"$I" -I"$I/debug" \
    -I"$T/tt_metal/hw/firmware/src/tt-1xx" -I"$B" -I"$B/blackhole_defines" -I"$B/noc" -I"$T/tt_metal/hostdevcommon/api" \
    -I"$T/tt_metal/hw/ckernels/blackhole/metal/common" -I"$T/tt_metal/hw/ckernels/blackhole/metal/llk_io" \
    -I"$L/common/inc" -I"$L/llk_lib" -x c++ -c -o "$HELPERS/${o%.*}.o" "$s"
done
