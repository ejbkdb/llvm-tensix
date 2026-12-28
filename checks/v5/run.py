#!/usr/bin/env python3
"""V5: real kernels compile, link, call nothing undefined, pass tt-metal's loader and name their compiler.

  run.py [--cc <compiler>] [--quick|--full] [--sets inkling,qwen,recursive_tbd,ttlab] [--procs brisc,ncrisc,...]
         [--only <kernel pattern>] [--keep <folder>] [--ir] [--sizes <file>] [--max-total 1.10]

Without --cc each set is built by its own GCC, and every program of the two model caches must then equal the cached
binary bit for bit. That proves the reconstructed command lines, so a later failure is the compiler's.
--quick takes one program per kernel and processor. --full takes all of them.
--keep keeps the ELFs as <folder>/<set>/<kernel>/<hash>/<processor>.elf, for the hazard checker and the disassembler.
--ir stops at LLVM IR and fails on any call to a __builtin_rvtt function (B5's own check).
--exact demands the cached bytes even with --cc: for a GCC that should be the same one.
--sizes writes one line per program: name, bytes with GCC, bytes with the compiler under test.
--max-total fails if all programs together are larger than this many times GCC's size.

What a pass proves: these kernels build with the models' own options, fit their memory, call nothing undefined, are accepted by
tt-metal's own loader code and name their compiler. With GCC: the rebuilt program is the one the model really loads.
What it does not prove: that a kernel computes anything right. None is run.
Evidence covers REQ-008 and REQ-014 for a full run of all sets with LLVM.
"""
import argparse, collections, fnmatch, glob, hashlib, json, os, re, shutil, struct, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, f'{HERE}/../lib']
sys.path.insert(0, f'{HERE}/../../tools/trace')
import binaries, evidence, kernels as K

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--cc')
ap.add_argument('--rules', default='test')
ap.add_argument('--quick', action='store_true')
ap.add_argument('--full', action='store_true')
ap.add_argument('--sets', default='inkling,qwen,recursive_tbd,ttlab')
ap.add_argument('--procs', default=','.join(K.PROCS))
ap.add_argument('--only')
ap.add_argument('--keep')
ap.add_argument('--ir', action='store_true')
ap.add_argument('--exact', action='store_true')
ap.add_argument('--sizes')
ap.add_argument('--max-total', type=float)
a = ap.parse_args()
JOBS = int(os.environ.get('JOBS', 32))
exact = a.exact or not a.cc
clang = bool(a.cc) and 'clang' in subprocess.run([a.cc, '--version'], capture_output=True, text=True).stdout
if a.ir and not clang:
    sys.exit('--ir needs a clang')
W = tempfile.mkdtemp(prefix='v5-')  # the container's own disk, new every time
WHEEL = '/opt/venv/lib/python3.10/site-packages/ttnn'
SFPI = {'inkling': '/ref/models/inkling/runtime/sfpi', 'qwen': '/ref/models/qwen/runtime/sfpi',
        'recursive_tbd': '/opt/tenstorrent/sfpi', 'ttlab': '/ref/models/ttlab/sfpi'}
TREE = {'inkling': '/ref/models/inkling', 'qwen': '/ref/models/qwen', 'recursive_tbd': WHEEL}
FW = {m: f'/ref/models/{m}/tt_metal/pre-compiled/15570547042316605318' for m in ('inkling', 'qwen')}
FW['recursive_tbd'] = '/ref/models/ttdev/firmware'  # made by container/setup.sh with tt-metal's own build
fail, notes, limits, unlimited = [], [], [], []
seen, counts = collections.Counter(), collections.Counter()


def sh(cmd, cwd=None, **kw):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, errors='replace', **kw)


