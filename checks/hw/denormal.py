#!/usr/bin/env python3
"""Does SFPSTORE as F32 turn a denormal into a zero with its sign, and does GCC go on with the denormal? (FND-041)

  denormal.py [--card] [--seed n]      seconds. On the card: checks/hw/card run --name denormal --kind v3 -- checks/hw/denormal.py --card

Runs the integrator's four programs in docs/repro/gcc-faults/denormal-reuse, each built by GCC twice: as usual, and with
-fdisable-tree-rvtt_schedule, the pass that reuses the stored register. Passes if every program without the pass gives what expect.py says the
chip does, and with the pass exactly the lanes with a denormal are wrong after an F32 store, and none after a U32 store.
What a pass proves: on this target the store itself changes denormals (the programs without the pass read back what is in Dst), and GCC does not.
What it does not prove: that any kernel in use has such a store and load.
"""
import argparse, os, shutil, sys, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../..')
FOLDER = f'{ROOT}/docs/repro/gcc-faults/denormal-reuse'
sys.path[:0] = [FOLDER, HERE, f'{ROOT}/tools/trace']
import evidence, expect, results

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--card', action='store_true')
ap.add_argument('--seed', type=int, default=1)
a = ap.parse_args()
target = 'card' if a.card else 'simulator'
evidence.start('denormal_store', target=target)
W = tempfile.mkdtemp(prefix='denormal-', dir=os.environ['OUT'])
got, missing = results.run(FOLDER, target, W, a.seed, args=['--test-args=-fdisable-tree-rvtt_schedule'])
if missing:
    sys.exit(f'no result: {missing}')
fail, counts = [], {'words': 0, 'denormals': 0, 'wrong_with_the_pass': 0, 'wrong_without_it': 0}
for name, f in expect.EXPECT.items():
    x = got[name, 'ref'][1]
    want, v = f(x)[63], x[11]
    denormal = ((v & 0x7f800000) == 0) & ((v & 0x7fffff) != 0)
    default, off = got[name, 'ref'][0][63], got[name, 'test'][0][63]
    changed = denormal & (off != v)
    print(f'{name}: {denormal.sum()} denormals, of these the load gives a zero in {(changed & (off & 0x7fffffff == 0)).sum()} and the sign is kept in '
          f'{(changed & (off >> 31 == v >> 31)).sum()}. Wrong lanes: {(default != want).sum()} with the pass, {(off != want).sum()} without it')
    if (off != want).any():
        fail.append(f'{name}: without the pass, lanes {np.flatnonzero(off != want).tolist()} give {[hex(i) for i in off[off != want]]}, expected {[hex(i) for i in want[off != want]]}')
    if ((default != want) != (denormal & name.startswith('store_f32'))).any():
        fail.append(f'{name}: with the pass, the wrong lanes are {np.flatnonzero(default != want).tolist()}, the denormals {np.flatnonzero(denormal).tolist()}')
    counts['words'] += 64
    counts['denormals'] += int(denormal.sum())
    counts['wrong_with_the_pass'] += int((default != want).sum())
    counts['wrong_without_it'] += int((off != want).sum())
for f in fail:
    print('FAIL', f)
print(f'Denormals and SFPSTORE {"FAIL" if fail else "PASS"}: {counts}, {target}')
evidence.write('denormal_store', target=target, seed=a.seed, counts=counts, failures=fail,
               compilers={s: ('/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++', [got[n, k][2] for n in expect.EXPECT]) for s, k in (('reference', 'ref'), ('test', 'test'))})
shutil.rmtree(W)
sys.exit(bool(fail))
