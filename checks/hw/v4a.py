#!/usr/bin/env python3
"""The full V4a on the card, in blocks of test files, so that a run can stop, go on later, and let other jobs in between.

  v4a.py plan <run>          shows the blocks that are left and how long each will take. Uses no card
  v4a.py run <run>           runs all blocks that are left in one card session
  v4a.py baseline <run>      writes expected/llk-card.tsv from a finished run with GCC, and says how it differs from the simulator's baseline
  <run>                      a name, for example gcc-1. work/hw/v4a/<run>.json holds the files that are done

Runs on the host, like checks/hw/card. Start `run` from a worktree that nobody edits, because the job reads its checks from there for hours. A block
is a list of test files for checks/v4/llk.py --card --full --files, up to MINUTES long. A file is done when its block has ended by itself,
passed or not. After a stall (the card is then reset and proven) or a kill the whole block stays open and the next one starts; two such ends in a
row stop the run. A run belongs to one commit of the compiler and the checks, so another commit needs another name.
Before the first block and after each one, kernels/haz_070.py --state looks whether the block left cores in the unsafe state of HAZ-070, which outlives
programs and resets, and sets it back.
While work/hw/v4a/pause exists, no new block starts: the card is then free for `checks/hw/card run`.
llk.py builds a file's tests before it reports progress, and one file has 73,070. So these jobs have stall limits of their own (kind v4a-full), and
until the first block has shown the longest gap, a stall is only noticed after 30 minutes.
What a pass of every block proves is written in checks/v4/llk.py. The blocks together cover each file of expected/llk-count.tsv once.
"""
import argparse, collections, json, os, re, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../..')
HW = os.environ.get('TTLLVM_HW', os.path.abspath(f'{ROOT}/../../hw'))
OUT = os.environ.get('TTLLVM_OUT', os.path.abspath(f'{ROOT}/../../out/HW'))
QWEN = 'tt-model/qwen4-35b-a3b-tt-p150:25a29aad4626'
MINUTES = 10
FILE, TEST = 8.0, 0.055   # seconds for each file and each test, from the runs of 2026-12-27 at 21:28Z (every file) and 21:52Z (1,168 tests)


def counts():
    with open(f'{ROOT}/checks/v4/expected/llk-count.tsv') as f:
        return {n: int(c) for n, c in (l.split('\t') for l in f if l.strip())}


def seconds(tests):
    return FILE + TEST * tests


def blocks(todo):
    """Longest first, each into the first block that still has room. A file longer than a block gets one of its own."""
    out = []
    for f in sorted(todo, key=lambda f: (-todo[f], f)):
        for b in out:
            if sum(seconds(todo[x]) for x in b) + seconds(todo[f]) <= MINUTES * 60:
                b.append(f)
                break
        else:
            out.append([f])
    return out


def load(run, cc):
    path = f'{HW}/v4a/{run}.json'
    commit = subprocess.run(['git', '-C', ROOT, 'rev-parse', 'HEAD'], capture_output=True, text=True, check=True).stdout.strip()
    s = {'commit': commit, 'cc': cc, 'done': {}}
    if os.path.exists(path):
        with open(path) as f:
            s = json.load(f)
    return s, commit


def save(run, s):
    path = f'{HW}/v4a/{run}.json'
    with open(path + '.new', 'w') as f:
        json.dump(s, f, indent=1)
    os.replace(path + '.new', path)


def say(*x):
    print(time.strftime('%H:%M:%SZ', time.gmtime()), '[v4a]', *x, flush=True)