def toolchain(s):
    out = f'{W}/tc-{s}'
    cc = a.cc or f'{SFPI[s]}/compiler/bin/riscv-tt-elf-g++'
    # LLVM IR needs no helper objects: B5 has no code generator to build them with.
    tree = [] if s == 'ttlab' or a.ir else [TREE[s]]
    env = dict(os.environ)
    if s == 'ttlab' and '-w' not in env.get('CC_LAST_ARGS', '').split():
        env['CC_LAST_ARGS'] = f'{env.get("CC_LAST_ARGS", "")} -w'.strip()      # its build stops if the compiler prints anything, a warning too
    r = sh([f'{HERE}/../cc/setup', out, SFPI[s], cc, a.rules, *tree], env=env)
    if r.returncode:
        fail.append(f'{s}: the toolchain could not be set up: {r.stderr.strip()[-600:]}')
        return None
    return out


class Tbd:
    """One of the five programs of recursive_tbd (K22, rank 16), with the arguments its driver gives them."""
    TA = [2, 4096] * 10
    ARGS = {'r': [37, 4096, 4, 110, 4, 8, 2, 5, 48, 8, 64, 2048, 10, 15, 1, 0, 2, 4] + TA, 'c': [128, 1],
            'w': [2048, 32, 2048, 8192, 2] + TA[:4]}
    model, cached = 'recursive_tbd', None

    def __init__(self, part, proc):
        self.k, self.h, self.p, self.part = f'k22_{part}', '16', proc, part
        self.compute = proc.startswith('trisc')
        self.obj = 'trisck.o' if self.compute else f'{proc}k.o'
        self.tag = f'recursive_tbd/{self.k}/{self.h}/{proc}'

    def setup(self, out):
        gen = f'{out}/{self.model}/{self.k}/{self.h}'
        os.makedirs(f'{gen}/{self.p}', exist_ok=True)
        src = f'{HERE}/../../spike/recursive_tbd/gen'
        for f in os.listdir(f'{src}/{self.part}'):
            text = open(f'{src}/{self.part}/{f}').read().replace('"/k/', '"/ref/kernels/recursive_tbd/')
            with open(f'{gen}/{self.p}.{f}', 'w') as g:
                g.write(text)
            # The three TRISC jobs share the folder. The first one's file stays: clang
            # misreads a header that is replaced while it compiles.
            try:
                os.link(f'{gen}/{self.p}.{f}', f'{gen}/{f}')
            except FileExistsError:
                pass
            os.remove(f'{gen}/{self.p}.{f}')
        return f'{gen}/{self.p}'

    def compile_args(self):
        R = WHEEL
        inc = ['-I.', '-I..'] + [f'-I{R}/{i}' for i in ('', 'ttnn', 'ttnn/cpp', 'tt_metal/hw/inc', 'tt_metal/tt-llk/common',
               'tt_metal/tt-llk/tools/include', 'tt_metal/hostdevcommon/api', 'tt_metal/api/')]
        inc += ['-I{SFPI}/include'] if self.compute else []
        inc += [f'-I{R}/{i}' for i in K.BH_INC + ['tt_metal/tt-llk/tt_llk_blackhole/llk_lib/hal'] +
                (K.LLK_INC if self.compute else []) + ['tt_metal/hw/firmware/src/tt-1xx']]
        inc += ['-I/ref/kernels/recursive_tbd']
        d = [f'-D{k}={v}' for k, v in sorted({**K.DEVICE, 'NUM_L1_BANKS': 110}.items())]
        d += ['-DTENSIX_FIRMWARE', '-DLOCAL_MEM_EN=0', f'-DPROCESSOR_INDEX={K.PROCS.index(self.p)}']
        i = int(self.p[-1]) if self.compute else 0
        d += ['-DUCK_CHLKC_' + ('UNPACK', 'MATH', 'PACK')[i], f'-DCOMPILE_FOR_TRISC={i}'] if self.compute else \
             [f'-DCOMPILE_FOR_{self.p.upper()}']
        d += ['-DPROGRAMMABLE_CORE_TYPE=0', '-DARCH_BLACKHOLE', f'-DDISPATCH_MESSAGE_ADDR={K.DISPATCH_MESSAGE_ADDR}',
              '-DKERNEL_BUILD']
        d += [] if self.compute else [f'-DNOC_INDEX={int(self.p == "ncrisc")}', '-DNOC_MODE=0']
        d += [f'-DFULL_KERNEL_NAME="{self.k}/{self.h}/"',
              '-DKERNEL_COMPILE_TIME_ARGS=' + ','.join(map(str, self.ARGS[self.part]))]
        return [*self.common(), '-MMD', *K.WARN, '--param=min-pagesize=0', *K.Program.arch(self), *inc, *d, '-c', '-o', self.obj,
                f'{R}/tt_metal/hw/firmware/src/tt-1xx/' + ('trisck.cc' if self.compute else f'{self.p}k.cc'), '-MF', self.obj[:-1] + 'd']

    def common(self):
        std = [x for x in K.STD if x not in ('-flto=auto', '-ffast-math')]
        at = std.index('-fno-exceptions')
        fp = ['-flto=1', '-flto-partition=one', '-ffast-math', '-fno-finite-math-only', '-fsigned-zeros', '-fno-associative-math']
        return ['-O3' if self.compute else '-O2', *std[:at], *fp, *std[at:]]

    def link_args(self, fw):
        p = K.Program.__new__(K.Program)
        p.__dict__.update(self.__dict__, root=WHEEL, rec={'O': self.common()[0][2:]})
        args = K.Program.link_args(p, fw)
        return [self.common()[0], args[1], *self.common()[1:], *args[2 + len(K.STD):]]


