#!/usr/bin/env python3
"""LLVM's own waits on the card: right with them, wrong without?

  run.py --cc <clang> [--seed n] [--card]      seconds. On the card: checks/hw/card run --name own-waits --kind v3 -- checks/hw/own_waits/run.py --card --cc ...

chosen.cc and config.cc hold plain SFPI expressions, one for each row whose pair a compiler makes itself. The clang under test builds it twice, as usual and with
-mllvm -riscv-tt-insert-waits=0. What is right comes from the simulator, which does not model a missing wait (FND-005): it runs the same two objects with
the same inputs first, and both must agree there. S1's checker names the missing waits of each object.
On the card it passes if the build with waits is right in every lane, and the build without is wrong somewhere. The table says where. On the simulator it passes if both builds agree and the checker finds nothing with waits and something without.
What a pass proves: for these pairs LLVM's waits are needed on this card and are enough. What it does not prove: other pairs, other places in a program
(checks/B6 does that with S1's checker), or that a row in which nothing went wrong needs no wait.
"""
import argparse, os, re, shutil, subprocess, sys, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../../..')
sys.path[:0] = [f'{HERE}/..', f'{ROOT}/tools/trace']
import compiler, evidence, results

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--card', action='store_true')
ap.add_argument('--cc', required=True)
ap.add_argument('--seed', type=int, default=1)
a = ap.parse_args()
compiler.adopt(a.cc)
target = 'card' if a.card else 'simulator'
evidence.start('own_waits', target=target)
W = tempfile.mkdtemp(prefix='own-', dir=os.environ['OUT'])
SIDES = {'with': [], 'without': ['--test-args=-mllvm -riscv-tt-insert-waits=0']}
FILES = 'chosen', 'config'
NAMES = {f: [m[1].strip() for m in re.finditer(r'OUT\(\d+, (.*?)\);', open(f'{HERE}/{f}.cc').read())] for f in FILES}
ALL = [x for f in FILES for x in NAMES[f]]
got, objects, found = {}, {}, {}
for t in ('simulator', target):
    for side, args in SIDES.items():
        r, missing = results.run(HERE, t, W, a.seed, args=['--cc', a.cc, *args])
        if missing:
            sys.exit(f'{t}, {side}: no result: {missing}')
        got[t, side] = np.concatenate([r[f, 'test'][0][32:32 + len(NAMES[f])] for f in FILES])
        objects[t, side] = [shutil.copy(r[f, 'test'][2], f'{W}/{t}-{side}-{f}.o') for f in FILES]
for side in SIDES:
    r = subprocess.run([sys.executable, f'{ROOT}/checks/hazards/check.py', *objects[target, side]], capture_output=True, text=True)
    found[side] = [l.strip() for l in r.stdout.splitlines() if re.match(r'\s*HAZ-', l)]
    if r.returncode not in (0, 1) or bool(found[side]) != bool(r.returncode):
        sys.exit(f'the checker ended with {r.returncode}: {(r.stdout + r.stderr)[-500:]}')
    print(f'S1\'s checker, {side} LLVM\'s waits: {len(found[side])} missing' + ''.join(f'\n    {x}' for x in found[side]))
fail = []
if (got['simulator', 'with'] != got['simulator', 'without']).any():
    fail.append('the simulator gives other results for the two builds')
if found['with'] or not found['without']:
    fail.append('the checker finds a missing wait in the build with waits, or none in the build without')
want = got['simulator', 'with']
wrong = {side: (got[target, side] != want).sum(axis=1) for side in SIDES}
print(f'{target}, seed {a.seed}. Lanes of 32 that are wrong\n{"expression":34}{"with waits":>12}{"without":>10}')
for k, name in enumerate(ALL):
    print(f'{name:34}{wrong["with"][k]:12}{wrong["without"][k]:10}')
    if wrong['with'][k]:
        fail.append(f'{name}: {wrong["with"][k]} lanes wrong with LLVM\'s waits')
if a.card and not wrong['without'].any():
    fail.append('nothing went wrong without the waits, so this run shows nothing')
counts = {'expressions': len(ALL), 'wrong_with_waits': int((wrong['with'] > 0).sum()), 'wrong_without': int((wrong['without'] > 0).sum()), 'missing_waits_found_without': len(found['without'])}
for f in fail:
    print('FAIL', f)
print(f'LLVM\'s own waits {"FAIL" if fail else "PASS"}: {counts}, {target}')
evidence.write('own_waits', target=target, seed=a.seed, counts=counts, failures=fail, ids=sorted({x[:7] for x in found['without']}),
               compilers={'test': (a.cc, objects[target, 'with'] + objects[target, 'without'])})
shutil.rmtree(W)
sys.exit(bool(fail))
