#!/usr/bin/env python3
"""Sorts the programs that LLVM refuses for lack of registers and that GCC builds, so that a few small programs stand for all of them.

  refusals.py --cc <clang++> <file of run.py in $OUT/refused>...

For each program:
  bound   the lower bound of the registers that it needs (bound.py). Over 8 it cannot fit unless something moves
  cause   the first of CHANGES that makes LLVM build it. All but the one that takes out the calls keep what the program means (causes.py)
For each cause the smallest programs are cut down further. A cut stays if LLVM still refuses the program, the same change still makes LLVM build it, and GCC still builds it right by its meaning, with
the mask model running GCC's code. $OUT/refused/groups/<n>.cc has the smallest program of a cause and the names of all programs with it.

What this does not show: that one repair in LLVM is enough for all programs of a cause. It shows that the same change of the source is.
"""
import argparse, collections, json, os, shlex, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ProcessPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, HERE + '/../../masks']
import batch, bound, causes, cover, gen, ir, lang, model, shrink
from lang import OPS, types_of

SFPI = '/opt/tenstorrent/sfpi'
W = '/opt/venv/lib/python3.10/site-packages/ttnn/tt_metal'
L, T = f'{W}/tt-llk/tt_llk_blackhole', f'{W}/tt-llk/tests'
V3 = os.path.realpath(HERE + '/..')
FLAGS = ['-O2', '-mcpu=tt-bh-tensix', '-w', '-c']  # as checks/v3/run.py, which offers no way to build without a run
CXX = ['-std=c++17', '-ftt-nttp', '-ftt-constinit', '-ftt-consteval', '-ftt-no-dyninit', '-ffast-math', '-fno-finite-math-only', '-fsigned-zeros', '-fno-associative-math', '-fno-exceptions',
       '-fno-rtti', '-fno-use-cxa-atexit', '-DTENSIX_FIRMWARE', '-DENV_LLK_INFRA', '-DKERNEL_BUILD', '-DARCH_BLACKHOLE', '-DLLK_BOOT_MODE_BRISC', '-DTT_METAL_TTSIM', '-DDISABLE_SFPLOADMACRO',
       '-DCOMPILE_FOR_TRISC=1', '-DLLK_TRISC_MATH']


def headers(sfpi):
    return [f'-I{d}' for d in (f'{V3}/driver', f'{sfpi}/include', L, f'{L}/llk_lib', f'{L}/common/inc', f'{L}/common/inc/sfpu', f'{W}/tt-llk/common', f'{W}/tt-llk/tools/include', f'{W}/hw/inc',
                               f'{T}/firmware/riscv/common', f'{T}/helpers/include', f'{W}/hostdevcommon/api', f'{W}/hw/inc/internal/tt-1xx/blackhole', f'{W}/hw/ckernels/blackhole/metal/llk_api',
                               f'{W}/hw/ckernels/blackhole/metal/llk_api/llk_sfpu', f'{T}/helpers/src')] + ['-include', f'{V3}/driver/program.h']


CALLS, NONE = 'the calls are taken out', 'none of the changes'
CHANGES = ((CALLS, lambda b, x: shrink.uncalled(b)), ('constants are written where they are read', lambda b, x: causes.at_use(b)), ('each value is made just in front of its first use', causes.sunk),
           ('a variable that is set again is a new one from there on', lambda b, x: causes.fresh(b)),
           ('constants where they are read, and values made just before their use', lambda b, x: causes.sunk(causes.at_use(b), x)),
           ('all three: constants, new variables, values made just before their use', lambda b, x: causes.sunk(causes.fresh(causes.at_use(b)), x)))


