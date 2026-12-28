#!/usr/bin/env python3
"""Is a Tensix NOP as good a wait as an SFPNOP for HAZ-001 to HAZ-017, also behind a writer that the hardware itself holds back? And for HAZ-030?

  nop.py [--card] [--only plain,mul,swap,help,seed,held]     card: checks/hw/card run --name nop --kind nop --first 900 -- checks/hw/hazards/nop.py --card

NOP goes to no unit and delays its thread by one cycle. If the late writer in front of it waits for an earlier result, NOP could pass beside it, and the
reader would come directly behind the writer. SFPNOP would queue in the same unit. The pairs are those of pairs.py, with nothing, one NOP or one SFPNOP between:
  plain    as they are
  mul      SFPMUL directly before the writer, of a register that the writer reads, so the hardware holds the writer
  swap     SFPSWAP of two registers that the writer does not read directly before it. It takes two cycles, so the writer waits as well
  help     plain and mul while the unpack thread, or that and the pack thread, send SFPLOADI to the vector unit (nop/help.h). HAZ-016 is left out:
           its writer needs the register that the helpers write
  waits    plain and mul with instructions of other units in the place of the NOP, in forms that change nothing: INCRWC and SETRWC (matrix unit), and a STALLWAIT that
           blocks the vector unit until it is idle. Nothing, NOP and SFPNOP once more as the control. Not in the default, a run of its own
Each runs 2,000 times pushed and 2,000 times from the replay buffer, in 32 lanes, on two builds. held: how many cycles the writer waits, measured. seed: HAZ-030
with 320 to 832 NOPs, the vector unit idle, or SFPNOPs.
What a pass proves: with SFPNOP no wrong lane, and without a wait each pair of plain wrong somewhere, so the programs can see the fault. Whether NOP suffices is
the question, not a condition: `with NOP` says it.
What it does not prove: on the simulator nothing about hazards (FND-005).
Covers: HAZ-001 HAZ-002 HAZ-003 HAZ-004 HAZ-005 HAZ-006 HAZ-007 HAZ-008 HAZ-009 HAZ-010 HAZ-011 HAZ-012 HAZ-013 HAZ-014 HAZ-015 HAZ-016 HAZ-017 HAZ-030
"""
import argparse, collections, os, re, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../../..')
sys.path[:0] = [HERE, f'{HERE}/..', f'{ROOT}/tools/trace']
import evidence, pairs, results
from pairs import w

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--card', action='store_true')
ap.add_argument('--only', default='plain,mul,swap,help,seed,held')
a = ap.parse_args()
only = a.only.split(',')
target = 'card' if a.card else 'simulator'
evidence.start('hazards_nop', target=target)
W = tempfile.mkdtemp(prefix='nop-', dir=os.environ['OUT'])
P = [p for p in pairs.P if 'HAZ-001' <= p['row'] <= 'HAZ-017' and [g[0] for g in p['gaps']] == ['nothing', 'SFPNOP', 'NOP']]
assert len(P) == 30


def reads(p):
    """A register that the writer reads: L1 for the two that add to their own register, L3 for the tables and for the MAD that makes L7, otherwise L2."""
    name = p['name'].split(',')[0].split(' ')[0]
    return 1 if name in ('SFPADDI', 'SFPMULI') else 3 if name.startswith('SFPLUT') or p['row'] == 'HAZ-016' else 2


def mul(p):      # times 1.0 where the value has to stay (HAZ-016 makes the register's number from it), otherwise the square
    r = reads(p)
    return w('SFPMUL', vd=r, va=r, vb=10 if p['row'] == 'HAZ-016' else r, vc=9)


def swap(p):
    x, y = (6, 7) if p['row'] == 'HAZ-006' else (0, 1) if p['row'] in ('HAZ-016', 'HAZ-017') else (0, 7)
    return w('SFPSWAP', vd=x, vc=y, mod1=0)