def sample(progs):
    if not a.quick:
        return progs
    by = {}
    for p in progs:
        by.setdefault((p.k, p.p), p)
    return list(by.values())


def key(p):
    """Everything that decides the output, except the kernel's own hash: equal keys are the same build.
    The hash reaches the compiler only as FULL_KERNEL_NAME, which only the LLK sanitizer reads and no cached kernel uses."""
    h = hashlib.sha256()
    for x in [x for x in p.compile_args() if not x.startswith('-DFULL_KERNEL_NAME')] + p.link_args(''):
        h.update(x.encode() + b'\0')
    for f in sorted(os.listdir(p.src)):
        if os.path.isfile(f'{p.src}/{f}'):
            h.update(f.encode() + b'\0' + open(f'{p.src}/{f}', 'rb').read() + b'\0')
    return h.hexdigest()


def build(job):
    p, tc = job
    d = p.setup(f'{W}/k')
    gxx = f'{tc}/compiler/bin/riscv-tt-elf-g++'
    # Headers come from the toolchain folder, so that patched headers are used when there are any.
    args = [x.replace('{SFPI}', tc).replace(f'-I{SFPI[p.model]}/', f'-I{tc}/') for x in p.compile_args()]
    if a.ir:
        args = [x for x in args if not x.startswith('-flto')]
        args[args.index('-c')] = '-S'
        args.insert(0, '-emit-llvm')
    r = sh([gxx, *args], cwd=d)
    if r.returncode:
        err = [l for l in r.stderr.splitlines() if 'error' in l or 'wrapper' in l] or r.stderr.splitlines()
        return p, 'compile', '; '.join(err[:3])[:600]
    if a.ir:
        calls = set(re.findall(r'@(__builtin_rvtt\w*|__rvtt\w*)', open(f'{d}/{p.obj}').read()))
        return (p, 'undefined', ' '.join(sorted(calls))) if calls else (p, 'ok', None)
    r = sh([gxx, *p.link_args(FW[p.model])], cwd=d)
    if r.returncode:
        return p, 'link', ' '.join(r.stderr.split())[:600]
    elf = f'{d}/{p.p}.elf'
    tool = f'{SFPI[p.model]}/compiler/bin/riscv-tt-elf-'
    u = sh([tool + 'nm', '-u', elf]).stdout.split()
    if u:
        return p, 'undefined', ' '.join(u)[:300]
    who, what = binaries.built_by(elf)
    if who != ('clang' if clang else 'gcc'):
        return p, 'compiler name', what
    mine = K.sections(tool + 'objcopy', elf)
    size = sum(len(x or b'') for x in mine.values())
    ref = None
    if p.cached:
        shutil.copy(p.cached, f'{d}/ref.elf')
        theirs = K.sections(tool + 'objcopy', f'{d}/ref.elf')
        ref = sum(len(x or b'') for x in theirs.values())
        if exact and mine != theirs:
            return p, 'differs from the cached binary', f'{size} bytes, cached {ref}'
    return p, 'ok', (elf, size, ref, what)


