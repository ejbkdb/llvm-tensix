# Sourced by run.sh: every check of H0 with something planted that it must find. bad/g++ is GCC with one fault (see there).
# Finding it is not enough: the check must say what it found, so a check that is simply broken does not count.
B=checks/H0/bad/g++
T1=/opt/venv/lib/python3.10/site-packages/ttnn/tt_metal
sabotage() {     # <name> <file in tt_metal> <sed expression>: a copy of tt_metal with one line changed
  local d="$OUT/bad-$1"; rm -rf "$d"; cp -r "$T1" "$d"; chmod -R u+w "$d"
  sed -i -E "$3" "$d/$2"
  ! cmp -s "$T1/$2" "$d/$2" || { echo "sabotage $1 changed nothing" >&2; rm -rf "$d"; }      # then the check has no tree and fails
}

caught "V1: one operand bit is wrong" "^FAIL words" env FAULT=flip checks/v1/run.py --cc "$B"
caught "V1: the disassembler names a wrong register" "^FAIL (read|write)" checks/v1/run.py --objdump checks/H0/bad/objdump

caught "V3: one operand bit is wrong" "^FAIL .*lanes differ" env FAULT=flip checks/v3/run.py --cc "$B"
caught "V3: v_else does nothing" "^FAIL .*lanes differ" env FAULT=else checks/v3/run.py --cc "$B"
caught "V3: a leftover GCC binary" "^FAIL .*GCC: " env FAULT=disguise checks/v3/run.py --cc "$B"
caught "V3: a wrong value after a program that left addressing changed" "^FAIL 2_known .*lanes differ, first dst_reg.63. lane 0" \
  checks/v3/run.py checks/H0/spoil --test-args=-DPLANTED
step "V3: that program is right when nothing is planted" env EVIDENCE=off checks/v3/run.py checks/H0/spoil --expect checks/H0/spoil/expect.py
# A missing wait between vector instructions is not found by V3, nor by anything else that runs on the simulator, because the
# simulator does not model it. S1's checker and the card find those. If this step ever fails, the simulator has learned it.
step "V3 on the simulator does not see a missing wait between vector instructions (FND-005)" \
  python3 tools/trace/evidence.py run --check v3.nowait --target simulator --ids FND-005 -- env FAULT=nowait EVIDENCE=off checks/v3/run.py --cc "$B"

# In full: the quick mode takes 24 of these 3,047 tests, and none of the 24 uses the absolute value.
sabotage abs hw/ckernels/blackhole/metal/llk_api/llk_sfpu/ckernel_sfpu_abs.h 's/= sfpi::abs\(v\);$/= -sfpi::abs(v);/'
caught "V4a: absolute value has the wrong sign" "^FAIL .*failed, GCC passed" checks/v4/llk.py --full --files test_eltwise_unary_sfpu.py --tree "$OUT/bad-abs"
sabotage wait tt-llk/tt_llk_blackhole/llk_lib/llk_pack_common.h 's/^\s*TTI_SEMWAIT\(.*MATH_PACK.*$//'
caught "V4a: the packer does not wait for the math unit" "^FAIL .*failed, GCC passed" checks/v4/llk.py --quick --files test_eltwise_unary_datacopy.py,test_matmul.py --tree "$OUT/bad-wait"
caught "V4a: a leftover GCC binary" "^FAIL .*GCC: " env FAULT=disguise checks/v4/llk.py --quick --files test_pack.py --cc "$B"

caught "V4b: one operand bit is wrong" "^FAIL .*bytes differ" env FAULT=flip checks/v4/metal.py --cc "$B"
caught "V4b: a leftover GCC binary" "^FAIL .*GCC: " env FAULT=disguise checks/v4/metal.py --cc "$B"
caught "V4b: an undefined function" "undefined (reference|symbol).*planted_missing" env FAULT=undef checks/v4/metal.py --cc "$B"

caught "V5: an undefined function" "undefined (reference|symbol).*planted_missing" env FAULT=undef checks/v5/run.py --quick --sets inkling --only 'attn*' --cc "$B"
caught "V5: a program the loader cannot place" "^FAIL .*loader" env FAULT=noreloc checks/v5/run.py --quick --sets inkling --only 'attn*' --cc "$B"
caught "V5: a leftover GCC binary" "^FAIL .*GCC: " env FAULT=disguise checks/v5/run.py --quick --sets inkling --only 'attn*' --cc "$B"
caught "V5: one operand bit is wrong" "^FAIL .*cached" env FAULT=flip REAL_GXX=/ref/models/inkling/runtime/sfpi/compiler/bin/riscv-tt-elf-g++ \
  checks/v5/run.py --quick --exact --sets inkling --only 'attn*' --cc "$B"
# tt-lab's build drops the environment, so its fault is written into the compiler itself.
for f in none undef; do
  printf '#!/bin/bash\nFAULT=%s REAL_GXX=/ref/models/ttlab/sfpi/compiler/bin/riscv-tt-elf-g++ exec "%s" "$@"\n' $f "$PWD/$B" > "$OUT/ttlab-$f"
  chmod +x "$OUT/ttlab-$f"
done
step "V5: tt-lab builds through the fault script when it plants nothing" env EVIDENCE=off checks/v5/run.py --quick --sets ttlab --cc "$OUT/ttlab-none"
caught "V5: tt-lab firmware with an undefined function" "undefined (reference|symbol).*planted_missing" checks/v5/run.py --quick --sets ttlab --cc "$OUT/ttlab-undef"
rm -rf "$OUT/bad-abs" "$OUT/bad-wait"
