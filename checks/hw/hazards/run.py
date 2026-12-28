#!/usr/bin/env python3
"""Rows of spec/hazards.md on the card: what happens without the wait, and does the wait help?

  run.py [--card]      about a second. On the card: checks/hw/card run --name hazards --kind v3 -- checks/hw/hazards/run.py --card

Each program repeats a pair of instructions 20,000 times for each distance and each state of the units before it, and counts the times that
the second instruction got the old value, or neither value. Everything runs twice, as V3 builds it twice.

What a pass proves: with the wait that the row asks for, no wrong result was seen.
What it does not prove: that the wait is unnecessary where nothing was seen without it. The table then says "not seen in N tries", for the
timings tried and one thread at work. On the simulator it only shows that the programs count correctly: it does not model hazards (FND-005).
Covers: HAZ-007 HAZ-008 HAZ-021 HAZ-030 HAZ-031 HAZ-059 HAZ-080 HAZ-081 HAZ-082 HAZ-083 HAZ-084 HAZ-085 HAZ-086 HAZ-087 HAZ-088 HAZ-100 HAZ-101 HAZ-102 HAZ-103
"""
import argparse, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../../..')
sys.path[:0] = [f'{HERE}/..', f'{ROOT}/tools/trace']
import evidence, results

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--card', action='store_true')
a = ap.parse_args()
target = 'card' if a.card else 'simulator'
TRIES = 20000 if a.card else 20
evidence.start('hazards', target=target)
W = tempfile.mkdtemp(prefix='hazards-', dir=os.environ['OUT'])
got, missing = results.run(HERE, target, W)
fail = [f'{n}, {side}: {why[:300]}' for (n, side), why in missing.items() if a.card or n not in ('haz_021', 'haz_021b', 'haz_021c', 'haz_087', 'haz_088')]  # the simulator lacks their instructions
counts = {'cases': 0, 'cases_with_the_wait': 0, 'cases_without_it_that_went_wrong': 0}


rows = set()


def case(row, text, waited, wrong, tries, more=''):
    rows.add(row)
    counts['cases'] += 1
    counts['cases_with_the_wait'] += waited
    print(f'{row}  {text:78}{"with the wait" if waited else "without":15}' +
          (f'WRONG {wrong} of {tries}{more}' if wrong else f'not seen in {tries} tries'))
    if waited and wrong:
        fail.append(f'{row}: {text}: {wrong} wrong results of {tries} with the wait')
    if wrong and not waited:
        counts['cases_without_it_that_went_wrong'] += 1


def both(n, k):
    """Vector k of a program, one count for each lane, for both builds."""
    return [got[n, s][0][32 + k] for s in ('ref', 'test') if (n, s) in got]


STATE = 'units idle', 'multiply running', 'three RDCFG running', 'multiply and three RDCFG running'
GAP = 'next instruction', '1 NOP between', '2 NOPs between', '3 NOPs between', 'STALLWAIT between'
WRITER = 'SETDMAREG', 'MULDMAREG'
for n, row, groups in (('haz_083', 'HAZ-083', [f'RDCFG, ADDDMAREG, {STATE[s]}' for s in (0, 3)]),
                       ('haz_083b', 'HAZ-083', [f'RDCFG, ADDDMAREG, {STATE[s]}' for s in (1, 2)]),
                       ('haz_084', 'HAZ-084', [f'{w}, WRCFG, {STATE[0]}' for w in WRITER]),
                       ('haz_084b', 'HAZ-084', [f'{w}, WRCFG, {STATE[1]}' for w in WRITER]),
                       ('haz_085', 'HAZ-085', [f'{w}, RDCFG, {STATE[0]}' for w in WRITER]),
                       ('haz_085b', 'HAZ-085', [f'{w}, RDCFG, {STATE[1]}' for w in WRITER])):
    for g, text in enumerate(groups):
        for d, gap in enumerate(GAP):
            old, other = (sum(int(x[0]) for x in both(n, 10 * g + 2 * d + i)) for i in (0, 1))
            case(row, f'{text}, {gap}', d == 4, old + other, len(both(n, 0)) * TRIES, f', {old} with the old value, {other} with neither')
