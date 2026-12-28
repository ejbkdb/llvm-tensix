#!/usr/bin/env bash
# Show that Mojo contains a changed LLVM.
#   mojo/check.sh patched   build if needed, then expect all three marks of patches/0001-j1-probe.patch
#   mojo/check.sh base      the control: the same commands on unmodified Mojo must show none of them
# CLEAN=1 builds from clean first, about 10 minutes. CLEAN=2 checks the last clean build. CPUS, MEM and JOBS go to build.sh. Prints PASS or FAIL per line, and fails if any line fails.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
VARIANT=${1:-patched}
OUT="$(dirname "$(git -C "$HERE" rev-parse --path-format=absolute --git-common-dir)")/work/mojo/check-$VARIANT"
rm -rf "$OUT"; mkdir -p "$OUT"
FAILED=0
say() { echo "$1  $2"; [ "$1" = PASS ] || FAILED=1; }
# expect <name> <file> <pattern>: the patched build must contain it, the unmodified build must not.
expect() {
  local found=no want=no
  [ "$VARIANT" = patched ] && want=yes
  grep -qE -- "$3" "$2" && found=yes
  if [ $found = $want ]; then say PASS "$1: present=$found"; else say FAIL "$1: present=$found, expected $want"; fi
}
mojo() { "$HERE/build.sh" "$VARIANT" run //Mojo:mojo -- "$@"; }

if [ "${CLEAN:-0}" = 1 ]; then
  "$HERE/build.sh" "$VARIANT" || { echo "FAIL  build from clean"; exit 1; }
  export CLEAN=2
fi
mojo build --print-supported-targets > "$OUT/targets.txt" 2>&1
RC=$?; [ $RC = 0 ] && say PASS "build and run Mojo" || say FAIL "build and run Mojo (exit $RC, see $OUT/targets.txt)"
grep -qE '^ *riscv32 ' "$OUT/targets.txt" && say PASS "Mojo's LLVM has RISC-V" || say FAIL "Mojo's LLVM has RISC-V"
expect "changed target description" "$OUT/targets.txt" 'riscv32 .*tt-llvm-port J1 probe'

mojo build --print-supported-cpus --target-triple riscv32-unknown-none-elf > "$OUT/cpus.txt" 2>&1
expect "new CPU, through TableGen" "$OUT/cpus.txt" 'tt-j1-probe'

# The unmodified build does not know the new CPU, so the control uses the ordinary one.
CPU=tt-j1-probe; [ "$VARIANT" = patched ] || CPU=generic-rv32
mojo build --target-triple riscv32-unknown-none-elf --target-cpu "$CPU" --emit asm \
  "$HERE/test/vec.mojo" -o "/dev/stdout" > "$OUT/vec.s" 2>&1
RC=$?; [ $RC = 0 ] && say PASS "RISC-V assembly from a <32 x float> multiply-add" || say FAIL "RISC-V assembly (exit $RC, see $OUT/vec.s)"
expect "pass at pipeline start saw plain arithmetic" "$OUT/vec.s" 'tt-j1-probe at pipeline start: fmul=[1-9][0-9]* fadd=[1-9]'

# What the README says about the pipeline. Only the probe can show these, so only the patched build is asked.
if [ "$VARIANT" = patched ]; then
  asm() { local out=$1 src=$2; shift 2
    mojo build --target-triple riscv32-unknown-none-elf --target-cpu tt-j1-probe --emit asm "$@" \
      "$HERE/test/$src" -o /dev/stdout > "$OUT/$out" 2>&1; }
  asm vec-O0.s vec.mojo -O0
  expect "the start hook also runs at -O0" "$OUT/vec-O0.s" 'at pipeline start: fmul=[1-9][0-9]* fadd=[1-9]'
  asm vec-nocontract.s vec.mojo -fp-mode contract=off
  expect "contract=off removes the merge permission" "$OUT/vec-nocontract.s" 'at pipeline start: fmul=1 fadd=1 contract=0'
  asm const.s const.mojo
  expect "constants are folded before the start hook" "$OUT/const.s" 'at pipeline start: fmul=0 fadd=0'
fi
grep -hE 'J1 probe|tt-j1-probe' "$OUT"/*.txt "$OUT"/vec.s | sort -u
exit $FAILED
