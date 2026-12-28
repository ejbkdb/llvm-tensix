#!/usr/bin/env python3
"""V4 part (a): Tenstorrent's kernel library tests, on the simulator or the card.

  llk.py [--cc <compiler>] [--quick|--full] [--files a,b] [--out dir] [--card] [--record]

Without --cc, GCC is the compiler under test and every result must equal the recorded one. With a clang, every test that
passes with GCC must pass. The simulator and the card each have a list of the tests that do not pass with GCC there, with the
reason: expected/llk.tsv and ../hw/expected/llk-card.tsv. judge.py holds the rule. expected/llk-count.tsv has the number of tests in
each file: a test that disappears is a failure. --record writes the simulator's list and the numbers, and needs neither to exist.
--full includes the tests marked nightly and accuracy: the main vector sweeps are among them. Only `perf` (timing) and
`quasar` (another chip) are left out.

What a pass proves: Tenstorrent's tests of its kernel library give the right numbers with kernels from this compiler, on the target used,
wherever they do with GCC.
What it does not prove: tests that fail or are skipped with GCC. On the simulator, that waits between vector instructions are right:
it does not model them (FND-005). Speed. With --quick, single operations: it takes 24 tests of each
file, and a wrong absolute value in the kernel library went unseen, which --full finds (checks/H0/negative.sh).
Evidence covers REQ-009 (the other half is metal.py) and REQ-014 for a full run with LLVM.
"""
import argparse, collections, json, os, re, shutil, subprocess, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, f'{HERE}/../lib')
sys.path.insert(0, f'{HERE}/../../tools/trace')
import binaries, cardstate, evidence, judge

WHEEL = '/opt/venv/lib/python3.10/site-packages/ttnn'
SFPI = '/opt/tenstorrent/sfpi'
PYTEST = '/opt/llk-venv/bin/pytest'
QUICK = judge.QUICK

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--cc', default=f'{SFPI}/compiler/bin/riscv-tt-elf-g++')
ap.add_argument('--rules', default='test')
ap.add_argument('--quick', action='store_true')
ap.add_argument('--full', action='store_true')
ap.add_argument('--files')
ap.add_argument('--card', action='store_true')
ap.add_argument('--record', action='store_true')
ap.add_argument('--tree', default=f'{WHEEL}/tt_metal', help='another tt_metal tree, for the tests of this check')
ap.add_argument('--jobs', type=int, default=int(os.environ.get('JOBS', 32)))
a = ap.parse_args()
if a.record and a.card:
    ap.error('--record writes the simulator\'s list. The card\'s comes from checks/hw/v4a.py baseline')
if a.card:
    cardstate.refuse_if_held()
clang = 'clang' in subprocess.run([a.cc, '--version'], capture_output=True, text=True).stdout
OUT = os.environ['OUT']
TARGET = 'card' if a.card else 'simulator'
if not a.record:
    evidence.start('v4a', target=TARGET)
os.makedirs(OUT, exist_ok=True)
W = tempfile.mkdtemp(prefix='v4-llk-', dir=OUT)  # fresh every time, so nothing built earlier can be reused
subprocess.run(['cp', '-r', a.tree, f'{W}/tt_metal'], check=True)
# The wheel lacks the headers of one test. container/setup.sh takes them from the user's tt-metal checkout.
X = 'ttnn/cpp/ttnn/operations/experimental'
os.makedirs(f'{W}/{X}')
for f in os.listdir(f'{WHEEL}/{X}'):
    os.symlink(f'{WHEEL}/{X}/{f}', f'{W}/{X}/{f}')
os.unlink(f'{W}/{X}/deepseek')
subprocess.run(['cp', '-r', f'{WHEEL}/{X}/deepseek', f'{W}/{X}/'], check=True)
subprocess.run(['cp', '-r', '/ref/models/helpers/deepseek', f'{W}/{X}/'], check=True)
subprocess.run([f'{HERE}/../cc/setup', f'{W}/sfpi', SFPI, a.cc, a.rules], check=True)
T = f'{W}/tt_metal/tt-llk/tests'
shutil.rmtree(f'{T}/sfpi', ignore_errors=True)
os.symlink(f'{W}/sfpi', f'{T}/sfpi')
P = f'{T}/python_tests'