for k in range(8 if both('haz_021', 0) else 0):
    x = both('haz_021', k)
    case('HAZ-021', f'SFPCONFIG of {"Misc" if k & 2 else "Sequence"}, SFPLOADMACRO, vector unit {"busy" if k & 4 else "idle"}', bool(k & 1),
         sum(int(v.max()) for v in x), len(x) * TRIES, f', in {max(int((v > 0).sum()) for v in x)} lanes, last value left {int(both("haz_021", 16 + k)[0][0]):#x}')
for k in range(16 if both('haz_007', 0) else 0):
    x = both('haz_007', k)
    case('HAZ-007', f'SFPMUL, SFPSETEXP after {"2 stores that push" if k > 7 else "RISC-V nops"}, second at word {(k + 1) % 8} of its line', False,
         sum(int(v.max()) for v in x), len(x) * TRIES, f', in {max(int((v > 0).sum()) for v in x)} lanes')
LIKE = ('times -1, constant by stores', 'times -1, constant by SFPLOADI', 'times 1.5, by stores', 'times 1.5, by SFPLOADI', 'times 1.5, by stores, from another register',
        'times 1.5, by stores, not negated', 'times 1.5, by stores, SFPSETEXP', 'times -1, by stores, from another register, not negated')
for k in range(8 if both('haz_007', 0) else 0):
    x = both('haz_007', 16 + k)
    case('HAZ-007' if k == 6 else 'HAZ-008', f'SFPSTOCHRND, constant, SFPMUL, {"SFPSETEXP" if k == 6 else "SFPSETMAN"}: {LIKE[k]}', False,
         sum(int(v.max()) for v in x), len(x) * TRIES, f', in {max(int((v > 0).sum()) for v in x)} lanes')
BETWEEN = ('nothing', 'SFPNOP', 'NOP', 'SETRWC', 'STALLWAIT', 'DMANOP', '100 cycles, no instruction', 'TTSYNC', '6 recorded, not executed',
           '6 recorded, then replayed', 'SFPLOADI', 'nothing, both replayed', 'NOP, all replayed',
           'REPLAY that records and executes', 'as 108 kernels like glue_rows', 'as 16 kernels like attn_sdpa', 'as attn_prefill_compute')
for k in range(2 * len(BETWEEN)):
    x = both('haz_021b', k) if k < 28 else both('haz_021c', k - 28)
    if not x:
        continue
    case('HAZ-021', f'SFPCONFIG of {"Misc" if k & 1 else "Sequence"}, SFPLOADMACRO, between: {BETWEEN[k // 2]}', k // 2 == 1,
         sum(int(v.max()) for v in x), len(x) * TRIES)
NOPS = '0 NOPs', '1 NOP', '3 NOPs', '7 NOPs', '15 NOPs', 'STALLWAIT'
IDLE = '0 RISC-V nops', '1 RISC-V nop', '3 RISC-V nops', '7 RISC-V nops', "the row's wait"
for n, row, first, gaps, text in (('haz_087', 'HAZ-086', 0, NOPS, 'REG2FLOP, RDCFG'), ('haz_087', 'HAZ-087', 6, NOPS, 'LOADIND, ADDDMAREG that reads'),
                                  ('haz_087', 'HAZ-087', 12, NOPS, 'LOADIND, SETDMAREG of the same register'), ('haz_087', 'HAZ-087', 18, NOPS, 'LOADREG, ADDDMAREG that reads'),
                                  ('haz_087', 'HAZ-087', 24, NOPS, 'ATINCGET, ADDDMAREG that reads'), ('haz_080', 'HAZ-082', 12, NOPS, 'STREAMWRCFG, RDCFG'),
                                  ('haz_080', 'HAZ-082', 18, NOPS, 'STREAMWRCFG, WRCFG of the same word'), ('haz_100', 'HAZ-100', 0, IDLE, 'RISC-V store to a register, WRCFG'),
                                  ('haz_100', 'HAZ-101', 5, IDLE, 'SETDMAREG, RISC-V store to the register'), ('haz_100', 'HAZ-101', 10, IDLE, 'LOADIND, RISC-V store to the register'),
                                  ('haz_100', 'HAZ-102', 15, IDLE, 'SETDMAREG, RISC-V load of the register'), ('haz_100', 'HAZ-102', 20, IDLE, 'WRCFG, RISC-V load of the word'),
                                  ('haz_100', 'HAZ-103', 25, IDLE, 'MOP, RISC-V store to its configuration')):
    for d, gap in enumerate(gaps if both(n, 0) and (a.card or not (n == 'haz_080' or 'LOADIND' in text)) else ()):
        x = [int(v[0]) for v in both(n, first + d)]
        old, other = sum(v & 0xffff for v in x), sum(v >> 16 for v in x)
        how = f', {old} with only new instructions, {other} with some' if row == 'HAZ-103' else f', {old} with the old value, {other} with neither'
        case(row, f'{text}, {gap} between', d == len(gaps) - 1, old + other, len(x) * TRIES, how)
