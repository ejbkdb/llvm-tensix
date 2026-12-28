#!/usr/bin/env python3
"""V3: the same vector program built by GCC and by the compiler under test gives the same bits in every defined lane.

  run.py [programs folder] [--cc <compiler>] [--seed n] [--card] [--expect expect.py] [--ref-args '...'] [--test-args '...']

A folder (default checks/v3/programs) holds, for each program <name>:
  <name>.cc     defines `void program()`. dst_reg[0..31] is its input, 32 vectors of 32 lanes. Results go to
                dst_reg[32..63], and to the input tile if it wants. All loads and stores of 32 bits are raw words.
  <name>.ll     optional LLVM IR with the same `program`. The compiler under test then builds this and GCC builds <name>.cc.
  <name>.in     optional input, 1,024 little-endian words, vector by vector. Without it the words come from --seed.
  <name>.undef  optional, lines `<vector 0..63> <lanes in hex>`: lanes with no defined value. They are left out.
A lane left disabled when the program ends is also a difference: the caller expects all lanes on.
--expect checks both compilers' results against Python functions too, so that two equal wrong answers show.
Every difference is printed with its seed, and the program folder and results are kept.

What a pass proves: for these programs and this input, both compilers leave the same bits in all 64 vectors, on the target used.
With --expect, that they are also what the program means.
What it does not prove: other inputs or programs; that waits between vector instructions are right when run on the simulator, which
does not model them (FND-005): with every wait removed the 20 programs still pass, see checks/H0/negative.sh.
Evidence covers the IDs that programs name in a comment `// Covers: MSK-001, INS-SFPMAD`, for each program that agrees.
"""
import argparse, collections, hashlib, importlib.util, json, os, re, shlex, shutil, struct, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, f'{HERE}/../lib')
sys.path.insert(0, f'{HERE}/../../tools/trace')
import binaries, cardstate, evidence

WHEEL = '/opt/venv/lib/python3.10/site-packages/ttnn'
SFPI = '/opt/tenstorrent/sfpi'
BIN = f'{SFPI}/compiler/bin/riscv-tt-elf-'
GXX = BIN + 'g++'
PY = '/opt/llk-venv/bin/python3'
GROUP = 64  # programs in one math program

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('programs', nargs='?', default=f'{HERE}/programs')
ap.add_argument('--cc', default=GXX)
ap.add_argument('--seed', type=int, default=1)
ap.add_argument('--opt', default='-O2')
ap.add_argument('--ref-args', default='')
ap.add_argument('--test-args', default='')
ap.add_argument('--expect')
ap.add_argument('--card', action='store_true')
ap.add_argument('--jobs', type=int, default=int(os.environ.get('JOBS', 32)))
ap.add_argument('--limit', type=int, default=120, help='seconds one program may take on the simulator')
a = ap.parse_args()
if a.card:
    cardstate.refuse_if_held()
t0 = time.time()
OUT = os.environ['OUT']
TARGET = 'card' if a.card else 'simulator'
evidence.start('v3', target=TARGET)
W = tempfile.mkdtemp(prefix='v3-')
T = f'{WHEEL}/tt_metal/tt-llk/tests'
L = f'{WHEEL}/tt_metal/tt-llk/tt_llk_blackhole'
fail = []


def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, errors='replace', **kw)


def must(cmd, **kw):
    r = sh(cmd, **kw)
    if r.returncode:
        sys.exit(f'V3: the driver does not build: {shlex.join(cmd)[-300:]}\n{r.stderr[-2500:]}')


clang = 'clang' in sh([a.cc, '--version']).stdout
must([f'{HERE}/../cc/setup', f'{W}/sfpi', SFPI, a.cc, 'test'])
conf = dict(l.split('=', 1) for l in open(f'{W}/sfpi/cc.conf').read().splitlines())
TEST = [a.cc] + shlex.split(shlex.split(conf['TEST_ARGS'])[0] if shlex.split(conf['TEST_ARGS']) else '')
CXX = ['-std=c++17', '-ftt-nttp', '-ftt-constinit', '-ftt-consteval', '-ftt-no-dyninit', '-ffast-math', '-fno-finite-math-only',
       '-fsigned-zeros', '-fno-associative-math', '-fno-exceptions', '-fno-rtti', '-fno-use-cxa-atexit']