env = dict(os.environ, CHIP_ARCH='blackhole', PYTHONPATH=f'{HERE}/../lib', HOME=f'{W}/home', PYTHONUNBUFFERED='1',
           OMP_NUM_THREADS='1')  # the harness does this for its workers only. Alone, torch starts a thread per host processor
base = [PYTEST, '-p', 'no:sugar', '-p', 'no:cacheprovider', '-p', 'ttllvm_pytest', '-o', 'addopts=', '-o', 'log_cli=false',
        '-q', '-m', 'not quasar and not perf', '-s']  # -s: the simulator's last words are lost in pytest's own capture
if a.card:
    env['TTLLVM_PROGRESS'] = os.environ.get('PROGRESS', f'{OUT}/progress')
    env.pop('TT_METAL_SIMULATOR', None)
    env.pop('TT_METAL_DISABLE_SFPLOADMACRO', None)
else:
    base += ['--run-simulator', '--timeout', '600']
if a.quick:
    env['TTLLVM_SAMPLE'] = str(QUICK)


# While recording, the numbers only say how to share out the threads, so they may be old or missing. Nobody has to write one by hand.
counts = judge.counts() if not a.record or os.path.exists(judge.COUNTS) else {}
files = sorted([f for f in os.listdir(P) if re.fullmatch(r'test_\w+\.py', f)] + [f'accuracy/{f}' for f in
               os.listdir(f'{P}/accuracy') if f.startswith('test_')])
if a.files:
    files = a.files.split(',')
elif not a.record and set(files) != set(counts):
    sys.exit(f'V4a FAIL: the test files changed: {sorted(set(files) ^ set(counts))}')
files.sort(key=lambda f: -counts.get(f, 1000))

free, cv = a.jobs, threading.Condition()
card = threading.Lock()  # on the card one file runs at a time, while the binaries of the next ones are built
results, notes, compilers = {}, [], collections.Counter()


