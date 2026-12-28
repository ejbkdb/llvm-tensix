#!/usr/bin/env python3
"""GCC reads a programmable constant after the program has changed it (FND-042). Is the result wrong on the card too?

  constant_late.py [--card] [--seed n]      seconds. On the card: checks/hw/card run --name constant-late --kind v3 -- checks/hw/constant_late.py --card

Runs the integrator's program docs/repro/gcc-faults/constant-read-late, built by GCC. Passes if dst_reg[33], the constant after the change, is right, and
dst_reg[32], the value read before the change, is in every lane the value after it.
What a pass proves: the fault is in the instructions that GCC chose, and shows on this target. What it does not prove: that a kernel in use has it.
"""
import argparse, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../..')
FOLDER = f'{ROOT}/docs/repro/gcc-faults/constant-read-late'
sys.path[:0] = [FOLDER, HERE, f'{ROOT}/tools/trace']
import evidence, expect, results

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--card', action='store_true')
ap.add_argument('--seed', type=int, default=1)
a = ap.parse_args()
target = 'card' if a.card else 'simulator'
evidence.start('constant_late', target=target)
W = tempfile.mkdtemp(prefix='constant-', dir=os.environ['OUT'])
got, missing = results.run(FOLDER, target, W, a.seed)
if missing:
    sys.exit(f'no result: {missing}')
g, x, obj = got['save_and_change', 'ref']
want = expect.EXPECT['save_and_change'](x)
counts = {'lanes': 64, 'old_value_wrong': int((g[32] != want[32]).sum()), 'old_value_is_the_new_one': int((g[32] == want[33]).sum()), 'new_value_wrong': int((g[33] != want[33]).sum())}
fail = []
if counts['new_value_wrong']:
    fail.append('the constant after the change is wrong')
if (want[32] == want[33]).any():
    fail.append('the two values are equal in some lane, which then shows nothing')
if counts['old_value_is_the_new_one'] != 32:
    fail.append(f'the value read before the change: {counts["old_value_wrong"]} lanes wrong, {counts["old_value_is_the_new_one"]} hold the new value')
for f in fail:
    print('FAIL', f)
print(f'Constant read late {"FAIL" if fail else "PASS"}: {counts}, {target}')
evidence.write('constant_late', target=target, seed=a.seed, counts=counts, failures=fail, compilers={'reference': ('/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++', [obj])})
shutil.rmtree(W)
sys.exit(bool(fail))
