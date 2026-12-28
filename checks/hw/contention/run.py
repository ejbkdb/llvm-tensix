#!/usr/bin/env python3
"""HAZ-083, HAZ-084 and HAZ-085 while the two other threads of the core write general registers.

  run.py [--card]     seconds. On the card: checks/hw/card run --name contention --kind v3 -- checks/hw/contention/run.py --card

The unpack and the pack thread run a loop of one kind of instruction (help.h) while the math thread repeats a pair 20,000 times for each distance
(pairs.h), pushed and from the replay buffer. Everything runs twice, as V3 builds it twice. V3 runs from a mirror folder whose driver calls the
helpers; checks/v3 itself is not changed.
What a pass proves: with the STALLWAIT of the row no wrong result was seen. The math thread waits for both helpers' answer before it starts.
What it does not prove: that a pair that was not seen to fail cannot.
Covers: HAZ-083 HAZ-084 HAZ-085
"""
import argparse, collections, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../../..')
sys.path[:0] = [f'{HERE}/..', f'{ROOT}/tools/trace']
import evidence, results

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--card', action='store_true')
a = ap.parse_args()
target = 'card' if a.card else 'simulator'
TRIES = 20000 if a.card else 20
evidence.start('contention', target=target)
W = tempfile.mkdtemp(prefix='contention-', dir=os.environ['OUT'])
TILE = '                L1_ADDRESS(V3_IN + t * TILE_BYTES), RAW, RAW);\n        }\n'
WAIT = '        _llk_packer_wait_for_math_done_();\n'
v3 = results.mirror(f'{W}/mirror', {
    '#include "layout.h"\n': f'#include "layout.h"\n#include "{HERE}/help.h"\n', TILE: TILE + '        HELP_HERE();\n',
    WAIT: '        HELP_HERE();\n' + WAIT, '    std::uint32_t p;\n': '    std::uint32_t p;\n    store_blocking(word(HELP_MODE), 0);\n'})
got, missing = results.run(HERE, target, W, v3=v3)
fail = [f'{n}, {side}: {why[:400]}' for (n, side), why in missing.items()]
PAIRS = {'con_083': 'RDCFG, ADDDMAREG', 'con_083w': 'RDCFG, WRCFG', 'con_083m': 'RDCFG, ADDDMAREG, STALLWAIT, WRCFG', 'con_084': 'SETDMAREG, WRCFG',
         'con_085': 'SETDMAREG, RDCFG'}
MODES = 'asleep', 'SETDMAREG', 'ADDDMAREG', 'MULDMAREG', 'RDCFG', 'RISC-V stores', 'all in turn'
GAPS = 'next instruction', '1 NOP', '3 NOPs', 'replayed', 'STALLWAIT'
counts = collections.Counter(cases=0, cases_with_the_wait=0, cases_without_it_that_went_wrong=0)
rows = set()
for n, text in PAIRS.items():
    for m, mode in enumerate(MODES):
        for g in range(5) if m < 6 else (0, 3):
            x = [int(got[n, s][0][32 + (5 * m + g if m < 6 else 30 + g // 3)][0]) for s in ('ref', 'test') if (n, s) in got]
            if not x:
                continue
            row, old, other = f'HAZ-{n[4:7]}', sum(v & 0xffff for v in x), sum(v >> 16 for v in x)
            rows.add(row)
            counts['cases'] += 1
            counts['cases_with_the_wait'] += g == 4
            counts['cases_without_it_that_went_wrong'] += g < 4 and old + other > 0
            print(f'{row}  {text:36} others: {mode:14} {GAPS[g]:17}' + (f'WRONG {old + other} of {len(x) * TRIES}: {old} the old value, {other} neither'
                                                                      if old + other else f'not seen in {len(x) * TRIES} tries'))
            if g == 4 and old + other:
                fail.append(f'{row}: {text}, others {mode}: wrong with the wait')
for f in fail:
    print('FAIL', f)
print(f'Contention {"FAIL" if fail else "PASS"}: {dict(counts)}, {target}')
evidence.write('contention', target=target, counts=dict(counts), failures=fail, ids=sorted(rows), seed=1,
               compilers={'reference': ('/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++', [x[2] for x in got.values()])})
shutil.rmtree(W)
sys.exit(bool(fail))
