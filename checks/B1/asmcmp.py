#!/usr/bin/env python3
"""The assembler under test makes of GCC's own assembly text what Tenstorrent's assembler makes of it, byte for byte.

  asmcmp.py [--cc <clang>] [--count n] [--seed n]     n random programs of each model, and those named below
  asmcmp.py [--cc <clang>] --all                      every program of check V5
  asmcmp.py --sets inkling,ttlab ...                  only these of the four sets

It builds the programs of V5 with their own GCC and keeps each text that GCC gives to its assembler. Both assemblers read that text. Both
objects are linked in the same way, and every byte that is loaded must be the same. Of recursive_tbd and
tt-lab all programs are always tried. The text holds what kernels write as inline assembly, too.

Two differences are known, and both forms are right:
  far branch  Near the limit of a branch, GNU's assembler guesses the distance too high and writes an inverted branch and a jump.
  call t0     `call t0, f` goes through t1 in GNU's assembler and through t0 in LLVM.
Such a text is not skipped. Tenstorrent's assembler gets it once more, with LLVM's form written out in exactly these lines, and then every
byte must be the same again. The output of the assembler under test is never changed. The linker refuses a branch that does not reach.

What a pass proves: for the texts tried, LLVM's assembler can replace Tenstorrent's.
What it does not prove: anything about text that LLVM's own compiler writes, or about debug information, which is left out.
Evidence covers BLT-ttinsn if a text has a `.ttinsn`. It names no instruction: V1 judges those, this check the rest of the text.
"""
import collections, glob, os, random, re, shutil, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
import both
from both import HERE, JOBS, bytes_in, differences, errors, evidence, image, sh, undefined
sys.path.insert(0, f'{HERE}/../v5')
import kernels as K

ap = both.options(__doc__)
ap.add_argument('--count', type=int, default=300)
ap.add_argument('--sets', default='inkling,qwen,recursive_tbd,ttlab')
a = ap.parse_args()
a.sets = a.sets.split(',')
MODEL = {'inkling': '/ref/models/inkling', 'qwen': '/ref/models/qwen'}
OTHER = {'recursive_tbd': '/opt/tenstorrent/sfpi', 'ttlab': '/ref/models/ttlab/sfpi'}
# The only programs of V5 with a far branch, found with --all. They are always tried, so that every run takes that way.
FAR = ('inkling/attn_sdpa/18237098061890573396/ncrisc', 'inkling/attn_sdpa/8822473324512273089/ncrisc',
       'inkling/glue_step/17177860995672922045/trisc0', 'qwen/chunk_gdn_scan/18219547776370772243/trisc0')
W = tempfile.mkdtemp(prefix='asmcmp-')
if set(a.sets) - set(MODEL) - set(OTHER):
    ap.error(f'unknown set in --sets {a.sets}')
fail, counts, t0 = [], collections.Counter(), time.time()
evidence.start('b1.asmcmp', target='none')


def keeper(s, sfpi):
    """A folder with a `g++` that is GCC and keeps the assembly text in the folder `text`."""
    d, gxx = f'{W}/{s}', f'{sfpi}/compiler/bin/riscv-tt-elf-g++'
    os.makedirs(f'{d}/text')
    real = sh([gxx, '-print-prog-name=as']).stdout.strip()
    with open(f'{HERE}/keep-as') as f:
        first, rest = f.read().split('\n', 1)
    for name, text in (('as', f'{first}\nSTORE={d}/text REAL={real}\n{rest}'), ('riscv-tt-elf-g++', f'#!/bin/sh\nexec {gxx} -B{d}/ "$@"\n')):
        with open(f'{d}/{name}', 'w') as f:
            f.write(text)
        os.chmod(f'{d}/{name}', 0o755)
    return d


def build(job):
    p, d = job
    at = p.setup(f'{W}/k')
    fw = f'{MODEL[p.model]}/tt_metal/pre-compiled/15570547042316605318'
    for args in (p.compile_args(), p.link_args(fw)):
        r = sh([f'{d}/riscv-tt-elf-g++', *args], cwd=at)
        if r.returncode:
            return f'{p.tag}: GCC does not build it: {errors(r.stderr)[0][:300]}'


