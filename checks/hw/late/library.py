#!/usr/bin/env python3
"""Which functions of Tenstorrent's kernel library lack a wait of HAZ-001 to HAZ-017 as GCC builds them?

  library.py --out <folder> [--files a.py,b.py] [--workers 8] [--sfpi <folder>]      hours for the whole suite. No card, and nothing is run

Builds the kernels of V4a's tests with their own harness (--compile-producer), one test file after the other, and gives them to S1's
checks/hazards/kernels.py, which finds the pairs and their source lines. The binaries of a file are deleted before the next one is built: all of
them would need tens of GB. <folder>/<file>.json is written when a file is done, so a second run goes on with the rest.
It fails if a pair that GCC chose lacks its wait, if a file built nothing, or if a program could not be read.
What a pass proves: no such pair in the kernels of these tests. What it does not prove: anything about kernels that no test builds.
Covers: HAZ-001 HAZ-002 HAZ-003 HAZ-004 HAZ-005 HAZ-006 HAZ-007 HAZ-008 HAZ-009 HAZ-010 HAZ-011 HAZ-012 HAZ-013 HAZ-014 HAZ-015 HAZ-016 HAZ-017
"""
import argparse, collections, json, os, shutil, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../../..')
sys.path[:0] = [f'{HERE}/..', f'{ROOT}/tools/trace', f'{ROOT}/checks/lib']
import evidence, results
WHEEL, X = '/opt/venv/lib/python3.10/site-packages/ttnn', 'ttnn/cpp/ttnn/operations/experimental'
ROWS = {f'HAZ-{i:03}' for i in range(1, 18)}

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--out', required=True)
ap.add_argument('--files')
ap.add_argument('--workers', type=int, default=8)
ap.add_argument('--sfpi', default='/opt/tenstorrent/sfpi')
a = ap.parse_args()
OUT = os.path.abspath(a.out)
os.makedirs(OUT, exist_ok=True)
evidence.start('gcc_late_library', target='none')
GXX = f'{a.sfpi}/compiler/bin/riscv-tt-elf-g++'
print(subprocess.run([GXX, '--version'], capture_output=True, text=True).stdout.splitlines()[0])
# The same tree as checks/v4/llk.py makes. Its place stays the same, because the debug information names it.
W = f'{OUT}/tree'
shutil.rmtree(W, ignore_errors=True)
os.makedirs(f'{W}/{X}')
subprocess.run(['cp', '-r', f'{WHEEL}/tt_metal', f'{W}/tt_metal'], check=True)
for f in os.listdir(f'{WHEEL}/{X}'):
    if f != 'deepseek':
        os.symlink(f'{WHEEL}/{X}/{f}', f'{W}/{X}/{f}')
for d in (f'{WHEEL}/{X}/deepseek', '/ref/models/helpers/deepseek'):
    subprocess.run(['cp', '-r', d, f'{W}/{X}/'], check=True)
T = f'{W}/tt_metal/tt-llk/tests'
shutil.rmtree(f'{T}/sfpi', ignore_errors=True)
os.symlink(a.sfpi, f'{T}/sfpi')
with open(f'{ROOT}/checks/v4/expected/llk-count.tsv') as f:
    count = {n: int(c) for n, c in (l.split('\t') for l in f if l.strip())}
