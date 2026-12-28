#!/usr/bin/env python3
"""GCC's silent faults, on the simulator and on the card with the same programs and input. Are the same lanes wrong?

  run.py [--seed n] [--no-card]      one seed, a few seconds. On the card: checks/hw/card run --name faults -- checks/hw/faults/run.py --seed 1

The programs are S2's and the integrator's, unchanged. Each run is check V3:
  7.94.0   GCC against GCC without the two passes at fault (replay, rvtt_schedule), both against expect.py, which says what the source
           means. and_or_plain is the same condition written so that GCC gets it right.
  7.67.0   the four programs of checks/S2/sim/sfpi-7.67, SFPI 7.67.0 against 7.94.0.
For each program and compiler it prints the number of wrong lanes on both targets, and whether all 64 result vectors are the same words.

What a pass proves: for these programs and this input, the card leaves the same bits as the simulator, and every fault named in FAULTY
shows on the card. A fault is a fault of the compiler here, so a pass means that GCC is wrong in the way that spec/ says.
What it does not prove: anything about other inputs or programs, or that a kernel in use meets one of these faults.
Covers: MSK-034 MSK-062 PAS-schedule_3 PAS-replay_7 PAS-sfpi767 PAS-sfpi767_5 PAS-sfpi767_6 PAS-sfpi767_7
"""
import argparse, collections, importlib.util, os, shutil, sys, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../../..')
sys.path[:0] = [f'{HERE}/..', f'{ROOT}/tools/trace']
import evidence, results

NEW = ['docs/repro/gcc-faults/and_or_fault', 'docs/repro/gcc-faults/and_or_plain', 'checks/S2/sim/call_in_if',
       'checks/S2/sim/bugs/stale_load', 'checks/S2/sim/bugs/replay_slots']
OLD = [f'checks/S2/sim/sfpi-7.67/{n}' for n in ('float_special', 'neg_neg_mad', 'run_time_exp', 'transpose')]
# Program and side (ref: GCC as it is, test: the compiler named above) that spec/ says is wrong, or differs.
FAULTY = {('and_or_fault', 'ref'): 'MSK-034', ('and_or_fault', 'test'): 'MSK-034', ('call_in_if', 'ref'): 'MSK-062',
          ('call_in_if', 'test'): 'MSK-062', ('stale_load', 'ref'): 'PAS-schedule_3', ('replay_slots', 'ref'): 'PAS-replay_7',
          ('float_special', 'test'): 'PAS-sfpi767', ('run_time_exp', 'test'): 'PAS-sfpi767_5', ('neg_neg_mad', 'test'): 'PAS-sfpi767_6',
          ('transpose', 'test'): 'PAS-sfpi767_7'}

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--seed', type=int, default=1)
ap.add_argument('--no-card', action='store_true')
a = ap.parse_args()
targets = ['simulator'] + ([] if a.no_card else ['card'])
evidence.start('gcc_faults', target=targets[-1])
spec = importlib.util.spec_from_file_location('expect', f'{HERE}/expect.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
OUT = os.environ['OUT']
fail, got, given, built = [], {}, {}, collections.defaultdict(list)
W = tempfile.mkdtemp(prefix='faults-', dir=OUT)


def run(target, group, programs, *args):
    d = f'{W}/{group}'
    os.makedirs(d, exist_ok=True)
    for p in programs:
        shutil.copy(f'{ROOT}/{p}.cc', d)
    shutil.copy(f'{ROOT}/checks/S2/sim/v3.h', d)
    print(f'--- {target}, {group}', flush=True)
    r, missing = results.run(d, target, W, a.seed, args)
    for (n, side), (out, given[n], o) in r.items():
        got[target, n, side] = out
        built['sfpi767' if group == '7.67.0' and side == 'test' else 'reference'].append(o)
    fail.extend(f'{target}: {n}, {side}: no result: {why[:300]}' for (n, side), why in missing.items())


for t in targets:
    run(t, '7.94.0', NEW, '--test-args=-mno-tt-tensix-optimize-replay -fdisable-tree-rvtt_schedule')
    run(t, '7.67.0', OLD, '--cc', f'{ROOT}/checks/S2/gxx-7.67')

print(f'\nseed {a.seed}. Wrong lanes: for 7.94.0 against the meaning of the source, for 7.67.0 against 7.94.0')
print(f'{"program":15}{"compiler":26}' + ''.join(f'{t:>11}' for t in targets) + '  all 64 vectors')
counts = collections.Counter()
for n in [os.path.basename(p) for p in NEW + OLD]:
    for side in ('ref', 'test'):
        if any((t, n, side) not in got for t in targets):
            continue
        old = n not in mod.EXPECT
        who = ('7.67.0' if old else '7.94.0, two passes off') if side == 'test' else '7.94.0'
        wrong = []
        for t in targets:
            g = got[t, n, side]
            want = mod.EXPECT[n](given[n]) if not old else {k: got[t, n, 'ref'][k] for k in range(64)}
            wrong.append({(k, int(i)) for k, w in want.items() for i in np.flatnonzero(np.asarray(w, np.uint32) != g[k])})
        same = (got['simulator', n, side] == got[targets[-1], n, side]).all()
        print(f'{n:15}{who:26}' + ''.join(f'{len(w):11}' for w in wrong) + ('' if a.no_card else '  same' if same else '  DIFFERENT'))
        faulty = FAULTY.get((n, side))
        if faulty:
            print(f'{"":15}{faulty}, first wrong: ' + ', '.join(f'dst_reg[{k}] lane {i}' for k, i in sorted(wrong[-1])[:6]))
        counts['runs'] += 1
        counts['same_as_simulator'] += int(same)
        counts['faults_shown'] += bool(faulty and wrong[-1])
        if not same:
            d = np.argwhere(got['simulator', n, side] != got['card', n, side])
            k, i = d[0]
            fail.append(f'{n}, {who}: {len(d)} lanes differ between simulator and card, first dst_reg[{k}] lane {i}: '
                        f'{got["simulator", n, side][k, i]:08x}, card {got["card", n, side][k, i]:08x}')
        for t, w in zip(targets, wrong):
            if bool(faulty) != bool(w):
                fail.append(f'{n}, {who}, {t}: {len(w)} wrong lanes, but spec/ says ' + (f'it is faulty ({faulty})' if faulty else 'it is right'))
for x in fail:
    print('FAIL', x)
print(f'GCC faults {"FAIL" if fail else "PASS"}: {dict(counts)}')
evidence.write('gcc_faults', target=targets[-1], seed=a.seed, counts=dict(counts), failures=fail, ids=sorted(set(FAULTY.values())),
               compilers={'reference': ('/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++', built['reference']),
                          'sfpi767': (f'{ROOT}/checks/S2/gxx-7.67', built['sfpi767'])})
shutil.rmtree(W)
sys.exit(bool(fail))
