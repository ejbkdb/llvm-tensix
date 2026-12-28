#!/usr/bin/env bash
# run.sh <llc>
# Builds loops.ll as it is, and without its debug value, for a RISC-V processor
# without Tensix. Fails if the instructions differ.
set -eu
here="$(dirname "$0")"
code() {
  "$1" -mtriple=riscv32 -mcpu=generic-rv32 -mattr=+m,+zba -o - |
    sed 's/[[:space:]]*#.*//' | grep -v '^[[:space:]]*\.\|^\.L\|^$'
}
if diff <(sed '/#dbg_value/d' "$here/loops.ll" | code "$1") <(code "$1" < "$here/loops.ll"); then
  echo 'same code'
else
  echo 'the debug value changes the code'
  exit 1
fi