class Judge:
    """Whether LLVM refuses a program that GCC builds right."""

    def __init__(self, cc, args, folder, style):
        self.cc, self.args, self.folder, self.style, self.built = cc, args, folder, style, 0
        self.name = ir.compiler_name(cc) if style else ''

    def refused(self, body):
        return self.build(body) == 'refused'

    def cause(self, body, x):
        want = lang.run(body, x)
        for text, change in CHANGES:
            c = change(body, x)
            if c != body and (text == CALLS or causes.same(c, x, want)) and self.build(c) == 'built':
                return text + ('' if text != CALLS else ', the functions use vectors' if any(cover.callees(body)) else ', all functions are scalar')
        return NONE

    def build(self, body):
        self.built += 1
        with tempfile.TemporaryDirectory() as t:
            if self.style:
                src, extra = f'{t}/a.ll', []
                text = ir.module(body, 'a', self.style, self.name)
            else:
                src, extra = f'{t}/a.cc', [*CXX, *headers(f'{self.folder}/sfpi')]
                text = lang.cpp(body)
            with open(src, 'w') as f:
                f.write(text)
            r = subprocess.run([self.cc, *self.args, *FLAGS, *extra, '-o', f'{t}/a.o', src], capture_output=True, text=True, errors='replace')
            return 'built' if r.returncode == 0 else 'refused' if batch.REGISTERS in r.stderr else 'another error'

    def right(self, body, x):
        """By GCC, for each lane that has a defined value."""
        want = lang.run(body, x)
        with tempfile.TemporaryDirectory() as t:
            with open(f'{t}/a.cc', 'w') as f:
                f.write(lang.cpp(body))
            if subprocess.run([batch.GXX, *FLAGS, *CXX, *headers(SFPI), '-o', f'{t}/a.o', f'{t}/a.cc'], capture_output=True).returncode:
                return False
            stat = np.random.default_rng(99).integers(0, 1 << 32, 1024, dtype=np.uint32).reshape(32, 32)
            try:
                got = model.run(f'{t}/a.o', np.concatenate([np.asarray(x, np.uint32).reshape(32, 32), gen.UNTOUCHED[32:], stat])).dst[:64]
            except (model.Fault, model.Unknown):
                return False
            return not ((got != want.dst) & want.ok).any()


def plainer(body, e=None):
    """The program with one operation replaced by the first of its kind, so that equal causes look equal."""
    def inside(q):
        if not isinstance(q, list):
            return
        if q[:1] == ['op'] and q[1] in OPS and not q[1].startswith('as') and q[2] is None and OPS[q[1]].imm is None:
            a = OPS[q[1]]
            for o, b in OPS.items():
                if o == q[1]:
                    break
                if b.args == a.args and b.ret == a.ret and not b.temps and b.group == 'main' and b.imm is None:
                    yield ['op', o, *q[2:]]
                    break
        for i, p in enumerate(q):
            for n in inside(p):
                yield q[:i] + [n] + q[i + 1:]
    yield from inside(body)


def small(body, x, judge, fits, cause, seconds):
    """Takes every cut that keeps the refusal, and goes on behind it, until a whole pass finds none."""
    end, seen, start = time.time() + seconds, set(), 0

    def keeps(c):
        key = json.dumps(c)
        if key in seen or not shrink.valid(c, x):
            return False
        seen.add(key)
        return (not fits or bound.Need(c).most <= 8) and judge.refused(c) and judge.cause(c, x) == cause and judge.right(c, x)
    while True:
        found = False
        for i, c in enumerate(list(shrink.cuts(body, types_of(body))) + list(plainer(body))):
            if time.time() > end:
                return body, False
            if i >= start and shrink.size(c) <= shrink.size(body) and keeps(c):
                body, start, found = c, i, True
                break
        if not found and not start:
            return body, True
        start = start if found else 0


def setup(cc, folder):
    subprocess.run([f'{HERE}/../../cc/setup', f'{folder}/sfpi', SFPI, cc, 'test'], check=True, capture_output=True)
    conf = dict(line.split('=', 1) for line in open(f'{folder}/sfpi/cc.conf').read().splitlines())
    return shlex.split((shlex.split(conf['TEST_ARGS']) or [''])[0])


def sort(name, style, cc, args, folder):
    body, x, _ = gen.make(name)
    judge = Judge(cc, args, folder, style)
    state = judge.build(body)
    return dict(name=name, style=style, bound=bound.Need(body).most, size=shrink.size(body), cause=judge.cause(body, x) if state == 'refused' else state + ' now')


