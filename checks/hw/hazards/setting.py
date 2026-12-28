#!/usr/bin/env python3
"""HAZ-021 as binary_max_min_init has it: are SETC16 and a STALLWAIT for the matrix unit enough between SFPCONFIG and SFPLOADMACRO, also if the SFPCONFIG is held back?

  setting.py       only on the card: checks/hw/card run --name setting --kind nop --first 300 -- checks/hw/hazards/setting.py

The programs are haz_021d.cc, which says what each case is. The simulator has no SFPLOADMACRO.
PASS means that the test can see the fault and nothing else is wrong with it: with nothing between, every hold and way is wrong, and with SFPNOP or a STALLWAIT for the vector unit none is.
What the kernels' own two instructions do is the question and not a condition. The answer is in the table, `SETC16, STALLWAIT`, and in the count kernel_sequence_wrong. If that is 0, the
evidence's notes name the pair and what has to stand between, for the rule `measured` in ../gate_compare.py.
What it does not prove: a 0 says "not seen in these tries", on one chip. In the kernels nothing holds the SFPCONFIG: SFPLOADI and SFPCONFIG stand in front of it.
Covers: HAZ-021
"""
import os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../../..')
sys.path[:0] = [f'{HERE}/..', f'{ROOT}/tools/trace']
import evidence, results
if sys.argv[1:]:
    sys.exit(__doc__)
WAYS = 'pushed', 'replayed', 'held queue'
HOLDS = 'nothing holds it', 'SFPSWAP', 'SFPMUL, SFPSWAP', 'SFPMUL into L0'
BETWEEN = 'nothing', 'NOP', 'SETC16, STALLWAIT', 'SFPNOP', 'STALLWAIT vector unit', 'SETC16', 'STALLWAIT'
evidence.start('hazards_setting', target='card')
W = tempfile.mkdtemp(prefix='setting-', dir=os.environ['OUT'])
os.mkdir(f'{W}/p')
for i in range(3):
    with open(f'{HERE}/haz_021d.cc') as f, open(f'{W}/p/way{i}.cc', 'w') as g:
        g.write(f'#define WAY {i}\n' + f.read().replace('"v3.h"', f'"{HERE}/v3.h"'))
got, missing = results.run(f'{W}/p', 'card', W)
fail, tries = [f'{n}, {s}: {why[:300]}' for (n, s), why in missing.items()], 2 * 20000 * 32
counts = {'cases': 0, 'lanes_for_each_case': tries, 'kernel_sequence_wrong': 0, 'controls_that_misbehave': 0}
print(f'Wrong lanes of {tries}\n{"":38}' + ''.join(f'{b:>24}' for b in BETWEEN))
for i, way in enumerate(WAYS):
    if any((f'way{i}', s) not in got for s in ('ref', 'test')):
        continue
    for h, hold in enumerate(HOLDS):
        n = [sum(int(got[f'way{i}', s][0][32 + 7 * h + b].sum()) for s in ('ref', 'test')) for b in range(7)]
        counts['cases'] += 7
        counts['kernel_sequence_wrong'] += n[2] > 0
        bad = [f'{BETWEEN[b]}: {n[b]}' for b in (0, 3, 4) if (n[b] == 0) == (b == 0)]
        counts['controls_that_misbehave'] += len(bad)
        fail += [f'control, {way}, {hold}, {x}' for x in bad]
        print(f'{way + ", " + hold:38}' + ''.join(f'{x:24}' for x in n))
for f in fail:
    print('FAIL', f)
print(f'Setting {"FAIL" if fail else "PASS"}: {counts}')
evidence.write('hazards_setting', target='card', counts=counts, failures=fail, ids=['HAZ-021'], seed=1, notes='' if fail or counts['kernel_sequence_wrong'] else 'never wrong: HAZ-021 0x91033081 0x9300e000 if SETC16 and 0xa2800010 stand between',
               compilers={'reference': ('/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++', [x[2] for x in got.values()])})
shutil.rmtree(W)
sys.exit(bool(fail))
