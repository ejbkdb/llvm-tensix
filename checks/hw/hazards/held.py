#!/usr/bin/env python3
"""Two guesses of B6 about instructions that the hardware holds back, on the card.

  held.py [--card]      card: checks/hw/card run --name held --kind nop --first 900 -- checks/hw/hazards/held.py --card

A  A store that is held without any late result: SFPSWAP or SFPSHFT2 of other registers takes two cycles, so an SFPSTORE directly behind it waits. Then an instruction of
   the matrix unit that accesses the same rows of Dst. HAZ-048 names only a store that waits for a late writer. Four kinds of store:
     plain    nothing in front of it. The row says nothing is wrong
     swap     behind an SFPSWAP of two other registers
     shft2    behind an SFPSHFT2 of two other registers that takes two cycles
     late     behind an SFPMAD that writes the stored register, HAZ-048 itself. The control: it must be wrong with nothing between
     both     behind that SFPMAD and then the SFPSWAP. Is the store held for longer, so that one instruction between is too few?
   with nothing, NOP, two NOPs, SFPNOP, or STALLWAIT B6, C11 between, pushed and from the replay buffer, 2,000 tries in 32 lanes, two builds.
B  A write of the configuration that is held (nop/config.cc): WRCFG or CFGSHIFTMASK behind another configuration instruction, then nothing, NOP, SFPNOP or STALLWAIT B8, C12,
   then the reader. HAZ-080 and HAZ-081 ask for one NOP. The cycles say whether the write was held at all: 1,600 times both take 3,200 cycles if nothing waits.
PASS means that the controls behave: `late` is wrong with nothing and never with SFPNOP or STALLWAIT, and nothing is ever wrong with a STALLWAIT. The answers are in the table.
What it does not prove: on the simulator nothing about hazards (FND-005). A 0 says "not seen in 2,000 tries".
Covers: HAZ-048 HAZ-080 HAZ-081
"""
import argparse, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../../..')
sys.path[:0] = [HERE, f'{HERE}/..', f'{ROOT}/tools/trace']
import evidence, pairs, results
from pairs import w, st, ld, a2d, b2d, d2b, a2d_from, BANKS, END, WAIT, T_, U, FAR, NOP, SFPNOP, MAD

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--card', action='store_true')
a = ap.parse_args()
target = 'card' if a.card else 'simulator'
evidence.start('hazards_held', target=target)
W = tempfile.mkdtemp(prefix='held-', dir=os.environ['OUT'])
HOLD = {'plain': [], 'swap': [w('SFPSWAP', vd=0, vc=3, mod1=0)], 'shft2': [w('SFPSHFT2', vd=0, vc=3, mod1=3)], 'late': [MAD], 'both': [MAD, w('SFPSWAP', vd=0, vc=3, mod1=0)]}
GAPS = [('nothing', []), ('NOP', [NOP]), ('2 NOP', [NOP] * 2), ('SFPNOP', [SFPNOP]), ('STALLWAIT', [WAIT(6, 11)])]
USE = {'MOVA2D to its rows': (a2d(T_), END + [ld(5, T_)], 'second'),
       'MOVD2B of its rows': (d2b(T_, 8), [WAIT(6, 4), b2d(U, 8)] + END + [ld(5, U)], 'first'),
       'MOVD2A of its rows': (w('MOVD2A', src=8, addr_mode=FAR, instr_mod=2, dst=T_), [WAIT(6, 4), a2d_from(8)] + END + [ld(5, U)], 'first'),
       'MVMUL that adds to its rows': (w('MVMUL', addr_mode=FAR, dst=T_), END + [ld(5, T_)], 'first')}
P, n0 = {}, len(pairs.P)
for kind, h in HOLD.items():
    for i, (use, (x, after, drop)) in enumerate(USE.items()):
        pairs.pair('HAZ-048', f'{kind}: SFPSTORE, {use}', h + [st(1, T_)], x, [5], before=BANKS + [SFPNOP] * 2, after=after, gaps=GAPS, drop=drop)
        P[f'{kind}_{i}'] = pairs.P.pop()
