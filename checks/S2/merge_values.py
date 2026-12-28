#!/usr/bin/env python3
"""Which results the merge rules of floats change, on special values: the column "Bits" of spec/merging.md, rule by rule.

It takes the programs of sim/merge/, gives them every combination of the values in VALUES as input, and runs them on the simulator with the merge pass and without
it (check V3). Each result that differs is put into a class: the sign of a zero, a tiny value kept, and so on. The classes found for a rule must be
exactly those in CHANGES. sim.py does the same with random values and says only whether a rule changes anything.

  merge_values.py [--show] [RULE...]     --show prints the inputs of each class. RULE is the number in a program's name, such as 007.

Programs of integer rules, and MRG-024 to MRG-026, whose result is a condition, are left to sim.py.
"""
import collections, itertools, os, re, shutil, subprocess, sys, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(f'{HERE}/../..')
sys.path.insert(0, f'{ROOT}/tools/trace')
import evidence

GXX = '/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++'
VALUES = {'+0': 0, '-0': 0x80000000, '+tiny': 0x100, '-tiny': 0x80400000, '+min': 0x00c00000, '-min': 0x80c00000, '+0.5': 0x3f000000, '-0.5': 0xbf000000,
          '+1': 0x3f800000, '-1': 0xbf800000, '+big': 0x7e000000, '-big': 0xfe000000, '+inf': 0x7f800000, '-inf': 0xff800000, 'nan': 0x7fc00001, '-nan': 0xffc12345}
NAMES, WORDS = list(VALUES), np.array(list(VALUES.values()), np.uint32)
ZERO, TINY, NAN, NANSIGN, OVER, UNDER = 'sign of zero', 'tiny value kept', 'NaN kept', 'sign of NaN', 'overflow', 'underflow'
CHANGES = {'006': {ZERO, TINY, NAN}, '007': {ZERO, TINY, NAN}, '017': {ZERO, OVER, UNDER}, '018': {ZERO, OVER, UNDER}, '019': {ZERO, NANSIGN}, '020': {ZERO, NANSIGN},
           '023': {ZERO, NANSIGN}, '106': {ZERO}}
SKIP = {'024', '025', '026'}


def split(w):
    return w >> 31, w >> 23 & 255, w & 0x7fffff


def kind(merged, plain, x):
    """The class of a difference. x: the inputs. x[0] and x[1] are the factors in every rule that merges a product with a sum."""
    (s, e, m), (t, f, n) = split(merged), split(plain)
    if e == f == 0:
        return ZERO if m == n == 0 else TINY if n == 0 else 'other'
    if f == 255 and n:                                     # without the merge a NaN
        if e != 255 or not m:
            return OVER if e == 255 else 'other'           # an infinity: the product alone was out of range, the merged sum was not
        return NANSIGN if m == n else NAN
    # Finite results that differ: here only because the product alone is too small to exist. SFPMAD still adds it.
    product = abs(float(x[0].view(np.float32)) * float(x[1].view(np.float32))) if len(x) == 3 else 0
    return UNDER if 0 < product < 2.0 ** -126 else 'other'


def program(src, n, vectors, k, folder):
    """Program number k of one rule: 32 of the combinations, one in each lane."""
    x = np.random.default_rng(k).integers(0, 1 << 32, (32, 32), dtype=np.uint32)
    chosen = vectors[np.arange(k * 32, k * 32 + 32) % len(vectors)]
    x[:chosen.shape[1]] = WORDS[chosen].T
    x.tofile(f'{folder}/{n}_g{k}.in')
    with open(f'{folder}/{n}_g{k}.cc', 'w') as f:
        f.write(src)