for k in range(12 if both('haz_080', 0) and a.card else 8 if both('haz_080', 0) else 0):
    x = both('haz_080', k)
    case('HAZ-081' if k > 7 else 'HAZ-080', f'{("WRCFG that sets", "WRCFG that clears", "CFGSHIFTMASK that sets")[k // 4]} SFPU_Fp32_enabled, SFPLOAD in mode 0, {k % 4} NOPs between',
         k % 4 > 0, sum(int(v.max()) for v in x), len(x) * TRIES)
N = TRIES // 200 if a.card else 2
for k, w in enumerate((0, 100, 300, 600, 900, 1200, 1500, 1700, 1800, 2500)):
    x = both('haz_031', k)
    lanes = sorted({i for v in x for i in range(32) if v[i]})
    if x:
        case('HAZ-031', f'seed, {w} cycles, seed', w >= 1800, sum(int(v.max()) for v in x), len(x) * N, f', in lanes {lanes}')
N = TRIES // 100 if a.card else 2
for k, w in enumerate((200, 300, 400, 500, 600, 700, 750, 800, 900, 1200, None)):
    x = both('haz_030', k)
    if w is None:
        least, most = min(int(v[0]) for v in both('haz_030', 11)), max(int(v[0]) for v in both('haz_030', 12))
        text = f"the kernel library's init_prng_seed, {least} to {most} cycles"
    else:
        text = f'seed, {w} cycles, SFPMOV of a random number'
    lanes = sorted({i for v in x for i in range(32) if v[i]})
    case('HAZ-030', text, w is not None and w >= 800, sum(int(v.max()) for v in x), len(x) * N, f', in lanes {lanes}')
for k, gap in enumerate([f'{d} NOPs between' for d in (0, 1, 3, 7)] + ['STALLWAIT between']):
    for g, text in enumerate(('PACR, SEMPOST, RISC-V reads the packed word', 'UNPACR, SEMPOST, RISC-V writes over the input')):
        x = both('haz_059', 5 * g + k)
        if x:
            case('HAZ-059', f'{text}, {gap}', k == 4, sum(int(v.max()) for v in x), len(x) * TRIES)
for d, gap in enumerate([f'{d} NOPs between' for d in range(4)] + ['a RISC-V instruction between']):
    for at in range(4):
        x = both('haz_088', 4 * d + at)
        if x:
            old, other = [sum(int(v[0]) >> s & 0xffff for v in x) for s in (0, 16)]
            case('HAZ-088', f'SETC16 of the state at word {at} of its four, RDCFG, {gap}', d > 2, old + other, len(x) * TRIES, f', {old} from the other state, {other} with neither')
for x in fail:
    print('FAIL', x)
print(f'Hazards {"FAIL" if fail else "PASS"}: {counts}, {target}')
evidence.write('hazards', target=target, counts=counts, failures=fail, ids=sorted(rows),
               compilers={'reference': ('/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++', [x[2] for x in got.values()])})
shutil.rmtree(W)
sys.exit(bool(fail))