def make_loader():
    src = '/ref/models/inkling'  # the header is the same in every tree; only model trees have it
    r = sh(['clang++-20', '-std=c++20', '-O1', f'-I{src}', f'{HERE}/loader.cpp', '-o', f'{W}/loader', f'-L{WHEEL}/build/lib',
            f'-Wl,-rpath,{WHEEL}/build/lib', '-ltt_metal', '-Wl,--allow-shlib-undefined'])
    if r.returncode:
        sys.exit(f'V5: cannot build the loader tool: {r.stderr[-1500:]}')


def load(files):
    """tt-metal's loader step over many files. Returns {file: reason} for those it refuses."""
    chunks = [files[i::JOBS] for i in range(JOBS) if files[i::JOBS]]

    def one(c):
        r = sh([f'{W}/loader'], input=''.join(f'{f}\t{f}.xip\n' for f in c))
        seen = {l.split('\t')[1]: l.split('\t') for l in r.stdout.splitlines() if l.startswith(('ok\t', 'bad\t'))}
        return {f: seen[f][2] if f in seen else f'the loader stopped: {r.stderr[-200:]}' for f in c
                if f not in seen or seen[f][0] == 'bad'}
    out = {}
    with ThreadPoolExecutor(JOBS) as ex:
        for r in ex.map(one, chunks):
            out.update(r)
    return out


def kernels_of(sets):
    procs = a.procs.split(',')
    jobs, same = [], {}
    for s in sets:
        tc = toolchain(s)
        if not tc:
            continue
        if s == 'recursive_tbd':
            progs = [Tbd(part, p) for part, p in (('c', 'trisc0'), ('c', 'trisc1'), ('c', 'trisc2'), ('r', 'brisc'), ('w', 'ncrisc'))]
        else:
            progs = K.load(s, f'/ref/kernels/{s}', TREE[s])
        progs = [p for p in progs if p.p in procs and (not a.only or fnmatch.fnmatch(p.k, a.only))]
        total = len(progs)
        progs = sample(progs)
        if s != 'recursive_tbd':
            with ThreadPoolExecutor(JOBS) as ex:
                keys = list(ex.map(key, progs))
            first = {}
            for p, k in zip(progs, keys):
                same.setdefault(first.setdefault(k, p).tag, []).append(p)
            uniq = [p for k, p in first.items()]
            notes.append(f'{s}: {total} programs, {len(progs)} selected, {len(uniq)} built, {len(progs) - len(uniq)} exact duplicates')
            progs = uniq
        else:
            notes.append(f'{s}: {len(progs)} programs built')
        jobs += [(p, tc) for p in progs]
    with ThreadPoolExecutor(JOBS) as ex:
        res = list(ex.map(build, jobs))
    counts.update(p.tag.split('/')[0] for p, st, _ in res if st == 'ok')
    ok = [(p, x) for p, st, x in res if st == 'ok']
    for p, st, x in res:
        if st != 'ok':
            fail.append(f'{p.tag}: {st}: {x}')
        elif x and p.cached and exact:
            # A duplicate claims to be the same build. With GCC its cached binary shows whether that is true.
            for q in same[p.tag][1:]:
                shutil.copy(q.cached, f'{x[0]}.dup')
                tool = f'{SFPI[p.model]}/compiler/bin/riscv-tt-elf-objcopy'
                if K.sections(tool, f'{x[0]}.dup') != K.sections(tool, x[0]):
                    fail.append(f'{q.tag}: called a duplicate of {p.tag}, but its cached binary differs')
    if a.ir or not ok:
        return res
    make_loader()
    bad = load([x[0] for _, x in ok])
    for p, x in ok:
        if x[0] in bad:
            fail.append(f'{p.tag}: loader: {bad[x[0]]}')
        elif p.cached and exact and os.path.exists(p.cached + '.xip.elf'):
            # The loader's output for GCC's kernels is in the cache too: this proves the tool is tt-metal's own step.
            tool = f'{SFPI[p.model]}/compiler/bin/riscv-tt-elf-objcopy'
            shutil.copy(p.cached + '.xip.elf', f'{x[0]}.xipref')
            if K.sections(tool, f'{x[0]}.xip') != K.sections(tool, f'{x[0]}.xipref'):
                fail.append(f'{p.tag}: the loader output differs from the cached one')
    ref = [(p, x) for p, x in ok if x[2]]
    if ref:
        g, m = sum(x[2] for _, x in ref), sum(x[1] for _, x in ref)
        notes.append(f'size: {m} bytes, GCC {g} ({m / g:.3f})')
        if a.max_total and m > a.max_total * g:
            fail.append(f'total size {m / g:.3f} times GCC, limit {a.max_total}')
    for p, x in ok:
        k = f'{p.model} {p.p}'
        counts[f'programs {k}'] += 1
        counts[f'bytes {k}'] += x[1]
        if x[2]:
            counts[f'bytes {k}, GCC'] += x[2]
    if a.sizes:
        with open(a.sizes, 'w') as f:
            f.writelines(f'{p.tag}\t{x[2] or "-"}\t{x[1]}\n' for p, x in sorted(ok, key=lambda j: j[0].tag))
    if a.keep:
        for p, x in ok:
            dst = f'{a.keep}/{p.model}/{p.k}/{p.h}'
            os.makedirs(dst, exist_ok=True)
            shutil.copy(x[0], f'{dst}/{p.p}.elf')
    seen.update(x[3] for _, x in ok)
    notes.append('compilers: ' + ', '.join(f'{n} by {w}' for w, n in seen.items()))
    return res