PLACE = np.array([(4 * (v // 2) + l // 8) * 16 + 2 * (l % 8) + v % 2 for v in range(32) for l in range(32)])    # as in checks/v3/run.py


def results(path):
    return np.fromfile(path, '<u4').reshape(3, 1024)[1][PLACE].reshape(32, 32)


def main():
    show = '--show' in sys.argv
    only = [a for a in sys.argv[1:] if a.isdigit()]
    evidence.start('s2.merge_values', target='simulator')
    found, eg, ids, inputs = collections.defaultdict(collections.Counter), collections.defaultdict(list), {}, collections.Counter()
    with tempfile.TemporaryDirectory(dir=os.environ.get('OUT')) as d:
        shutil.copy(f'{HERE}/sim/merge/v3.h', d)
        count = 0
        for file in sorted(os.listdir(f'{HERE}/sim/merge')):
            n = file[:-3]
            src = open(f'{HERE}/sim/merge/{file}').read()
            if not file.endswith('.cc') or n[:3] in SKIP or (only and n[:3] not in only):
                continue
            ids[n[:3]] = set(re.findall(r'(?:MRG)-\d+', ' '.join(re.findall(r'// Covers:(.*)', src))))
            arity = 1 + max(int(i) for i in re.findall(r'\b(?:in|small)\((\d)\)', src) if int(i) < 3)
            vectors = np.array(list(itertools.product(range(len(NAMES)), repeat=arity)))
            inputs[n[:3]] = len(vectors)
            for k in range(-(-len(vectors) // 32)):
                program(src, n, vectors, k, d)
                count += 1
        r = subprocess.run([sys.executable, f'{ROOT}/checks/v3/run.py', d, '--seed', '1', '--test-args=-fdisable-tree-rvtt_combine'],
                           capture_output=True, text=True, env={**os.environ, 'EVIDENCE': 'off'})
        done, kept = re.search(r'^V3: \d+ of (\d+) programs agree.*?built by (.*)$', r.stdout, re.M), re.search(r'of the failures are in (\S+)', r.stdout)
        if not done or int(done[1]) != count or not kept:
            sys.exit(f'{r.stdout[-2000:]}{r.stderr[-2000:]}\nS2 FAIL: V3 did not run the {count} programs')
        for file in sorted(os.listdir(kept[1])):
            if file.endswith('.in'):
                n = file[:-3]
                x = np.fromfile(f'{kept[1]}/{file}', '<u4').reshape(32, 32)
                a, b = (results(f'{kept[1]}/{n}.{s}.out') for s in ('ref', 'test'))
                arity = round(np.log(inputs[n[:3]]) / np.log(len(NAMES)))
                for v, l in np.argwhere(a != b):
                    c = kind(int(a[v, l]), int(b[v, l]), x[:arity, l])
                    found[n[:3]][c] += 1
                    eg[n[:3], c].append(f'put({v}) {" ".join(NAMES[list(WORDS).index(w)] for w in x[:arity, l])}: merged {a[v, l]:08x}, not merged {b[v, l]:08x}')
        shutil.rmtree(kept[1])
    failures = []
    for n in sorted(ids):
        want = CHANGES.get(n, set())
        if set(found[n]) != want:
            failures.append(f'MRG-{n}: {dict(found[n])} differ, and spec/merging.md says {sorted(want)}. ' + '; '.join(eg[n, c][0] for c in found[n]))
        if show:
            for c in found[n]:
                print(f'MRG-{n} {c}, {found[n][c]} results:', *eg[n, c][:60], sep='\n   ')
    good = set().union(*(i for n, i in ids.items() if not any(f.startswith(f'MRG-{n}:') for f in failures)))
    for f in failures:
        print('FAIL', f)
    print(f'merge rules on special values: {len(ids) - len(failures)} of {len(ids)} rules change what spec/merging.md says, {sum(inputs.values())} inputs')
    evidence.write('s2.merge_values', target='simulator', seed='1', counts={'rules': len(ids), 'as the spec says': len(ids) - len(failures), 'inputs': sum(inputs.values())},
                   failures=failures, ids=good, compilers={'reference': (GXX, collections.Counter({w: count for w in re.findall(r'GCC: \([^)]*\) [\d.]+', done[2])[:1]}))})
    sys.exit(bool(failures))


if __name__ == '__main__':
    main()