def inc(sfpi):
    m = f'{WHEEL}/tt_metal'
    return [f'-I{d}' for d in (f'{HERE}/driver', f'{sfpi}/include', L, f'{L}/llk_lib', f'{L}/common/inc', f'{L}/common/inc/sfpu',
            f'{m}/tt-llk/common', f'{m}/tt-llk/tools/include', f'{m}/hw/inc', f'{T}/firmware/riscv/common', f'{T}/helpers/include',
            f'{m}/hostdevcommon/api', f'{m}/hw/inc/internal/tt-1xx/blackhole', f'{m}/hw/ckernels/blackhole/metal/llk_api',
            f'{m}/hw/ckernels/blackhole/metal/llk_api/llk_sfpu', f'{T}/helpers/src')]


DEFS = ['-DTENSIX_FIRMWARE', '-DENV_LLK_INFRA', '-DKERNEL_BUILD', '-DARCH_BLACKHOLE', '-DLLK_BOOT_MODE_BRISC'] + \
       ([] if a.card else ['-DTT_METAL_TTSIM', '-DDISABLE_SFPLOADMACRO'])


def driver():
    """The fixed part, by GCC. The math program gets its own, larger piece of memory: many programs share one image."""
    ld = open(f'{T}/helpers/ld/memory.blackhole.ld').read()
    old = 'TRISC1_CODE             : ORIGIN = ORIGIN(TRISC0_LOADER_INIT_MEM) + LENGTH(TRISC0_LOADER_INIT_MEM), LENGTH = 16K'
    if ld.count(old) != 1:
        sys.exit('V3: the memory layout of the kernel library tests changed')
    with open(f'{W}/memory.ld', 'w') as f:
        f.write(ld.replace(old, 'TRISC1_CODE             : ORIGIN = 0x100000, LENGTH = 256K'))
    base = [GXX, '-O3', *CXX, *inc(SFPI), *DEFS]
    link = ['-nostdlib', '-nostartfiles', '-Wl,-z,max-page-size=16', '-Wl,-z,common-page-size=16', f'-T{W}/memory.ld']
    lds = f'{T}/helpers/ld'
    with open(f'{W}/driver.cpp', 'w') as f:
        f.write(f'#include "{HERE}/driver/driver.cpp"\n#include <trisc.cpp>\n')
    cmds = [[*base, '-mcpu=tt-bh', *link, f'-T{lds}/brisc.ld', f'-T{lds}/sections.ld', '-o', f'{W}/brisc.elf',
             f'{T}/helpers/src/brisc.cpp']]
    for i, n in enumerate(('unpack', 'math', 'pack')):
        c = [*base, '-mcpu=tt-bh-tensix', f'-DCOMPILE_FOR_TRISC={i}', f'-DLLK_TRISC_{n.upper()}', '-DRUNTIME_FORMATS', f'{W}/driver.cpp']
        cmds.append(c + (['-c', '-o', f'{W}/math.o'] if n == 'math' else
                         [*link, f'-T{lds}/{n}.ld', f'-T{lds}/sections.ld', '-lc', '-lgcc', '-o', f'{W}/{n}.elf']))
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(must, cmds))
    return link + [f'-T{lds}/math.ld', f'-T{lds}/sections.ld']


names = sorted(f[:-3] for f in os.listdir(a.programs) if f.endswith('.cc'))
if not names:
    sys.exit(f'V3 FAIL: no programs in {a.programs}')


