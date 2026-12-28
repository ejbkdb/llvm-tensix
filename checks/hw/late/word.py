#!/usr/bin/env python3
"""Did the card give the late result in one program of the generator that the judge accepted?

  word.py --name <program> --count N --seed S [--profile card] [--tree <folder>] [--card]
  --tree   the repository as it was when the run was made (git archive), for the generator changes and its names then mean other programs

The judge of checks/v3/gen accepts a result that one of GCC's merges explains (spec/merging.md), and generated.py prints nothing for it. A late write
(HAZ-007 to HAZ-009) can look like such a merge: behind a multiplication by one the two differ in the lanes with NaN or a subnormal only. This
runs the whole list again, because V3 draws the start values from it, and compares each word of the program with the mask model as it is and with
late.py. It passes if the card gave the late result in every word. On the simulator, which has no late write, it must fail.
Covers: HAZ-007 HAZ-008 HAZ-009
"""
import argparse, itertools, os, subprocess, sys, types
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--name', required=True)
ap.add_argument('--count', type=int, required=True)
ap.add_argument('--seed', type=int, required=True)
ap.add_argument('--profile', default='card')
ap.add_argument('--tree', default=os.path.abspath(f'{HERE}/../../..'))
ap.add_argument('--card', action='store_true')
a = ap.parse_args()
sys.path[:0] = [HERE, f'{a.tree}/checks/v3/gen', f'{a.tree}/checks/masks', f'{a.tree}/tools/trace']
import batch, evidence, gen, late, model
if a.card:
    batch.subprocess = types.SimpleNamespace(run=lambda cmd, **kw: subprocess.run(cmd + ['--card'], **kw))
target = 'card' if a.card else 'simulator'
evidence.start('late_word', target=target)
names = list(itertools.islice(gen.names(a.profile, None, a.seed, (1, 8), 6), a.count))
with batch.Folder() as w:
    q = batch.v3([batch.make(n) for n in names], batch.Options(), w, seed=a.seed)[a.name]
    if not q.dst:
        sys.exit(f'{a.name} did not run: {q.why}')
    right, slow = (m.run(q.obj['ref'], q.wrote).dst[:64] for m in (model, late))
    got, (_, body, x) = q.dst['ref'], batch.make(a.name)
    differ = right != slow
    c = {'words_where_the_two_differ': int(differ.sum()), 'late': int((got == slow)[differ].sum()), 'right': int((got == right)[differ].sum()),
         'other_words_wrong': int((got != right)[~differ].sum())}
    print(f'the judge says {batch.judge(body, x, q, batch.Options())}')
    for v, l in zip(*differ.nonzero()):
        print(f'  dst_reg[{v}] lane {l}: right {right[v, l]:08x}, late {slow[v, l]:08x}, {target} {got[v, l]:08x}')
    ok = c['late'] == c['words_where_the_two_differ'] > 0 == c['other_words_wrong']
    print(f'Late word {"PASS: the late result" if ok else "FAIL: not the late result"}: {c}, {a.name}, {target}')
    evidence.write('late_word', target=target, seed=a.seed, counts=c, failures=[] if ok else ['not the late result'], ids=['HAZ-007', 'HAZ-008', 'HAZ-009'],
                   compilers={'reference': (batch.GXX, [q.obj['ref']])}, notes=a.name)
sys.exit(not ok)
