#!/usr/bin/env bash
# Which compiler does checks/cc/riscv-tt-elf-g++ choose? Runs it with two programs that only say who was called. Compiles nothing.
# The command lines are shortened ones of tt-metal, of its kernel library tests and of tt-lab.
# Not shown: that a real build uses these forms. V4b, V4a and V5 show that, because an unknown file stops them.
# Covers: FND-046
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd -P)"
D=$(mktemp -d); trap 'rm -rf "$D"' EXIT
mkdir -p "$D/tc/compiler/bin"
cp "$HERE/riscv-tt-elf-g++" "$D/tc/compiler/bin/"
for w in ref test; do printf '#!/bin/sh\necho %s\n' $w > "$D/$w"; chmod +x "$D/$w"; done
printf "REF='%s'\nTEST='%s'\nTEST_ARGS=''\nTEST_LINK_ARGS=''\nTEST_LAST_ARGS=''\nHELPERS=''\nLOG=''\n" "$D/ref" "$D/test" > "$D/tc/cc.conf"
printf '@firmware * ref\n@query * ref\n@pch * both\n* * test\n' > "$D/tc/rules"      # what `setup` writes for `test`
bad=0 n=0
is() {   # <expected: words the compilers print, or "error <part of the message>"> <what> <arguments...>
  local want=$1 what=$2 got code; shift 2
  got=$("$D/tc/compiler/bin/riscv-tt-elf-g++" "$@" 2>&1); code=$?
  n=$((n + 1))
  if [[ $want == error* ]]; then [ $code = 2 ] && [[ $got == *"${want#error }"* ]] && return
  else [ $code = 0 ] && [ "$(echo $got)" = "$want" ] && return; fi
  echo "FAIL $what: expected '$want', got exit code $code and '$got'"; bad=$((bad + 1))
}
C=/c/tt-metal-cache1
is test "a kernel" -O2 -DKERNEL_BUILD -DCOMPILE_FOR_BRISC=1 '-DFULL_KERNEL_NAME="reader/12/"' -c -o $C/kernels/reader/12/brisc/brisck.o brisck.cc
is test "its link" -T/r/kernel_brisc.ld brisck.o -o $C/kernels/reader/12/brisc/brisc.elf
is ref "firmware" -O3 -DCOMPILE_FOR_TRISC=1 -DFW_BUILD -c -o $C/firmware/trisc1/trisc.7.o trisc.cc -MF trisc.d
is ref "its link" -nostartfiles -T/r/toolchain/blackhole/firmware_trisc1.ld crt0.o trisc.7.o -o $C/firmware/trisc1/trisc1.7.elf
is "ref test" "a precompiled header" -DFW_BUILD -x c++-header -o /c/pch/1/pch.h.gch pch.h
is ref "a question" -print-file-name=libgcc.a
is ref "the version" --version
is test "a kernel library test" -DLLK_TRISC_MATH -Tsections.ld a.cpp -o /t/sources/eltwise/sfpu_test/v1/elf/math.elf
is test "the starter of these tests" -Tbrisc.ld brisc.cpp -o /t/shared/elf/brisc.elf
is test "tt-lab" -Tx.ld a.cc -o /e/_out/trisc1_math.elf
is "error my.cc is no kernel or firmware" "a file of one's own" -mcpu=tt-bh-tensix -O3 -c -o /tmp/my.o my.cc
is "error my.cc is no kernel or firmware" "the same without -o" -c my.cc
is "error my.o is no kernel or firmware" "its link" my.o -o my.elf
is "error firmware.cc is no kernel or firmware" "a file that is only called firmware" -c firmware.cc -o /tmp/firmware/my.o
is "error x.cc belongs to a kernel, but nothing says to which" "a kernel without a name" -DKERNEL_BUILD -c x.cc -o x.o
[ $bad = 0 ] && echo "choice PASS: $n command lines" || { echo "choice FAIL: $bad of $n"; exit 1; }
