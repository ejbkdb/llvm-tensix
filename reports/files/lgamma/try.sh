#!/bin/bash
# try.sh: run as `./dev.sh <ID> bash <this file>`. Builds lgamma.cc with 1, 2 and 8 iterations, as it is (a) and with every sign change folded
# into the SFPMAD, SFPADD or SFPMUL that uses it (b). On LLVM d3a4c7068: a is refused for 2 and 8, b builds for all three.
# C1's rules MRG-015, -016, -021 and -022 have to do what foldneg.py does here on the machine code in front of the scheduler.
H=$(cd "$(dirname "$0")" && pwd); W=$OUT/lgamma; mkdir -p "$W"
[ -d "$W/sfpi" ] || checks/cc/setup "$W/sfpi" /opt/tenstorrent/sfpi "$LLVM_BUILD/bin/clang++" test || exit 1
eval "$(cat "$W/sfpi/cc.conf")"
M=/opt/venv/lib/python3.10/site-packages/ttnn/tt_metal; L=$M/tt-llk; K=$M/hw/ckernels/blackhole/metal/llk_api
for n in 1 2 8; do
  "$LLVM_BUILD/bin/clang++" $TEST_ARGS -mcpu=tt-bh-tensix -std=c++17 -ftt-nttp -ftt-constinit -ftt-consteval -fno-exceptions -fno-rtti -w -I"$W/sfpi/include" \
    -I$L/tt_llk_blackhole/common/inc -I$L/tt_llk_blackhole -I$L/tt_llk_blackhole/llk_lib -I$L/tt_llk_blackhole/common/inc/sfpu -I$L/common -I$L/tools/include \
    -I$M/hw/inc -I$M/hw/inc/internal/tt-1xx/blackhole -I$M/hw/inc/internal/tt-1xx -I$K/llk_sfpu -I$K -DTENSIX_FIRMWARE -DENV_LLK_INFRA -DKERNEL_BUILD \
    -DARCH_BLACKHOLE -DCOMPILE_FOR_TRISC=1 -DLLK_TRISC_MATH -DTT_METAL_TTSIM -DDISABLE_SFPLOADMACRO -include checks/v3/driver/program.h \
    -O3 -ffast-math -fno-finite-math-only -fsigned-zeros -fno-associative-math $TEST_LAST_ARGS -DN=$n -S -emit-llvm -o "$W/$n.ll" "$H/lgamma.cc" || exit 1
  LLC="$LLVM_BUILD/bin/llc -O3 -mcpu=tt-bh-tensix"
  $LLC "$W/$n.ll" -stop-before=machine-scheduler -o "$W/$n.a.mir"; python3 "$H/foldneg.py" "$W/$n.a.mir" "$W/$n.b.mir"
  for v in a b; do $LLC -start-before=machine-scheduler "$W/$n.$v.mir" -o "$W/$n.$v.s" 2> "$W/$n.$v.err" && echo "N=$n $v builds" || echo "N=$n $v refused: $(grep -c 'more vector' "$W/$n.$v.err")"; done
done