KINDS = {'plain': [], 'mul': mul, 'swap': swap}
CONTROL = [(g, x) for g, x in P[0]['gaps']]
# 32 result vectors have room for five waits, pushed and replayed, so there are two programs for each pair, A and B
WAITS = {'A': CONTROL + [('INCRWC', [w('INCRWC')]), ('SETRWC', [w('SETRWC')])],
         'B': CONTROL + [('STALLWAIT', [w('STALLWAIT', stall_res=0x100, wait_res=0x800)])]}      # STALL_SFPU and WAIT_SFPU of ckernel_instr_params.h
kind_of = lambda name: name.split('_')[0].rstrip('AB')
quiet, busy, table = {}, {}, {}
for i, p in enumerate(P):
    for kind, make in KINDS.items():
        q = {**p, 'first': ([make(p)] if make else []) + p['first']}
        if 'waits' in only and kind != 'swap':
            quiet.update({f'{kind}{s}_{i:02}': ({**q, 'gaps': gaps}, 0) for s, gaps in WAITS.items()})
        if kind in only:
            quiet[f'{kind}_{i:02}'] = q, 0
        if 'help' in only and kind != 'swap' and p['row'] != 'HAZ-016':
            for n in (1, 2):
                busy[f'{kind}{n}_{i:02}'] = q, n


def write(folder, programs):
    os.makedirs(folder)
    for name, (q, n) in programs.items():
        t = pairs.program(q, HERE)
        if n:
            assert t.count('void program() {\n') == 1 and t.endswith('}\n')
            t = f'#include "{HERE}/nop/help.h"\n' + t.replace('void program() {\n', f'void program() {{\n    helpers({n + 1});\n')[:-2] + '    helpers(0xff); helpers(0);\n}\n'
        with open(f'{folder}/{name}.cc', 'w') as f:
            f.write(t)


write(f'{W}/quiet', quiet)
for x in ('seed', 'held'):
    if x in only:
        with open(f'{HERE}/nop/{x}.cc') as f, open(f'{W}/quiet/{x}.cc', 'w') as g:
            g.write(f.read().replace('"../v3.h"', f'"{HERE}/v3.h"'))
got, missing = results.run(f'{W}/quiet', target, W) if os.listdir(f'{W}/quiet') else ({}, {})
if busy:
    write(f'{W}/busy', busy)
    TILE = '                L1_ADDRESS(V3_IN + t * TILE_BYTES), RAW, RAW);\n        }\n'
    WAIT = '        _llk_packer_wait_for_math_done_();\n'
    v3 = results.mirror(f'{W}/mirror', {
        '#include "layout.h"\n': f'#include "layout.h"\n#include "{HERE}/nop/help.h"\n', TILE: TILE + '        HELP_HERE();\n',
        WAIT: '        HELP_HERE();\n' + WAIT, '    std::uint32_t p;\n': '    std::uint32_t p;\n    store_blocking(word(HELP_MODE), 0);\n'})
    more = results.run(f'{W}/busy', target, W, v3=v3)
    got.update(more[0])
    missing.update(more[1])
lacks = 'UnsupportedFunctionality|UntestedFunctionality|NonContractualBehavior|UndefinedBehavior'      # the simulator, as in vector.py
fail = [f'{n}, {s}: {why[:300]}' for (n, s), why in missing.items() if a.card or not re.search(lacks, why)]
print(f'{len({n for n, s in missing})} programs not run')
programs = {**quiet, **busy}
total = collections.defaultdict(lambda: [0, 0, 0, 0])      # pairs tried, pairs that went wrong, wrong lanes, lanes
for i, p in enumerate(P):
    print(f'{p["row"]}  {p["name"]}')
    for name in [n for n in programs if n.endswith(f'_{i:02}')]:
        if (name, 'ref') not in got:
            continue
        for how in ('pushed', 'replayed'):
            cells = []
            for k, (h, gap, _) in enumerate(pairs.cases(programs[name][0])):
                if h != how:
                    continue
                wrong, old, can = (sum(int(got[name, s][0][32 + 3 * k + j].sum()) for s in ('ref', 'test')) for j in range(3))
                lanes = 2 * (2000 if a.card else 2) * 32 * len(p['results'])
                x = total[kind_of(name), how, gap]
                for j, v in enumerate((1, wrong > 0, wrong, lanes)):
                    x[j] += v
                cells.append(f'{gap}: {wrong}')
                if gap == 'SFPNOP' and wrong:
                    fail.append(f'{p["row"]}: {p["name"]}, {name[:-3]}, {how}: {wrong} lanes wrong with SFPNOP')
                if gap == 'nothing' and not wrong and a.card and kind_of(name) == 'plain':
                    fail.append(f'{p["row"]}: {p["name"]}, {how}: never wrong without a wait, so it shows nothing')
                if not can:
                    fail.append(f'{p["row"]}: {p["name"]}, {name[:-3]}: no lane can show a difference')
            print(f'    {name[:-3]:7}{how:9} wrong lanes of {lanes}: ' + ', '.join(cells))
