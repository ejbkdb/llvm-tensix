#!/usr/bin/env python3
"""V3 for every builtin: the example programs of spec/builtins.yaml, built by GCC and by the compiler under test, must leave the same bits.

  builtins.py --cc <clang++> [--seed n] [--card] [anything else that run.py takes]

checks/S2/examples.py compares the text of GCC's code with the spec. That says nothing about LLVM's results: the operands of two builtins stood in the
wrong registers for days, because no program with them had run (BLT-sfpshft2_subvec_copy4, found on the card on 2026-12-28).
On the simulator a program that neither compiler's build can run there is no failure: it is counted, and its name goes to $OUT/builtins-card.txt.
--card runs only the programs of that list. GCC or LLVM refusing a program, or only one of them running, is printed for a person to read.
What a pass proves: for these programs and inputs the results are the same. What it does not prove: anything about the programs left for the card, about
other operands, or about examples that are left out because GCC refuses them, they need options, or they are functions of their own.
"""
import argparse, os, re, subprocess, sys, yaml
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--cc', required=True)
ap.add_argument('--seed', default='1')
ap.add_argument('--card', action='store_true')
a, more = ap.parse_known_args()
OUT = os.environ['OUT']
D, LIST = f'{OUT}/builtins', f'{OUT}/builtins-card.txt'
wanted = set(open(LIST).read().split()) if a.card else None
os.makedirs(D, exist_ok=True)
for f in os.listdir(D):
    os.remove(f'{D}/{f}')
names, without = [], []
for b in yaml.safe_load(open(f'{HERE}/../../spec/builtins.yaml'))['builtins']:
    n = 0
    for e in b.get('examples') or []:
        code = e['code']
        if e.get('out', 'asm') in ('err', 'as', 'warn') or e.get('flags') or re.search(r'\bvoid f\w*\s*\(', code):
            continue
        name = f'{b["id"].removeprefix("BLT-")}_{n}'
        n += 1
        outside = ''.join(f'{t} {v} = 3;\n' for t, v in re.findall(r'extern ((?:volatile )?(?:int|unsigned)) (\w+);', code))
        if wanted is None or name in wanted:
            names.append(name)
            with open(f'{D}/{name}.cc', 'w') as o:
                o.write(f'// Covers: {b["id"]}\n{outside}using namespace sfpi;\nvoid program() {{\n{code}\n}}\n')
    if not n:
        without.append(b['id'])
r = subprocess.run([f'{HERE}/run.py', D, '--cc', a.cc, '--seed', a.seed, *['--card'] * a.card, *more], capture_output=True, text=True)
folder = re.search(r'results of the failures are in (\S+)', r.stdout)
if not folder and r.returncode:
    sys.exit(r.stdout + r.stderr + 'V3 builtins FAIL: V3 did not run')
card, look, wrong = [], [], []
for l in open(f'{folder[1]}/failures.txt') if folder else ():
    l = l.strip().removeprefix('FAIL ')
    if not l:
        continue
    name, (gcc, _, ours) = re.split(r'[: ]', l)[0], l.partition('; under test:')
    if 'lanes differ' in l:
        wrong.append(l)
    elif 'ERROR: ' in gcc and 'ERROR: ' in ours:
        card.append(name)
    else:
        look.append(l)
        card.append(name)
if not a.card:
    with open(LIST, 'w') as o:
        o.write('\n'.join(sorted(card)) + '\n')
for l in look:
    print('LOOK', l[:300])
for l in wrong:
    print('FAIL', l[:300])
print(f'{len(names)} programs of {len(names) and len({n.rsplit("_", 1)[0] for n in names})} builtins: {len(names) - len(card) - len(wrong)} equal, {len(wrong)} different, {len(card)} without a comparison here'
      f' ({len(look)} of them because one side does not build or run). {len(without)} builtins have no program')
bad = wrong or a.card and card
print(f'V3 builtins {"FAIL" if bad else "PASS"}, seed {a.seed}')
sys.exit(bool(bad))