def room(src, sources, elf):
    """None, or how far a program of tt-lab reaches into the configuration that the host writes behind it. The engine compares the .bin with that address, but only when it loads
    the program, and a .bin has no .bss. Its headers say that code, constants and .bss end at TT_<x>_L1_CODE_END_ADDR. <x> is the one whose configuration the program reads.
    (2026-12-28: a program that this check had passed was refused by the engine on the card.)"""
    used = {x for s in sources for x in re.findall(r'\*\)\s*TT_(\w+?)_L1_CONFIG_ADDR', open(f'{src}/{s}').read())}
    if not used:
        unlimited.append(os.path.basename(elf)[:-4])
        return None
    heads = ''.join(open(h).read() for h in sorted(glob.glob(f'{src}/src/*.h')))
    ends = {int(v, 16) for x in used for v in re.findall(rf'#define\s+TT_{x}_L1_CODE_END_ADDR\s+(0x[0-9a-fA-F]+)', heads)}
    if len(used) != 1 or len(ends) != 1:
        return f'the end of its memory is not clear: {sorted(used)}, {sorted(ends)}'
    b = open(elf, 'rb').read()
    at, size, n = struct.unpack_from('<I', b, 28)[0], *struct.unpack_from('<HH', b, 42)
    loads = [struct.unpack_from('<8I', b, at + i * size) for i in range(n)]
    last, end = max(l[2] + l[5] for l in loads if l[0] == 1), ends.pop()
    limits.append((end - last, os.path.basename(elf)[:-4]))
    return f'ends at {last:#x}, {last - end} bytes behind the end of its memory at {end:#x}' if last > end else None