files = a.files.split(',') if a.files else sorted(count, key=lambda f: count[f])
fail = []
for i, f in enumerate(files):
    done = f'{OUT}/{f.replace("/", "_")}.json'
    if os.path.exists(done):
        continue
    t0, tmp = time.time(), f'{OUT}/build'
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.rmtree(f'{OUT}/judged', ignore_errors=True)
    os.makedirs(tmp)
    env = dict(os.environ, CHIP_ARCH='blackhole', PYTHONPATH=f'{ROOT}/checks/lib', HOME=f'{W}/home', OMP_NUM_THREADS='1', TMPDIR=tmp,
               TTLLVM_RESULTS=f'{tmp}/results.jsonl')
    env.pop('TT_METAL_SIMULATOR', None)
    env.pop('TT_METAL_DISABLE_SFPLOADMACRO', None)      # the kernels as the card gets them
    with open(f'{OUT}/{f.replace("/", "_")}.log', 'w') as log:
        subprocess.run(['/opt/llk-venv/bin/pytest', '-p', 'no:sugar', '-p', 'no:cacheprovider', '-p', 'ttllvm_pytest', '-o', 'addopts=', '-o', 'log_cli=false', '-q',
                        '-m', 'not quasar and not perf', '--compile-producer', '-n', str(min(a.workers, max(1, count.get(f, 100) // 20))), f],
                       cwd=f'{T}/python_tests', env=env, stdout=log, stderr=subprocess.STDOUT)
    t1 = time.time()
    outcome = collections.Counter(json.loads(l)['outcome'] for l in open(f'{tmp}/results.jsonl')) if os.path.exists(f'{tmp}/results.jsonl') else {}
    # kernels.py takes the names that tt-metal uses
    k = 0
    for d, _, fs in os.walk(f'{tmp}/tt-llk-build/sources'):
        for e, q in (('unpack.elf', 0), ('math.elf', 1), ('pack.elf', 2)):
            if e in fs:
                k += 1
                os.makedirs(f'{tmp}/named/{k}')
                os.link(f'{d}/{e}', f'{tmp}/named/{k}/trisc{q}.elf')
    r = subprocess.run([sys.executable, f'{ROOT}/checks/hazards/kernels.py', '--out', f'{OUT}/judged', '--judge', '--jobs', str(a.workers), f'{tmp}/named'],
                       capture_output=True, text=True)
    g = json.load(open(f'{OUT}/judged/groups.json')) if os.path.exists(f'{OUT}/judged/groups.json') else None
    bad = open(f'{OUT}/judged/errors.txt').read() if os.path.exists(f'{OUT}/judged/errors.txt') else ''
    n = sum(1 for _ in open(f'{OUT}/judged/results.jsonl')) if os.path.exists(f'{OUT}/judged/results.jsonl') else 0
    with open(done + '.new', 'w') as o:
        json.dump({'file': f, 'tests': dict(outcome), 'programs': n, 'errors': bad, 'groups': g, 'said': r.stdout[-6000:] + r.stderr[-2000:]}, o)
    os.replace(done + '.new', done)
    print(f'{i + 1}/{len(files)} {f}: {dict(outcome)}, {n} different programs, built in {t1 - t0:.0f} s, judged in {time.time() - t1:.0f} s', flush=True)
shutil.rmtree(f'{OUT}/build', ignore_errors=True)


def compiler_groups(g):
    """The groups of HAZ-001 to HAZ-017 with a half that GCC chose, or may have chosen."""
    return [x for x in g['groups'] if x['id'] in ROWS and x['origin'] != 'hand-written']


# The control: tied_wait.cc, whose missing waits show on the card (run.py). This way of looking must find them.
c = f'{OUT}/control'
shutil.rmtree(c, ignore_errors=True)
os.makedirs(f'{c}/elf')
got, _ = results.run(HERE, 'simulator', c)
shutil.copy(got['tied_wait', 'ref'][2], f'{c}/elf/trisc1.elf')
subprocess.run([sys.executable, f'{ROOT}/checks/hazards/kernels.py', '--out', f'{c}/judged', '--judge', f'{c}/elf'], capture_output=True)
seen = {x['id'] for x in compiler_groups(json.load(open(f'{c}/judged/groups.json'))) if x['certain']}
if not {'HAZ-007', 'HAZ-008', 'HAZ-009'} <= seen:
    fail.append(f'the control was not found, only {sorted(seen)}')

n, tests, found = collections.Counter(files=len(files)), collections.Counter(), collections.defaultdict(lambda: [0, 0, set(), None])
for f in files:
    with open(f'{OUT}/{f.replace("/", "_")}.json') as o:
        d = json.load(o)
    tests.update(d['tests'])
    n['programs'] += d['programs']
    if d['errors']:
        fail.append(f'{f}: programs that could not be read: {d["errors"][:300]}')
    with open(f'{T}/python_tests/{f}') as o:
        source = o.read()
    kernels = '.cpp' in source      # test_ulp_budget_diff.py tests the harness itself, on the host
    if not d['programs'] and kernels and set(d['tests']) - {'skipped'}:
        fail.append(f'{f}: built nothing')
    tested = sum(d['tests'].values())
    # The harness builds a kernel once for tests that differ only in values marked runtime(...) (llk_pytest_plugin.py, "identical ELFs")
    if 'runtime(' in source and tested < count[f]:
        n['tests_that_share_a_kernel'] += count[f] - tested
    elif tested != count[f]:
        fail.append(f'{f}: {tested} tests, expected {count[f]}')
    for x in compiler_groups(d['groups']):
        src = [s[0] if s else ['?', '?'] for s in x['example']['src']]
        k = x['id'], x['example']['first'].split(' ')[0], x['example']['second'].split(' ')[0], *[f'{a}  {b.split("/tree/")[-1]}' for a, b in src]
        v = found[k]
        v[0] += x['certain']
        v[1] += x['possible']
        v[2].add(f)
        v[3] = v[3] or x
with open(f'{OUT}/found.json', 'w') as o:
    json.dump([{'pair': k, 'certain': v[0], 'possible': v[1], 'files': sorted(v[2]), 'example': v[3]} for k, v in sorted(found.items())], o, indent=1)
for k, v in sorted(found.items()):
    line = f'{k[0]}: {k[1]} at {k[3]}, then {k[2]} at {k[4]}: {v[0]} certain, {v[1]} possible, {len(v[2])} test files, e.g. {min(v[2])}'
    print(line)
    if v[0]:
        fail.append(line)
for x in fail:
    print('FAIL', x[:600])
print(f'Library {"FAIL" if fail else "PASS"}: {dict(n)}, tests {dict(tests)}, {len(found)} pairs with a half that GCC chose, {sum(1 for v in found.values() if v[0])} of them certain')
evidence.write('gcc_late_library', target='none', seed=1, counts=dict(n, pairs_certain=sum(1 for v in found.values() if v[0]), **{f'tests_{k}': v for k, v in tests.items()}), failures=fail, ids=sorted(ROWS),
               notes='compile only, nothing was run', compilers={'reference': (GXX, [got['tied_wait', 'ref'][2]])})
sys.exit(bool(fail))
