#!/usr/bin/env bash
# FND-038: GCC 7.94.0 leaves out the wait of HAZ-007, HAZ-008 and HAZ-009. Compiles late.cc, shows its vector instructions and what S1's
# checker says. Expected: three certain findings, in p1, p2 and p3, and none in ok1. Nothing is run; the wrong results need the card.
#   ./dev.sh S1 bash -c 'bash docs/repro/gcc-faults/late-wait/run.sh $PWD'
cd /tmp; B=/opt/tenstorrent/sfpi; T=/opt/venv/lib/python3.10/site-packages/ttnn/tt_metal; S=$1/docs/repro/gcc-faults/late-wait; O=${OUT:-/tmp}
$B/compiler/bin/riscv-tt-elf-g++ -O2 -std=c++17 -mcpu=tt-bh-tensix -w -ffast-math -fno-exceptions -fno-rtti -DTENSIX_FIRMWARE -DARCH_BLACKHOLE -DCOMPILE_FOR_TRISC=1 -DLLK_TRISC_MATH -DENV_LLK_INFRA -DKERNEL_BUILD -I$B/include -I$T/tt-llk/tt_llk_blackhole/common/inc -I$T/tt-llk/tt_llk_blackhole/llk_lib -I$T/tt-llk/common -I$T/hw/inc -I$T/hw/inc/internal/tt-1xx/blackhole -I$T/hostdevcommon/api -c $S/late.cc -o $O/late.o 2>&1 | grep error | head -5
$B/compiler/bin/riscv-tt-elf-objdump -d $O/late.o | grep -iE '^[0-9a-f]+ <|sfp' | cut -c1-90
python3 $1/checks/hazards/check.py --certain $O/late.o