def words(name):
    """Input for a program: ordinary and special floats, small and any integers. Same words for both compilers."""
    p = f'{a.programs}/{name}.in'
    if os.path.exists(p):
        x = np.fromfile(p, '<u4')
        if len(x) != 1024:
            sys.exit(f'V3: {p} holds {len(x)} words, not 1024')
        return x
    r = np.random.default_rng([a.seed, int.from_bytes(hashlib.sha256(name.encode()).digest()[:4], 'little')])
    special = np.array([0, 0x80000000, 0x7f800000, 0xff800000, 0x7fc00000, 1, 0x80000001, 0x007fffff, 0x00800000, 0x7f7fffff,
                        0xff7fffff, 0x3f800000, 0xbf800000, 0x7fffffff, 0xffffffff], np.uint32)
    k = r.integers(0, 10, 1024)
    x = r.normal(0, 4, 1024).astype(np.float32).view(np.uint32)
    x = np.where(k == 5, (r.integers(1, 255, 1024) << 23 | r.integers(0, 1 << 23, 1024) | r.integers(0, 2, 1024) << 31).astype(np.uint32), x)
    x = np.where(k == 6, r.integers(-100, 100, 1024).astype(np.int32).view(np.uint32), x)
    x = np.where(k == 7, r.integers(0, 1 << 32, 1024, dtype=np.uint32), x)
    return np.where(k >= 8, special[r.integers(0, len(special), 1024)], x).astype(np.uint32)