def run(f):
    global free
    n = min(QUICK, counts.get(f, 1000)) if a.quick else counts.get(f, 1000)
    w = max(1, min(a.jobs, n // 40, 32))
    # Each worker holds the whole list of tests. test_math_matmul.py has 70,000: 16 GB in all, so nothing else runs beside it.
    share = a.jobs if n > 20000 else w
    with cv:
        cv.wait_for(lambda: free >= share)
        free -= share
    tag = f.replace('/', '_')[:-3]
    # The simulator puts a socket here, and a socket path has at most 107 characters. This is the container's own /tmp.
    tmp, res = tempfile.mkdtemp(prefix='llk', dir='/tmp'), f'{W}/{tag}.jsonl'
    e = dict(env, TMPDIR=tmp, TTLLVM_RESULTS=res)
    cmd = base + ([] if a.card else ['--forked'] + (['-n', str(w), '--maxschedchunk=50'] if w > 1 else [])) + [f]
    # The suite's plugin deletes and writes files in its working folder, so two processes in one folder disturb each other.
    own = f'{T}/python_tests_{tag}'
    shutil.copytree(P, own)
    t = time.time()
    with open(f'{W}/{tag}.log', 'w') as log:
        if a.card:
            # No progress from here: it would hide a stall on the card. A test that does not build fails again below, with its reason.
            quiet = {k: v for k, v in e.items() if k != 'TTLLVM_PROGRESS'}
            subprocess.run(base + ['--compile-producer', '-n', str(w), f], cwd=own, stdout=log, stderr=subprocess.STDOUT,
                           env=dict(quiet, TTLLVM_RESULTS=f'{tmp}/built.jsonl'))
            with cv:
                free += share
                cv.notify_all()
            share = 0
            card.acquire()
            t = time.time()
            cmd = base + ['--compile-consumer', f]
        rc = subprocess.run(cmd, cwd=own, env=e, stdout=None if a.card else log, stderr=subprocess.STDOUT).returncode
        if a.card:
            card.release()
    r = [json.loads(l) for l in open(res)] if os.path.exists(res) else []
    seen, bad = binaries.check('clang' if clang else 'gcc', [f'{tmp}/tt-llk-build'])
    shutil.rmtree(tmp, ignore_errors=True)  # a whole sweep of binaries is tens of GB
    with cv:
        for x in r:
            results[x['id']] = x
        compilers.update(seen)
        notes.extend(f'{f}: {p}: {who}' for p, who in bad)
        if rc not in (0, 1) and not (rc == 5 and not r):
            notes.append(f'{f}: pytest ended with {rc}, see {W}/{tag}.log')
        free += share
        cv.notify_all()
    print(f'{f}: {dict(collections.Counter(x["outcome"] for x in r))} in {time.time() - t:.0f} s ' +
          ('on the card' if a.card else f'with {w} workers'), flush=True)


threads = [threading.Thread(target=run, args=(f,)) for f in files]
for t in threads:
    t.start()
for t in threads:
    t.join()

got = collections.Counter(i.split('::')[0] for i in results)
blank = [i for i, r in results.items() if r['outcome'] != 'passed' and (not r.get('reason') or 'CRASHED' in r['reason'])]
if blank:
    notes.append(f'{len(blank)} tests did not pass and gave no reason, for example {blank[0]}')
if not any(r['outcome'] == 'passed' for r in results.values()):
    notes.append('no test passed')
if a.record:
    if not clang and not a.files and not a.quick and not notes:
        os.makedirs(f'{HERE}/expected', exist_ok=True)
        with open(f'{HERE}/expected/llk-count.tsv', 'w') as f:
            f.writelines(f'{x}\t{got[x]}\n' for x in sorted(files))
        with open(f'{HERE}/expected/llk.tsv', 'w') as f:
            for i in sorted(results):
                r = results[i]
                if r['outcome'] != 'passed':
                    f.write(f'{i}\t{r["outcome"]}\t{" ".join(r["reason"].split())}\n')
    else:
        notes.append('nothing recorded: --record needs a clean full run with GCC')

fail, better = notes, []
if not a.record:
    f, better = judge.judge(results, files, judge.known(TARGET), counts, QUICK if a.quick else 0, clang, a.card)
    fail = notes + f
total = collections.Counter(r['outcome'] for r in results.values())
print(f'V4a {dict(total)}; binaries: {dict(compilers)}')
for x in fail[:12]:
    print('FAIL', x[:400])
for x in better[:12]:
    print('LOOK', x[:400])
if better:
    print(f'V4a: {len(better)} tests get further than with GCC. That is no failure, but look at them')
with open(f'{W}/failures.txt', 'w') as f:
    f.writelines(x + '\n' for x in fail)
if a.record and not fail:
    print(f'V4a: recorded {len(results)} results as the baseline. This is not a check: run it again without --record.')
print(f'V4a {"FAIL: " + str(len(fail)) + " problems, logs in " + W if fail else "PASS"}')
if not a.record:
    evidence.write('v4a', target=TARGET, counts={'tests': len(results), 'pass_unlike_gcc': len(better), **total}, failures=fail,
                   ids=['REQ-009', 'REQ-014'] if clang and a.full and not a.files else [],
                   compilers={'reference': (f'{SFPI}/compiler/bin/riscv-tt-elf-g++', None), 'test': (a.cc, dict(compilers))},
                   notes='the reference results are those recorded in ' + os.path.relpath(judge.LISTS[TARGET], f'{HERE}/../..'))
if not fail:
    shutil.rmtree(W, ignore_errors=True)
sys.exit(bool(fail))