def ttlab():
    """Every firmware program of tt-lab, through its own rules, so its own size and banned-instruction checks run."""
    tc = toolchain('ttlab')
    if not tc:
        return
    src = f'{W}/ttlab'
    shutil.copytree('/ref/models/ttlab/source', src)
    text = open(f'{src}/rules.py').read()
    rules = {}

    class Ctx:
        env = {'SFPI_PATH': tc}
        path = os.path
        host = type('H', (), {'arch': 'x86_64'})

        def rule(self, out, deps, cmd=None, **kw):
            rules[out] = (deps, cmd)
    ns = {}
    exec(text, ns)
    ns['rules'](Ctx())
    elfs = [t for t in rules if t.endswith('.elf')]
    if a.only:
        elfs = [t for t in elfs if fnmatch.fnmatch(os.path.basename(t)[:-4], a.only)]
    bins = [t[:-4] + '.bin' for t in elfs]
    missing = [b for b in bins if b not in rules]
    if missing or not elfs:
        fail.append(f'ttlab: firmware without a checked image: {missing}')
    r = sh([sys.executable, 'make.py', '-j', str(JOBS), '--env', f'SFPI_PATH={tc}', *bins], cwd=src)
    n = 0
    for t, b in zip(elfs, bins):
        name = os.path.basename(t)[:-4]
        if not os.path.exists(f'{src}/{b}'):
            fail.append(f'ttlab/{name}: did not build or failed its own checks')
            continue
        who, what = binaries.built_by(f'{src}/{t}')
        seen[what] += 1
        if who != ('clang' if clang else 'gcc'):
            fail.append(f'ttlab/{name}: compiler name: {what}')
        u = sh([f'{SFPI["ttlab"]}/compiler/bin/riscv-tt-elf-nm', '-u', f'{src}/{t}']).stdout.split()
        if u:
            fail.append(f'ttlab/{name}: undefined: {u}')
        if a.keep:
            os.makedirs(f'{a.keep}/ttlab', exist_ok=True)
            shutil.copy(f'{src}/{t}', f'{a.keep}/ttlab/{name}.elf')
        big = room(src, [d for d in rules[t][1] if d.endswith('.cpp')], f'{src}/{t}')
        if big:
            fail.append(f'ttlab/{name}: {big}')
            continue
        n += 1
    if r.returncode:
        text = (r.stdout + r.stderr).splitlines()
        errors = [l for l in text if re.search(r'undefined|error:|overflow|too large|banned|not allowed', l, re.I)]
        fail.insert(0, 'ttlab: make.py: ' + ' / '.join((errors or text[-5:])[:3])[-600:])  # first: it is the reason for the rest
    counts['ttlab'] = n
    notes.append(f'ttlab: {len(limits)} programs with a configuration behind them, room in bytes: ' + ', '.join(f'{x} {r}' for r, x in sorted(limits)))
    notes.append('ttlab: no configuration is read by ' + ', '.join(unlimited))
    notes.append(f'ttlab: {n} of {len(elfs)} firmware programs built, passed their own checks and fit in front of their configuration')


t0 = time.time()
evidence.start('v5', target='none')
sets = a.sets.split(',')
res = kernels_of([s for s in sets if s != 'ttlab'])
if 'ttlab' in sets and not a.ir:
    ttlab()
shutil.rmtree(W, ignore_errors=True)
for x in notes:
    print(x)
kinds = collections.Counter(x.split(': ')[1] for x in fail)
if fail:
    with open(f'{os.environ["OUT"]}/v5-failures.txt', 'w') as g:
        g.writelines(' '.join(x.split()) + '\n' for x in fail)
    print(f'all failures: {os.environ["OUT"]}/v5-failures.txt')
for x in fail[:15]:
    print('FAIL', x[:700])
if len(fail) > 15:
    print(f'... and {len(fail) - 15} more failures')
print(f'V5 {"FAIL: " + str(len(fail)) + " programs or steps " + str(dict(kinds)) if fail else "PASS"} in {time.time() - t0:.0f} s')
whole = a.full and not (a.only or a.ir) and set(sets) == set(SFPI) and set(a.procs.split(',')) == set(K.PROCS)
evidence.write('v5', target='none', counts=dict(counts), failures=fail, ids=['REQ-008', 'REQ-014'] if clang and whole else [],
               compilers={'test': (a.cc, dict(seen))}, notes='; '.join(notes))
sys.exit(bool(fail) or not (res or 'ttlab' in sets))
