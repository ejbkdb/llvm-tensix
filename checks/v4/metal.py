#!/usr/bin/env python3
"""V4 part (b): fixed tt-metal programs give the same bits with GCC's kernels and with those of the compiler under test.

  metal.py [--cc <compiler>] [--procs brisc,ncrisc,trisc0,trisc1,trisc2] [--only add,exp] [--card] [--tree <ttnn folder>]

--procs names the processors whose kernels the compiler under test builds. GCC builds the rest. Every kernel must name the
compiler its processor calls for. The kernel cache is empty at the start, dispatch is slow, firmware is always GCC's.

What a pass proves: 19 operations built, loaded and run by tt-metal itself give the same bytes with both compilers, on the target used.
What it does not prove: other operations or shapes, right waits between vector instructions (the simulator does not model them,
FND-005), or that GCC's answer is right.
A record names REQ-009 and REQ-014 when LLVM builds all five processors' kernels for all programs. It does not show
REQ-009 by itself: tools/trace counts that as met only if the kernel library tests (llk.py, V4a) have passed too.
"""
import argparse, collections, glob, os, re, shutil, subprocess, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, f'{HERE}/../lib')
sys.path.insert(0, f'{HERE}/../../tools/trace')
import binaries, cardstate, evidence

WHEEL = '/opt/venv/lib/python3.10/site-packages/ttnn'
SFPI = '/opt/tenstorrent/sfpi'
PROCS = ['brisc', 'ncrisc', 'trisc0', 'trisc1', 'trisc2']
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--cc', default=f'{SFPI}/compiler/bin/riscv-tt-elf-g++')
ap.add_argument('--procs', default=','.join(PROCS))
ap.add_argument('--only')
ap.add_argument('--card', action='store_true')
ap.add_argument('--tree', default=WHEEL)
a = ap.parse_args()
if a.card:
    cardstate.refuse_if_held()
t0 = time.time()
W = tempfile.mkdtemp(prefix='v4b-', dir='/tmp')
clang = 'clang' in subprocess.run([a.cc, '--version'], capture_output=True, text=True).stdout
procs = a.procs.split(',')
if set(procs) - set(PROCS):
    sys.exit(f'V4b: unknown processor in {a.procs}')
fail, state = [], {}
TARGET = 'card' if a.card else 'simulator'
evidence.start('v4b', target=TARGET)


def side(name, tree, rules, tested):
    """A tt-metal root whose compiler is our wrapper, an empty cache, and one run of all programs."""
    r = f'{W}/{name}'
    os.makedirs(f'{r}/root/runtime')
    os.makedirs(f'{r}/out')
    for f in os.listdir(tree):
        if f != 'runtime':
            os.symlink(f'{tree}/{f}', f'{r}/root/{f}')
    os.symlink(f'{tree}/runtime/hw', f'{r}/root/runtime/hw')
    s = subprocess.run([f'{HERE}/../cc/setup', f'{r}/root/runtime/sfpi', SFPI, a.cc, rules] + ([tree] if tested else []),
                       capture_output=True, text=True)
    if s.returncode:
        fail.append(f'{name}: the toolchain could not be set up: {s.stderr[-800:]}')
        return
    env = dict(os.environ, TT_METAL_HOME=f'{r}/root', TT_METAL_RUNTIME_ROOT=f'{r}/root', TT_METAL_CACHE=f'{r}/cache', HOME=r,
               TMPDIR=tempfile.mkdtemp(prefix='s', dir='/tmp'), TT_METAL_LOGS_PATH=r, PYTHONUNBUFFERED='1')
    if a.card:
        for k in ('TT_METAL_SIMULATOR', 'TT_METAL_DISABLE_SFPLOADMACRO'):
            env.pop(k, None)
        env['PROGRESS'] = os.environ.get('PROGRESS', f'{os.environ["OUT"]}/progress')
    log = collections.deque(maxlen=60)
    p = subprocess.Popen(['python3', f'{HERE}/programs.py', f'{r}/out'] + ([a.only] if a.only else []), cwd=r, env=env, text=True,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, errors='replace')
    now, ended = 'the start', False
    for line in p.stdout:
        w = line.split()
        if w[:1] == ['run'] and len(w) == 2:
            now = w[1]
        elif w[:1] in (['done'], ['end']):
            ended = w[0] == 'end'
            if a.card:
                print(name, line, end='', flush=True)
        else:
            log.append(line.rstrip())
    if p.wait() or not ended:
        why = [l for l in log if re.search('undefined reference|will not fit|overflowed by|wrapper', l)]    # what the linker says first
        err = why[:3] + [l for l in log if re.search('ERROR|rror:|TT_FATAL|TT_THROW', l)] or list(log)[-8:]
        fail.append(f'{name}: stopped in {now}: ' + ' | '.join(err)[:900])
    n = collections.Counter()
    for q in PROCS:
        # tt-metal writes each kernel as kernels/<name>/<hash>/<processor>/<processor>...elf
        fs = [f for f in glob.glob(f'{r}/cache/*/kernels/*/*/{q}/*.elf') if not f.endswith('.xip.elf')]
        want = 'clang' if clang and tested and q in procs else 'gcc'
        seen, bad = binaries.check(want, fs)
        for k, v in seen.items():
            n[q, k] += v
        fail.extend(f'{name}: {f.split("/kernels/")[1]} should be built by {want}: {w}' for f, w in bad)
        if not fs:
            fail.append(f'{name}: no kernel for {q} was built')
    state[name] = n