assert len(pairs.P) == n0
WHAT = ['WRCFG that sets the bit', 'WRCFG that clears it', 'CFGSHIFTMASK that sets it']
os.makedirs(f'{W}/p')
for name, p in P.items():
    with open(f'{W}/p/{name}.cc', 'w') as f:
        f.write(pairs.program(p, HERE))
CONFIG_GAPS = ['nothing', 'NOP', 'SFPNOP', 'STALLWAIT']         # in config.cc
for i in range(3 if a.card else 2):
    with open(f'{HERE}/nop/config.cc') as f, open(f'{W}/p/config_{i}.cc', 'w') as g:
        g.write(f'#define WHAT {i}\n' + f.read().replace('"../v3.h"', f'"{HERE}/v3.h"'))
got, missing = results.run(f'{W}/p', target, W)
fail, counts = [f'{n}, {s}: {why[:300]}' for (n, s), why in missing.items()], {}
tries = 2 * (2000 if a.card else 2) * 32
print(f'A. Wrong lanes of {tries}\n{"":56}' + ''.join(f'{g:>12}' for g, _ in GAPS))
for name, p in P.items():
    if (name, 'ref') not in got or (name, 'test') not in got:
        continue
    kind = name.split('_')[0]
    for how in ('pushed', 'replayed'):
        cells = {}
        for k, (h, gap, _) in enumerate(pairs.cases(p)):
            if h == how:
                cells[gap], can = [sum(int(got[name, s][0][32 + 3 * k + j].sum()) for s in ('ref', 'test')) for j in (0, 2)]
                counts[f'{name}_{how}_{gap}'] = cells[gap]
                if not can:
                    fail.append(f'{p["name"]}, {how}, {gap}: no lane can show a difference')
        print(f'{p["name"]:46}{how:10}' + ''.join(f'{v:12}' for v in cells.values()))
        if a.card and kind == 'late' and not cells['nothing']:
            fail.append(f'{p["name"]}, {how}: never wrong with nothing between, so the test shows nothing')
        if cells['STALLWAIT'] or kind == 'late' and cells['SFPNOP']:
            fail.append(f'{p["name"]}, {how}: wrong with the wait')
HOLDS = ['nothing', 'WRCFG', 'CFGSHIFTMASK', 'RDCFG', 'RMWCIB', 'STREAMWRCFG'][:6 if a.card else 2]
print(f'\nB. Wrong lanes of {2 * 2000 * 32}, SFPLOAD behind the write' + f'\n{"write":28}{"in front of it":16}' + ''.join(f'{g:>12}' for g in CONFIG_GAPS) + '     cycles for 1,600 times both')
for i, what in enumerate(WHAT):
    if (f'config_{i}', 'ref') not in got or (f'config_{i}', 'test') not in got:
        continue
    r = [got[f'config_{i}', s][0] for s in ('ref', 'test')]
    for h, hold in enumerate(HOLDS):
        v = [sum(int(x[32 + 4 * h + g].sum()) for x in r) for g in range(4)]
        t = [int(x[56 + h][0]) for x in r]
        counts.update({f'config_{i}_{hold}_{g}': n for g, n in zip(CONFIG_GAPS, v)}, **{f'config_{i}_{hold}_cycles': min(t)})
        print(f'{what:28}{hold:16}' + ''.join(f'{n:12}' for n in v) + f'     {min(t)}' + (' (NOPs only)' if not h else ''))
        if v[3]:
            fail.append(f'{what} behind {hold}: wrong with STALLWAIT')
    counts[f'config_{i}_write_and_NOP_cycles'] = int(r[0][62][0])
    print(f'{"":28}{"the write and NOP":64}     {int(r[0][62][0])}')
for x in fail:
    print('FAIL', x)
print(f'Held writers {"FAIL" if fail else "PASS"}, {target}')
evidence.write('hazards_held', target=target, counts=counts, failures=fail, ids=['HAZ-048', 'HAZ-080', 'HAZ-081'],
               compilers={'reference': ('/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++', [x[2] for x in got.values()])})
shutil.rmtree(W)
sys.exit(bool(fail))