def texts():
    jobs = []
    for m, tree in [x for x in MODEL.items() if x[0] in a.sets]:
        d, progs = keeper(m, f'{tree}/runtime/sfpi'), K.load(m, f'/ref/kernels/{m}', tree)
        if not a.all:
            named = [p for p in progs if p.tag in FAR]
            progs = named + random.Random(f'{a.seed} {m}').sample([p for p in progs if p.tag not in FAR], a.count)
        jobs += [(p, d) for p in progs]
    with ThreadPoolExecutor(JOBS) as ex:
        fail.extend(x for x in ex.map(build, jobs) if x)
    counts['programs'] = len(jobs)
    for s, sfpi in [x for x in OTHER.items() if x[0] in a.sets]:
        r = sh([f'{HERE}/../v5/run.py', '--sets', s, '--cc', f'{keeper(s, sfpi)}/riscv-tt-elf-g++'], env={**os.environ, 'EVIDENCE': 'off'})
        if r.returncode:
            fail.append(f'{s}: V5 does not build it with GCC: {r.stdout[-300:]}')
    shutil.rmtree(f'{W}/k', ignore_errors=True)
    return sorted(glob.glob(f'{W}/*/text/*.s'))


BRANCH = re.compile(r'\s*(b(?:eq|ne|lt|ge|gt|le)u?z?)\s+(.*),\s*(\S+)\s*(?:#.*)?$')
CALL = re.compile(r'\s*call\s+t0\s*,\s*(\S+)\s*(?:#.*)?$')


class Text:
    """One text, both assemblers, and the known differences between them."""

    def __init__(self, path):
        self.o = path[:-2]                      # a folder for what is made of it
        os.mkdir(self.o)
        with open(self.o + '.opt') as f:
            self.gas, opts, folder = f.read().splitlines()
        # A model's program is built in a folder of its own. The others share one, and the hash of the text has to do.
        self.name = folder[len(W) + 3:] if folder.startswith(f'{W}/k/') else f'{path.split("/")[-3]}/{os.path.basename(self.o)}'
        self.opts = opts.split()
        march = next(x for x in reversed(self.opts) if x.startswith('-march='))
        self.clang = both.llvm(a.cc, 'tt-bh-tensix' if 'xtttensixbh' in march else 'tt-bh', '-c')
        with open(path) as f:
            self.lines = f.read().split('\n')

    def make(self, which, lines, name):
        """Assembles. Returns the object, or None and the errors."""
        s, o = f'{self.o}/{name}.s', f'{self.o}/{name}.o'
        with open(s, 'w') as f:
            f.write('\n'.join(lines))
        r = sh([self.gas, *self.opts, '-o', o, s] if which == 'reference' else [*self.clang, '-o', o, s])
        return (o, []) if r.returncode == 0 else (None, errors(r.stderr))

    def far(self, lines):
        """The lines where Tenstorrent's assembler makes 8 bytes of a branch and the one under test 4. Labels around each branch measure it."""
        at = [i for i, l in enumerate(lines) if BRANCH.match(l)]
        marked = list(lines)
        for i in at:
            marked[i] = f'far_{i}_a:\n{lines[i]}\nfar_{i}_b:'
        size = []
        for which in ('reference', 'test'):
            o, why = self.make(which, marked, 'far')
            if not o:
                return []
            v = {n: int(x, 16) for x, _, n in (l.split() for l in sh([both.T + 'nm', o]).stdout.splitlines() if ' far_' in l)}
            size.append({i: v[f'far_{i}_b'] - v[f'far_{i}_a'] for i in at})
        return [i for i in at if size[0][i] == 8 and size[1][i] == 4]

    def short(self, line):
        """The branch as a word and a relocation, which the assembler cannot make longer."""
        m = BRANCH.match(line)
        s, o = f'{self.o}/b.s', f'{self.o}/b.o'
        with open(s, 'w') as f:
            f.write(f'{m[1]} {m[2]}, .\n')
        sh([self.gas, *self.opts, '-o', o, s])
        w = sh([both.T + 'objdump', '-d', o]).stdout.split('0:\t')[1].split()[0]
        return f'.reloc ., R_RISCV_BRANCH, {m[3]}\n.word 0x{w}'

    def compare(self):
        """(result, differences or bytes, number of far branches, number of calls through t0)"""
        o, why = self.make('reference', self.lines, 'ref')
        if not o:
            return 'reference', why, 0, 0
        t, why = self.make('test', self.lines, 'test')
        if not t:
            return 'refused', why, 0, 0
        symbols = undefined(o)
        x, y = image(o, symbols), image(t, symbols)
        if isinstance(x, str):
            return 'reference', [f'linking: {x}'], 0, 0
        d, lines, far, calls = differences(x, y), list(self.lines), 0, 0
        if d:
            for i, l in enumerate(lines):
                if m := CALL.match(l):
                    lines[i] = f'.Lcall_t0_{i}: auipc t0, %pcrel_hi({m[1]})\njalr t0, %pcrel_lo(.Lcall_t0_{i})(t0)'
                    calls += 1
        # Once more after each change: a branch that became short can bring another one into reach.
        while d:
            at = self.far(lines)
            for i in at:
                lines[i] = self.short(lines[i])
            far += len(at)
            o, why = self.make('reference', lines, 'ref')
            if not o:
                return 'reference', ['with the form of LLVM: ' + why[0]], far, calls
            d = differences(image(o, symbols), y)
            if not at:
                break
        return ('differs', d, far, calls) if d else ('equal', bytes_in(y), far, calls)

    def run(self):
        r = self.compare()
        shutil.rmtree(self.o)
        return r