def cut(name, style, cc, args, folder, cause, seconds):
    body, x, _ = gen.make(name)
    judge, need = Judge(cc, args, folder, style), bound.Need(body).most
    if not judge.right(body, x):  # right only with a merge that the model does not judge, or with several inputs only
        return None
    less, whole = small(body, x, judge, need <= 8, cause, seconds)
    return dict(name=name, cause=cause, small=less, whole=whole, bound=bound.Need(less).most, text=ir.module(less, 'a', style, judge.name) if style else lang.cpp(less))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--cc', required=True)
    ap.add_argument('--seconds', type=int, default=300, help='for each program that is cut down. One that needs more keeps the smallest so far, and the output says so')
    ap.add_argument('--each', type=int, default=6, help='how many programs of each cause are cut down')
    ap.add_argument('--limit', type=int, help='only the first programs of each file')
    ap.add_argument('--out', default=os.environ['OUT'] + '/refused/groups')
    ap.add_argument('files', nargs='+')
    a = ap.parse_args()
    jobs = {}
    for path in a.files:
        names = [q[0] for q in (line.rstrip('\n').split('\t') for line in open(path) if line[0] != '#') if q[1] in ('GCC builds it', 'GCC builds it right')]
        jobs |= {n: n.split('_')[0] if '-ir_' in os.path.basename(path) else None for n in names[:a.limit]}
    shutil.rmtree(a.out, ignore_errors=True)
    os.makedirs(a.out)
    with tempfile.TemporaryDirectory() as folder, ProcessPoolExecutor(int(os.environ.get('JOBS', 32))) as pool:
        args = setup(a.cc, folder)
        rows = list(pool.map(sort, jobs, jobs.values(), *([v] * len(jobs) for v in (a.cc, args, folder)), chunksize=4))
        with open(f'{a.out}/programs.json', 'w') as f:
            json.dump(rows, f)
        kind = lambda r: r['name'].split('_')[0]
        print('Refused programs that GCC builds, by profile: how many of them LLVM builds if a change is made to their source')
        for (k, c), n in sorted(collections.Counter((kind(r), r['cause']) for r in rows).items(), key=lambda q: (q[0][0], -q[1])):
            print(f'  {k}: {n}: {c}')
        print('Lower bound of the registers, by profile. 8 or less does not show that a program fits, only that this bound does not forbid it')
        for k in sorted({kind(r) for r in rows}):
            c = collections.Counter(r['bound'] for r in rows if kind(r) == k)
            print(f'  {k}: ' + ', '.join(f'{b}: {n}' for b, n in sorted(c.items())) + f'. 8 or less: {sum(n for b, n in c.items() if b <= 8)}, over 8: {sum(n for b, n in c.items() if b > 8)}')
        groups = collections.defaultdict(list)
        for r in rows:
            if not r['cause'].endswith(' now'):
                groups[r['cause']].append(r)
        order = sorted(groups.items(), key=lambda q: -len(q[1]))
        less = {c: [pool.submit(cut, r['name'], r['style'], a.cc, args, folder, c, a.seconds) for r in sorted(g, key=lambda r: (r['bound'] > 8, r['size']))[:a.each]] for c, g in order}
        for i, (c, g) in enumerate(order):
            done = [r for f in less[c] if (r := f.result())]
            print(f'\ngroup {i}: {len(g)} programs. LLVM builds them if: {c}. By profile: ' + ', '.join(f'{k} {n}' for k, n in collections.Counter(map(kind, g)).most_common()))
            if not done:
                print('  none of those that were tried is right in GCC by the mask model')
                continue
            best = min(done, key=lambda r: (len(r['text']), r['name']))
            head = f'// {len(g)} programs. LLVM builds them if: {c}\n// This one is cut from {best["name"]}. Lower bound of its registers: {best["bound"]}' + ('' if best['whole'] else '. Time ran out, a smaller one may exist') + '\n'
            with open(f'{a.out}/{i}.cc', 'w') as f:
                f.write(head + best['text'] + ''.join(f'\n// {r["name"]}, bound {r["bound"]}' for r in g) + '\n')
            print(head + best['text'], flush=True)
    print('\nThe same change of the source makes LLVM build all programs of a group. That one repair in LLVM is enough for all of them is not shown.')


if __name__ == '__main__':
    main()