with open(f'{W}/rules', 'w') as f:
    f.write('@firmware * ref\n@query * ref\n@pch * both\n' + ''.join(f'* {p} test\n' for p in procs) + '* * ref\n')
sides = [('gcc', WHEEL, 'ref', False), ('test', a.tree, f'{W}/rules', True)]
th = [threading.Thread(target=side, args=s) for s in sides]
for t in th:
    t.start()
    if a.card:
        t.join()
for t in th:
    t.join()
got = {s: {f: open(f'{W}/{s}/out/{f}', 'rb').read() for f in os.listdir(f'{W}/{s}/out')} for s in ('gcc', 'test')
       if os.path.isdir(f'{W}/{s}/out')}
names = sorted(set(got.get('gcc', {})) | set(got.get('test', {})))
same = 0
for n in names:
    x, y = (got.get(s, {}).get(n) for s in ('gcc', 'test'))
    if x == y:
        same += 1
    elif x is None or y is None:
        fail.append(f'{n}: only one side has a result')
    else:
        d = sum(p != q for p, q in zip(x, y))
        fail.append(f'{n}: {d} of {len(x)} bytes differ' if len(x) == len(y) else f'{n}: another shape')
if not names:
    fail.append('no program finished')
for x in fail[:12]:
    print('FAIL', x[:1000])
for s, n in state.items():
    by = collections.Counter()
    for (q, k), v in n.items():
        by[k] += v
    print(f'V4b {s}: kernels built by ' + (', '.join(f'{k}: {v}' for k, v in by.items()) or 'none'))
print(f'V4b {"FAIL" if fail else "PASS"}: {same} of {len(names)} programs equal bit for bit, {"card" if a.card else "simulator"}, '
      f'{time.time() - t0:.0f} s')
shutil.rmtree(W, ignore_errors=True)
built = {s: {k: sum(v for (q, c), v in n.items() if c == k) for k in {c for _, c in n}} for s, n in state.items()}
evidence.write('v4b', target=TARGET, counts={'programs': len(names), 'equal': same}, failures=fail,
               ids=['REQ-009', 'REQ-014'] if clang and set(procs) == set(PROCS) and not a.only else [],
               compilers={'reference': (f'{SFPI}/compiler/bin/riscv-tt-elf-g++', built.get('gcc')), 'test': (a.cc, built.get('test'))})
sys.exit(bool(fail))