# Vector v, lane l is at row 4*(v/2) + l/8, column 2*(l%8) + (v odd). A tile in memory is 64 rows of 16.
v, l = np.divmod(np.arange(1024), 32)
PLACE = (4 * (v // 2) + l // 8) * 16 + 2 * (l % 8) + v % 2


def tile(x):
    t = np.empty(1024, np.uint32)
    t[PLACE] = x
    return t


def build(side, name):
    """One program to an object with a single global symbol. Everything else in it is private, so that inline functions are
    never shared with the driver or with the other compiler."""
    d = f'{W}/{side}'
    src, cc, extra = f'{a.programs}/{name}.cc', [GXX], shlex.split(a.ref_args)
    lang = [*CXX, *inc(SFPI), '-include', f'{HERE}/driver/program.h']
    if side == 'test':
        cc, extra, lang = TEST, shlex.split(a.test_args), [*CXX, *inc(f'{W}/sfpi'), '-include', f'{HERE}/driver/program.h']
        if clang and os.path.exists(src[:-2] + 'll'):
            src, lang = src[:-2] + 'll', []
    r = sh([*cc, a.opt, '-mcpu=tt-bh-tensix', *lang, *(DEFS + ['-DCOMPILE_FOR_TRISC=1', '-DLLK_TRISC_MATH'] if lang else []), '-w',
            *extra, '-c', '-o', f'{d}/{name}.raw.o', src])
    if r.returncode:
        return ' '.join([x for x in r.stderr.splitlines() if 'error' in x.lower()][:3] or [r.stderr[-300:]])[:500]
    who, what = binaries.built_by(f'{d}/{name}.raw.o')
    if who != ('clang' if side == 'test' and clang else 'gcc'):
        return f'built by the wrong compiler: {what}'
    sym = f'program_{names.index(name)}'
    for c in ([BIN + 'ld', '-r', '--force-group-allocation', '-o', f'{d}/{name}.one.o', f'{d}/{name}.raw.o'],
              [BIN + 'objcopy', '--redefine-sym', f'program={sym}', f'{d}/{name}.one.o'],
              [BIN + 'objcopy', '--keep-global-symbol', sym, f'{d}/{name}.one.o', f'{d}/{name}.o']):
        r = sh(c)
        if r.returncode:
            return r.stderr[-300:]


def group(side, k, part, link):
    """Link up to GROUP programs behind the driver's math part."""
    t = f'{W}/{side}/table{k}'
    # In .text: the test loader loads that section, but not l1_data.
    with open(t + '.s', 'w') as f:
        f.write('.section .text.v3_programs\n.balign 4\n.globl v3_programs\nv3_programs:\n' +
                ''.join(f'.word program_{names.index(n)}\n' for n in part))
    must([GXX, '-mcpu=tt-bh-tensix', '-c', '-o', t + '.o', t + '.s'])
    r = sh([GXX, '-mcpu=tt-bh-tensix', *link, f'{W}/math.o', t + '.o', *[f'{W}/{side}/{n}.o' for n in part], '-lc', '-lgcc', '-o',
            f'{W}/{side}/math{k}.elf'])
    return r.stderr[-600:] if r.returncode else None


status = {'ref': {}, 'test': {}}


def run(side, k, part):
    """Run one group. If the simulator stops at a program, note why and go on behind it with a new one."""
    todo = list(part)
    index = {n: i for i, n in enumerate(part)}
    while todo:
        tmp = tempfile.mkdtemp(prefix='v3s', dir='/tmp')  # the simulator's socket path must be short
        with open(f'{tmp}/job', 'w') as f:
            json.dump({'elfs': W, 'limit': None if a.card else a.limit, 'sim': None if a.card else os.environ['TT_METAL_SIMULATOR'],
                       'progress': os.environ.get('PROGRESS', f'{OUT}/progress') if a.card else None,
                       'groups': [{'math': f'{W}/{side}/math{k}.elf',
                                   'programs': [[n, f'{W}/in/{n}', f'{W}/{side}/{n}.out', index[n]] for n in todo]}]}, f)
        env = dict(os.environ, TMPDIR=tmp)
        if a.card:
            env.pop('TT_METAL_SIMULATOR', None)
        p = subprocess.Popen([PY, f'{HERE}/step.py', f'{tmp}/job'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             errors='replace', env=env)
        now, log, ended = None, collections.deque(maxlen=40), False
        for line in p.stdout:
            w = line.split()
            if a.card:
                print(side, line, end='', flush=True)
            if len(w) == 2 and w[0] == 'run' and w[1] in index:
                now = w[1]
            elif len(w) == 2 and w[0] == 'ok' and w[1] in index:
                status[side][w[1]] = 'ok'
                now = None
            elif line == 'end\n':
                ended = True
            else:
                log.append(line.strip())
        p.wait()
        shutil.rmtree(tmp, ignore_errors=True)
        done = [n for n in todo if n in status[side]]
        if ended and len(done) == len(todo):
            return
        why = next((x for x in log if 'ERROR' in x or x.startswith('stuck')), ' | '.join(list(log)[-3:]))
        if now is None:
            fail.append(f'{side} group {k}: the run ended outside any program: {why[:400]}')
            return
        status[side][now] = why[:400]
        todo = [n for n in todo if n not in status[side]]


link = driver()
for d in ('ref', 'test', 'in'):
    os.mkdir(f'{W}/{d}')
rng = np.random.default_rng([a.seed, 99])
inputs = {}
for n in names:
    inputs[n] = words(n)
    fill = np.arange(1024, dtype=np.uint32) | 0xA5A50000
    stat = rng.integers(0, 1 << 32, 1024, dtype=np.uint32)
    np.concatenate([tile(inputs[n]), tile(fill), tile(stat)]).astype('<u4').tofile(f'{W}/in/{n}')
with ThreadPoolExecutor(a.jobs) as ex:
    both = [(s, n) for n in names for s in ('ref', 'test')]
    for (s, n), err in zip(both, ex.map(lambda x: build(*x), both)):
        if err:
            status[s][n] = f'does not build: {err}'
groups = [(s, k, p) for s in ('ref', 'test') for k, p in enumerate(
          [g[i:i + GROUP] for g in [[n for n in names if n not in status[s]]] for i in range(0, len(g), GROUP)])]
with ThreadPoolExecutor(a.jobs) as ex:
    for (s, k, p), err in zip(groups, ex.map(lambda g: group(*g, link), groups)):
        if not err:
            continue
        # One program with an undefined name must not hide the results of the others. Each is linked alone, and
        # those that fail are taken out.
        for i, n in enumerate(list(p)):
            if alone := group(s, f'{k}_{i}', [n], link):
                status[s][n] = 'does not link: ' + ' '.join(alone.split())
                p.remove(n)
        if p and (err := group(s, k, p, link)):
            sys.exit(f'V3 FAIL: {s} group {k} does not link, but each of its programs does alone: {err}')
groups = [g for g in groups if g[2]]
tb = time.time()
with ThreadPoolExecutor(1 if a.card else a.jobs) as ex:
    list(ex.map(lambda g: run(*g), groups))

expect = {}
if a.expect:
    spec = importlib.util.spec_from_file_location('expect', a.expect)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    expect = mod.EXPECT
    if set(expect) != set(names):
        fail.append(f'{a.expect} and the programs differ: {sorted(set(expect) ^ set(names))}')


def result(side, n):
    x = np.fromfile(f'{W}/{side}/{n}.out', '<u4').reshape(3, 1024)
    return np.concatenate([x[0][PLACE], x[1][PLACE]]).reshape(64, 32), x[2][PLACE].reshape(32, 32)[8]


def flt(w):
    return f'{int(w):08x} ({struct.unpack("<f", struct.pack("<I", int(w)))[0]:g})'


bad = set()
for n in names:
    st = [status[s].get(n, 'did not run') for s in ('ref', 'test')]
    if st != ['ok', 'ok']:
        bad.add(n)
        fail.append(f'{n}: GCC: {st[0]}; under test: {st[1]}')
        continue
    (r, rm), (x, xm) = result('ref', n), result('test', n)
    mask = np.ones((64, 32), bool)
    if os.path.exists(f'{a.programs}/{n}.undef'):
        for line in open(f'{a.programs}/{n}.undef'):
            vec, lanes = line.split()
            mask[int(vec)] &= np.array([not int(lanes, 16) >> i & 1 for i in range(32)])
    for who, m in (('GCC', rm), ('under test', xm)):
        if not (m == 1).all():
            bad.add(n)
            fail.append(f'{n}: {who}: lanes left disabled: {[int(i) for i in np.flatnonzero(m != 1)]}')
    d = np.argwhere((r != x) & mask)
    if len(d):
        bad.add(n)
        vec, lane = d[0]
        fail.append(f'{n} (seed {a.seed}): {len(d)} lanes differ, first dst_reg[{vec}] lane {lane}: GCC {flt(r[vec, lane])}, '
                    f'under test {flt(x[vec, lane])}')
    if n in expect:
        want = expect[n](inputs[n].reshape(32, 32))
        for who, got in (('GCC', r), ('under test', x)):
            d = [(k, int(i)) for k, w in want.items() for i in np.flatnonzero(np.asarray(w, np.uint32) != got[k])]
            if d:
                bad.add(n)
                k, i = d[0]
                fail.append(f'{n}: {who}: {len(d)} lanes are not what the program means, first dst_reg[{k}] lane {i}: got '
                            f'{flt(got[k, i])}, want {flt(np.asarray(want[k], np.uint32)[i])}')
for x in fail[:15]:
    print('FAIL', x)
if len(fail) > 15:
    print(f'... and {len(fail) - 15} more failures. All of them: failures.txt in the folder named below')
built = {s: collections.Counter(binaries.built_by(f'{W}/{s}/{n}.raw.o')[1] for n in names if status[s].get(n) == 'ok') for s in ('ref', 'test')}
who = ', '.join(sorted(built['ref'] | built['test']))
ids = {i for n in names if n not in bad for l in re.findall(r'// Covers:(.*)', open(f'{a.programs}/{n}.cc').read()) for i in re.findall(r'[A-Z]{3}-[\w.-]+', l)}
print(f'V3: {len(names) - len(bad)} of {len(names)} programs agree, seed {a.seed}, {"card" if a.card else "simulator"}, built by {who}')
if fail:
    keep = tempfile.mkdtemp(prefix='v3-fail-', dir=OUT)
    for n in bad:
        for f in os.listdir(a.programs):
            if f.rsplit('.', 1)[0] == n:
                shutil.copy(f'{a.programs}/{f}', keep)
        inputs[n].astype('<u4').tofile(f'{keep}/{n}.in')
        for s in ('ref', 'test'):
            for e in ('raw.o', 'out'):
                if os.path.exists(f'{W}/{s}/{n}.{e}'):
                    shutil.copy(f'{W}/{s}/{n}.{e}', f'{keep}/{n}.{s}.{e}')
    with open(f'{keep}/failures.txt', 'w') as f:
        f.writelines(x + '\n' for x in fail)
    print(f'programs, inputs and results of the failures are in {keep}')
shutil.rmtree(W, ignore_errors=True)
print(f'V3 {"FAIL" if fail else "PASS"} in {time.time() - t0:.0f} s ({tb - t0:.0f} s building)')
evidence.write('v3', target=TARGET, seed=a.seed, counts={'programs': len(names), 'agree': len(names) - len(bad)}, failures=fail, ids=ids,
               compilers={'reference': (GXX, built['ref']), 'test': (a.cc, built['test'])})
sys.exit(bool(fail))