GAPS = ['nothing', 'NOP', 'SFPNOP'] + ['INCRWC', 'SETRWC', 'STALLWAIT'] * ('waits' in only)
print(f'\n{"writer":26}{"issued":10}' + ''.join(f'{g:>26}' for g in GAPS) + '     (pairs with a wrong lane, wrong lanes)')
NAMES = {'plain': 'plain', 'mul': 'held by SFPMUL', 'swap': 'held by SFPSWAP', 'plain1': 'plain, one helper', 'plain2': 'plain, two helpers', 'mul1': 'SFPMUL, one helper', 'mul2': 'SFPMUL, two helpers'}
for kind, text in NAMES.items():
    for how in ('pushed', 'replayed'):
        if (kind, how, 'NOP') in total:
            print(f'{text:26}{how:10}' + ''.join(f'{f"{x[1]} of {x[0]}, {100 * x[2] / x[3]:.1f} %":>26}' for x in (total[kind, how, g] for g in GAPS)))
counts = {f'{k}_{h}_{g}_pairs_wrong': v[1] for (k, h, g), v in total.items()}
if ('held', 'ref') in got:
    for s in ('ref', 'test'):
        t = [int(got['held', s][0][32 + k][0]) for k in range(6)]
        print('cycles for 3,200 instructions: ' + ', '.join(f'{n} {v}' for n, v in zip(('SFPMOVs', 'SFPMUL and SFPMAD of others', 'SFPMUL and SFPMAD of its result', 'SFPSWAP and SFPMAD', 'SFPMOV and SFPMAD', 'SFPMUL, held SFPMAD, NOP, SFPMOV'), t)))
    counts.update(zip(('cycles_free', 'cycles_mul_free', 'cycles_mul_held', 'cycles_swap', 'cycles_mov_mad', 'cycles_mul_held_nop'), t))
    if a.card and not (t[2] > t[1] + 1000 and t[3] > t[4] + 1000):
        fail.append(f'the writer is not held by a cycle each time: {t}')
if ('seed', 'ref') in got:
    for j, what in enumerate(('NOP', 'SFPNOP')):
        cells = []
        for w_, n in enumerate((320, 480, 608, 704, 736, 768, 800, 832)):
            v = sum(got['seed', s][0][32 + 2 * w_ + j].astype(int) for s in ('ref', 'test'))
            cells.append(f'{n}: {int((v > 0).sum())}')
            counts[f'seed_lanes_wrong_after_{n}_{what}'] = int((v > 0).sum())
            if n >= 800 and v.sum() and what == 'SFPNOP':
                fail.append(f'HAZ-030: {int((v > 0).sum())} lanes without the seed after {n} SFPNOP')
        print(f'HAZ-030, lanes of 32 that lacked the seed at least once in 200 tries, after so many {what}: {", ".join(cells)}. 800 took {int(got["seed", "ref"][0][52 + j][0])} cycles')
for x in fail[:40]:
    print('FAIL', x)
print(f'NOP as the wait {"FAIL" if fail else "PASS"}: with NOP {sum(v[1] for (k, h, g), v in total.items() if g == "NOP")} of {sum(v[0] for (k, h, g), v in total.items() if g == "NOP")} cases wrong, {target}')
evidence.write('hazards_nop', target=target, seed=1, counts=counts, failures=fail, ids=sorted({p['row'] for p in P} | ({'HAZ-030'} if 'seed' in only else set())),
               compilers={'reference': ('/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++', [x[2] for x in got.values()])})
shutil.rmtree(W)
sys.exit(bool(fail))
