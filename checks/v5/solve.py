#!/usr/bin/env python3
"""Find the -D defines of cached reader and writer kernels, which tt-metal passed on the command line only.

A define set is accepted only if GCC then rebuilds the cached ELF bit for bit. Candidates, in order: sets already
accepted for the same kernel, the sets tt-metal stored for compute kernels built from the same source, and the
sets in hints.py, read from the host code that creates each kernel.
Run once by H0. Usage: solve.py <model> <corpus.jsonl> <out.jsonl>
"""
import collections, json, os, re, shutil, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
import kernels as K
import hints

model, src, dst = sys.argv[1:4]
ROOT = f'/ref/models/{model}'
CACHE = f'/ref/kernels/{model}'
BIN = f'{ROOT}/runtime/sfpi/compiler/bin/riscv-tt-elf-'
FW = f'{ROOT}/tt_metal/pre-compiled/15570547042316605318'
O = '/tmp/solve'
progs = [K.Program(model, json.loads(l), CACHE, ROOT) for l in open(src)]
only = set(sys.argv[4].split(',')) if len(sys.argv) > 4 else None


def stored(k):
    """Define sets of the compute builds of the same kernel, most common first."""
    c = collections.Counter()
    for h in os.listdir(f'{CACHE}/{k}'):
        f = f'{CACHE}/{k}/{h}/defines_generated.h'
        if os.path.exists(f):
            d = dict(re.findall(r'^#define (\S+) ?(.*?) *$', open(f).read(), re.M))
            d.pop('NOC_MODE', None)
            c[json.dumps(d, sort_keys=True)] += 1
    return [json.loads(s) for s, _ in c.most_common()]


def build(p, defs, n):
    p.rec['defs'] = defs
    d = f'{p.setup(O)}/{n}'
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    a = ['-I../..' if x == '-I..' else x for x in p.compile_args()]
    if subprocess.run([BIN + 'g++', *a], cwd=d, capture_output=True).returncode:
        return 'compile'
    if subprocess.run([BIN + 'g++', *p.link_args(FW)], cwd=d, capture_output=True).returncode:
        return 'link'
    shutil.copy(p.cached, f'{d}/ref.elf')
    same = K.sections(BIN + 'objcopy', f'{d}/{p.p}.elf') == K.sections(BIN + 'objcopy', f'{d}/ref.elf')
    shutil.rmtree(d, ignore_errors=True)
    return 'same' if same else 'differs'


accepted = collections.defaultdict(list)
pools, lock = {}, threading.Lock()


def one(p):
    if p.compute or 'ct' not in p.rec or (only and p.k not in only):
        return None
    with lock:
        if p.k not in pools:
            pools[p.k] = stored(p.k)
    if p.rec.get('defs') is not None:
        return p, 'same', 0
    tried, res = [], None
    sets = [{}] + list(accepted[p.k]) + pools[p.k] + hints.candidates(p, BIN + 'readelf')
    for d, l1 in [(d, l1) for d in sets for l1 in (130, 110)]:
        if (d, l1) in tried:
            continue
        tried.append((d, l1))
        p.rec['l1'] = l1
        got = build(p, d, len(tried))
        res = got if got == 'differs' or res is None else res
        if got == 'same':
            with lock:
                if d not in accepted[p.k]:
                    accepted[p.k].insert(0, d)
            return p, 'same', len(tried)
    p.rec['defs'] = None
    return p, res, len(tried)


with ThreadPoolExecutor(int(os.environ['JOBS'])) as ex:
    res = [r for r in ex.map(one, progs) if r]
with open(dst, 'w') as f:
    for p in progs:
        f.write(json.dumps(p.rec) + '\n')
print(model, collections.Counter(s for _, s, _ in res))
for (k, pr, s, n), c in sorted(collections.Counter((p.k, p.p, s, n) for p, s, n in res if s != 'same').items()):
    print(s, k, pr, c, 'programs after', n, 'tries')
