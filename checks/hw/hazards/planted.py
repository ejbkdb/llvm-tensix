#!/usr/bin/env python3
"""Can the programs behind "not seen in N tries" show a wrong result at all?

  planted.py [--card]     seconds. On the card: checks/hw/card run --name planted --kind v3 -- checks/hw/hazards/planted.py --card

run.py and contention/run.py count a try as wrong if the result is not a constant that the program works out itself. Here the same programs run with
the instruction whose effect the pair is about replaced by one NOP: the SFPCONFIG of HAZ-021, the RDCFG of HAZ-083 and HAZ-085, the SETDMAREG or
MULDMAREG of HAZ-084, and also with the other threads at work, the STREAMWRCFG or the WRCFG of HAZ-082, and the RISC-V store of HAZ-100 and HAZ-101. The old
value then always stays, whatever the distance. So every case, with the wait or without it, must count every try as wrong.
A case that does not could not have shown the hazard either, and its "not seen" means nothing.
Not here, because the same code already went wrong on the card at a shorter distance: HAZ-030, 031, 080, 081, 086, 087, 102, 103, and LOADIND in HAZ-101.
What a pass proves: each of these cases sees an old value if there is one. What it does not prove: that the pair met at the critical distance.
The simulator lacks the instructions of HAZ-021 and HAZ-082.
Covers: HAZ-021 HAZ-082 HAZ-083 HAZ-084 HAZ-085 HAZ-100 HAZ-101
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
CONFIG = 'if constexpr (MISC) { TTI_SFPCONFIG(0x109, 8, 1); } else { TTI_SFPCONFIG(0, 4, 0); }'
WRITERS = 'if constexpr (W) { TTI_MULDMAREG(0, G1, G2, G3); } else { TTI_SETDMAREG(0, 0x5A5A, 0, 2 * G1); }'
BOTH_HALVES = 'TTI_SETDMAREG(0, 0x2222, 0, LO_16(G1)); TTI_SETDMAREG(0, 0x1111, 0, HI_16(G1));'
STREAM, STREAM_USE = 'TTI_STREAMWRCFG(0, STREAM_REG, CFG);\n        if constexpr (D < 5)', 'if constexpr (WRITE) { TTI_WRCFG(G1, 0, CFG); }'
# program: (the file with the text, the text, what replaces it, and so on: as many instructions as before, because some are recorded by count)
PLANT = {'hazards': {'haz_021': ('haz_021', CONFIG, 'TTI_SFPNOP;'), 'haz_021b': ('haz_021b', CONFIG, 'TTI_SFPNOP;'), 'haz_021c': ('haz_021b', CONFIG, 'TTI_SFPNOP;'),
                     'haz_083': ('haz_083', 'TTI_RDCFG(G1, CFG);', 'TTI_NOP;'), 'haz_083b': ('haz_083b', 'TTI_RDCFG(G1, CFG);', 'TTI_NOP;'),
                     'haz_084': ('haz_084', WRITERS, 'TTI_NOP;'), 'haz_084b': ('haz_084', WRITERS, 'TTI_NOP;'),
                     'haz_085': ('haz_085', 'TTI_RDCFG(G1, CFG);', 'TTI_NOP;'), 'haz_085b': ('haz_085', 'TTI_RDCFG(G1, CFG);', 'TTI_NOP;'),
                     # read: the stream's word never comes. Write: the later WRCFG never comes, which also shows that the stream's word does
                     'haz_080': ('haz_080', STREAM, 'if constexpr (WRITE) { ' + STREAM.replace('\n', ' } else { TTI_NOP; }\n', 1), STREAM_USE, 'if constexpr (WRITE) { TTI_NOP; }'),
                     'haz_100': ('haz_100', 'regfile[G1] = want;\n            idle', 'idle', 'regfile[G1] = want;\n            for (', 'for (')},
         'contention': {'con_083': ('con_083', 'TTI_RDCFG(G1, CFG);', 'TTI_NOP;'), 'con_083w': ('con_083w', 'TTI_RDCFG(G1, CFG);', 'TTI_NOP;'),
                        'con_083m': ('con_083m', 'TTI_RDCFG(G1, CFG);', 'TTI_NOP;'), 'con_084': ('con_084', BOTH_HALVES, 'TTI_NOP; TTI_NOP;'),
                        'con_085': ('con_085', 'TTI_RDCFG(G1, CFG);', 'TTI_NOP;')}}
# The result vectors that count. haz_083 to haz_085 have pairs (old, other), haz_021 one count in each lane, the others both counts in one word.
CASES = {'haz_021': range(8), 'haz_021b': range(28), 'haz_021c': range(6), 'haz_080': range(12, 24), 'haz_100': range(10)}

evidence.start('hazards_planted', target=target)
W = tempfile.mkdtemp(prefix='planted-', dir=os.environ['OUT'])
fail, counts, compiled = [], collections.Counter(cases=0, cases_that_see_every_planted_fault=0), []
for folder, programs in PLANT.items():
    # beside a link to checks/hw/programs and checks/v3, which v3.h includes by relative paths
    top = f'{W}/{folder}/checks/hw'
    os.makedirs(top)
    os.symlink(f'{ROOT}/checks/v3', f'{W}/{folder}/checks/v3')
    os.symlink(f'{ROOT}/checks/hw/programs', f'{top}/programs')
    for d in ('hazards', 'contention'):
        os.makedirs(f'{top}/{d}')
        for f in os.listdir(f'{ROOT}/checks/hw/{d}'):
            if f.endswith('.h') or d == folder and f[:-3] in {v[0] for v in programs.values()} | set(programs):
                shutil.copy(f'{ROOT}/checks/hw/{d}/{f}', f'{top}/{d}')
    for f, *edits in {v for v in programs.values()}:
        p = f'{top}/{folder}/{f}.cc'
        with open(p) as g:
            t = g.read()
        for old, new in zip(edits[::2], edits[1::2]):
            if t.count(old) != 1:
                sys.exit(f'{p}: the text to replace is there {t.count(old)} times, not once: {old}')
            t = t.replace(old, new)
        with open(p, 'w') as g:
            g.write(t)
    v3 = f'{ROOT}/checks/v3/run.py'
    if folder == 'contention':
        with open(f'{ROOT}/checks/hw/contention/run.py') as g:      # the same changed driver as there
            source = g.read()
        space = {'results': results, 'W': f'{W}/{folder}', 'HERE': f'{ROOT}/checks/hw/contention'}
        exec(source[source.index('TILE = '):source.index('got, missing')], space)
        v3 = space['v3']
    got, missing = results.run(f'{top}/{folder}', target, W, v3=v3)
    fail += [f'{n}, {side}: {why[:300]}' for (n, side), why in missing.items() if a.card or n not in ('haz_021', 'haz_021b', 'haz_021c')]
    compiled += [x[2] for x in got.values()]
    for (n, side), (out, _, _) in sorted(got.items()):
        if n == 'haz_080' and not a.card:
            continue
        if n[:7] in ('haz_083', 'haz_084', 'haz_085'):
            seen = [int(out[32 + 2 * k][0]) + int(out[33 + 2 * k][0]) for k in range(10)]
        elif n.startswith('haz_021'):
            seen = [int(out[32 + k].min()) for k in CASES[n]]        # every lane has to see it
        else:
            seen = [(int(v[0]) & 0xffff) + (int(v[0]) >> 16) for v in (out[32 + k] for k in CASES.get(n, range(32)))]
        blind = [f'{k}: {s}' for k, s in enumerate(seen) if s != TRIES]
        counts['cases'] += len(seen)
        counts['cases_that_see_every_planted_fault'] += len(seen) - len(blind)
        print(f'{n:9} build {1 + (side == "test")}: {len(seen) - len(blind)} of {len(seen)} cases count all {TRIES} tries as wrong' + (f'. Not: {", ".join(blind)}' if blind else ''))
        if blind:
            fail.append(f'{n}, build {1 + (side == "test")}: cases {", ".join(blind)} of {TRIES}')
if not counts['cases']:
    fail.append('no program ran')
for x in fail:
    print('FAIL', x)
print(f'Planted {"FAIL" if fail else "PASS"}: {dict(counts)}, {target}')
evidence.write('hazards_planted', target=target, seed=1, counts=dict(counts), failures=fail, ids=['HAZ-083', 'HAZ-084', 'HAZ-085', 'HAZ-100', 'HAZ-101'] + ['HAZ-021', 'HAZ-082'] * a.card,
               compilers={'reference': ('/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++', compiled)})
shutil.rmtree(W)
sys.exit(bool(fail))