files = texts()
negative = arch = words = 0
for f in files:
    with open(f) as g:
        s = g.read()
    words += len(re.findall(r'^\s*\.ttinsn\s', s, re.M))
    negative += len(re.findall(r'^\s*\.ttinsn\s+-', s, re.M))
kinds, seen = collections.defaultdict(list), collections.Counter()
with ThreadPoolExecutor(JOBS) as ex:
    for name, (st, what, far, calls) in ex.map(lambda f: (lambda t: (t.name, t.run()))(Text(f)), files):
        counts['texts'] += 1
        counts['texts_far_branch'] += far > 0
        counts['far_branches'] += far
        counts['texts_call_t0'] += calls > 0
        counts['calls_t0'] += calls
        if far:
            print(f'asmcmp: far branch: {name}')
        if st == 'equal':
            counts['equal'] += 1
            counts['bytes'] += what
        else:
            kinds[st].append((name, what))
counts.update(ttinsn=words, ttinsn_negative=negative)
WHY = {'refused': 'the assembler under test refuses it', 'differs': 'other bytes', 'reference': "Tenstorrent's assembler refuses it"}
for k, v in kinds.items():
    fail += [f'{n}: {WHY[k]}: {"; ".join(w[:3])}'[:600] for n, w in v]
print(f'asmcmp: {", ".join(a.sets)}: {counts["programs"]} programs of the models and all others gave {len(files)} texts, seed {a.seed}, '
      f'with {words} .ttinsn, {negative} of them negative')
print(f'asmcmp: {counts["equal"]} of {len(files)} texts give the same bytes, {counts["bytes"]} in all')
print(f'asmcmp: of these, after writing the known difference out: {counts["texts_far_branch"]} with {counts["far_branches"]} far branches, '
      f'{counts["texts_call_t0"]} with {counts["calls_t0"]} `call t0`')
for x in fail[:8]:
    print('FAIL', x)
who = both.compilers(a.cc, W)
shutil.rmtree(W, ignore_errors=True)
print(f'asmcmp {f"FAIL: {len(fail)}" if fail else "PASS"} in {time.time() - t0:.0f} s')
evidence.write('b1.asmcmp', target='none', seed=None if a.all else a.seed, counts=dict(counts), failures=fail,
               ids=['BLT-ttinsn'] if words else [], compilers=who)
sys.exit(bool(fail) or not counts['equal'])