def inside(run, jobs):
    """What the session's script runs: every block that is left."""
    s, _ = load(run, None)
    n, bad, tried = counts(), 0, set()

    def state(when):
        r = subprocess.run([f'{HERE}/card', 'run', '--name', 'haz_070_state', '--kind', 'haz_070', '--check', 'haz_070_state', '--ids', 'HAZ-070', '--first', '400',
                            '--image', QWEN, '-e', 'TT_METAL_CACHE=/tmp/cache', '--log', f'{HW}/logs/{run}-state-{when}.log', '--',
                            'python3', f'{HERE}/kernels/haz_070.py', '--state'], cwd=ROOT).returncode
        with open(f'{HW}/logs/{run}-state-{when}.log') as f:
            m = re.search(r'^HAZ-070 state .*', f.read(), re.M)
        say(f'HAZ-070 {when}: exit {r}, {m[0] if m else "no result"}')
        s.setdefault('state', {})[when] = m[0] if m else f'exit {r}'
        save(run, s)

    state(f'before-{len(s["done"])}')
    while True:
        left = [b for b in blocks({f: c for f, c in n.items() if f not in s['done']}) if tuple(b) not in tried]
        if not left or bad == 2:
            say(f'{len(s["done"])} of {len(n)} files done, {bad} blocks in a row without an end')
            return
        while os.path.exists(f'{HW}/v4a/pause'):
            time.sleep(1)
        b = left[-1] if not tried else left[0]     # a short block first: it shows a mistake early
        tried.add(tuple(b))
        # The harness holds the whole list of tests in each worker, so a file with many tests gets fewer: 14 GB is the limit
        rc = subprocess.run([f'{HERE}/card', 'run', '--name', f'v4a-{run}', '--kind', 'v4a-full', '--first', '1800', '-e', f'JOBS={jobs}', '--', 'checks/hw/v4a_job.py',
                             f'{OUT}/v4a/{run}', '--card', '--full', *(['--cc', s['cc']] if s['cc'] else []), '--files', ','.join(b)], cwd=ROOT).returncode
        # 0 passed and 1 failed are results. 124 is a stall, and anything else means that llk.py did not finish.
        ended = rc in (0, 1) and all(os.path.exists(f'{OUT}/v4a/{run}/{f.replace("/", "_")[:-3]}.jsonl') for f in b)
        bad = 0 if ended else bad + 1
        if ended:
            s['done'].update({f: rc for f in b})
            save(run, s)
        say(f'block of {len(b)} files, {b[0]}: exit {rc}, {"done" if ended else "STAYS OPEN"}. {len(s["done"])} of {len(n)} files done')
        if rc == 3:
            return
        state(f'after-{len(s["done"])}-{b[0].replace("/", "_")[:-3]}')


def baseline(run):
    s, _ = load(run, None)
    n, got = counts(), {}
    if set(s['done']) != set(n) or s['cc']:
        sys.exit(f'{run} is not a finished run with GCC')
    for f in n:
        with open(f'{OUT}/v4a/{run}/{f.replace("/", "_")[:-3]}.jsonl') as o:
            r = [json.loads(l) for l in o]
        got.update({x['id']: x for x in r})
        if len({x['id'] for x in r}) != n[f]:
            sys.exit(f'{f}: {len(r)} results, expected {n[f]}')
    with open(f'{ROOT}/checks/v4/expected/llk.tsv') as f:
        sim = {l.split('\t')[0]: l.split('\t')[1] for l in f}
    os.makedirs(f'{HERE}/expected', exist_ok=True)
    with open(f'{HERE}/expected/llk-card.tsv', 'w') as f:
        for i, r in sorted(got.items()):
            if r['outcome'] != 'passed':
                f.write(f'{i}\t{r["outcome"]}\t{" ".join((r.get("reason") or "").split())[:300]}\n')
    pairs = collections.Counter((sim.get(i, 'passed'), r['outcome']) for i, r in got.items())
    print(f'{len(got)} tests, commit {s["commit"][:7]}. (simulator, card): ' + ', '.join(f'{k}: {v}' for k, v in sorted(pairs.items())))
    for i, r in sorted(got.items()):
        if r['outcome'] == 'failed':
            print('failed on the card:', i, (r.get('reason') or '')[:200].replace('\n', ' '))
    for k, v in s.get('state', {}).items():
        print(k, v)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('what', choices=['plan', 'run', 'baseline', 'inside'])
    ap.add_argument('run')
    ap.add_argument('--cc', help='the compiler under test, for llk.py. Default: GCC')
    ap.add_argument('--jobs', type=int, default=12, help='threads for building')
    a = ap.parse_args()
    if not re.fullmatch(r'[\w-]+', a.run):
        sys.exit('a run is named with letters, digits, _ and -')
    os.makedirs(f'{HW}/v4a', exist_ok=True)
    if a.what == 'inside':
        return inside(a.run, a.jobs)
    if a.what == 'baseline':
        return baseline(a.run)
    s, commit = load(a.run, a.cc)
    n = counts()
    left = blocks({f: c for f, c in n.items() if f not in s['done']})
    print(f'{a.run}: {len(s["done"])} of {len(n)} files done, {len(left)} blocks left, about {sum(seconds(n[f]) for b in left for f in b) / 60:.0f} minutes on the card')
    for i, b in enumerate(left):
        t = sum(seconds(n[f]) for f in b) / 60
        print(f'  block {i + 1}: {t:5.1f} min, {len(b):3} files, {sum(n[f] for f in b):6} tests, {b[0]}{" and others" if len(b) > 1 else ""}')
    if a.what == 'plan' or not left:
        return 0
    if (s['commit'], s['cc']) != (commit, a.cc):
        sys.exit(f'{a.run} belongs to commit {s["commit"][:7]} and compiler {s["cc"]}. Use another name for another state')
    save(a.run, s)
    script = f'{HW}/v4a/{a.run}.sh'
    with open(script, 'w') as f:
        f.write(f'checks/hw/v4a.py inside {a.run} --jobs {a.jobs}\n')
    return subprocess.run([f'{HERE}/card', 'session', script], cwd=ROOT, stdin=subprocess.DEVNULL).returncode


if __name__ == '__main__':
    sys.exit(main())
