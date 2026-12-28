#!/usr/bin/env python3
"""Tests of V4a's rule (judge.py), without running a kernel.

  test_judge.py                                    each way a test can end, on both targets
  test_judge.py --replay <folder> --target card    a recorded run with GCC: all .jsonl files that llk.py wrote, one for each file of tests
      --quick                                      the recorded run was one of llk.py --quick

The replay judges the run as it is, which must pass, and then again with one fault planted at a time, each of which must be found and named.
A pass proves that V4a excuses only what GCC does not do either on the same target, and that a lost test is noticed.
It does not prove that the recorded run itself was right.
"""
import argparse, glob, json, sys
import judge

FAILS = {'outcome': 'failed', 'reason': 'AssertionError: planted'}
SIM = {'outcome': 'failed', 'reason': 'ERROR: UnsupportedFunctionality: tensix_cfg_wr32'}
SKIP = {'outcome': 'skipped', 'reason': 'Skipped: not supported'}
XFAIL = {'outcome': 'skipped', 'reason': 'AssertionError: as Tenstorrent expects'}
NOTRUN = {'outcome': 'skipped', 'reason': '_pytest.outcomes.XFailed: [NOTRUN] not ready'}
NOBUILD = {'outcome': 'failed', 'reason': "does not build: ld: math.elf section `.text' will not fit in region `TRISC1_CODE'"}
PASS = {'outcome': 'passed'}
LLVM, GCC = True, False
# (in the target's list, result, compiler, target): 'ok', 'look' (passes, unlike GCC) or 'fail'
CASES = [
    (None, PASS, LLVM, 'card', 'ok'), (None, FAILS, LLVM, 'card', 'fail'), (None, SKIP, LLVM, 'card', 'fail'),
    (None, XFAIL, LLVM, 'card', 'fail'), (None, SIM, LLVM, 'card', 'fail'),
    (SKIP, SKIP, LLVM, 'card', 'ok'), (SKIP, FAILS, LLVM, 'card', 'fail'), (SKIP, XFAIL, LLVM, 'card', 'fail'), (SKIP, PASS, LLVM, 'card', 'look'),
    (XFAIL, XFAIL, LLVM, 'card', 'ok'), (XFAIL, SKIP, LLVM, 'card', 'fail'), (XFAIL, NOTRUN, LLVM, 'card', 'fail'),
    (XFAIL, FAILS, LLVM, 'card', 'fail'), (XFAIL, PASS, LLVM, 'card', 'look'), (XFAIL, PASS, GCC, 'card', 'look'),
    (NOTRUN, NOTRUN, LLVM, 'card', 'ok'), (NOTRUN, FAILS, LLVM, 'card', 'fail'),
    (SIM, SIM, LLVM, 'simulator', 'ok'), (SIM, PASS, LLVM, 'simulator', 'look'), (SIM, SKIP, LLVM, 'simulator', 'fail'),
    (SKIP, FAILS, LLVM, 'simulator', 'fail'), (SKIP, PASS, GCC, 'simulator', 'fail'),
    # The simulator would have stopped GCC's program too, but LLVM's never got that far.
    (SIM, NOBUILD, LLVM, 'simulator', 'fail'), (None, NOBUILD, LLVM, 'card', 'fail'), (NOBUILD, NOBUILD, LLVM, 'simulator', 'ok'), (NOBUILD, PASS, LLVM, 'card', 'look'),
    # LLVM's program fits where GCC's does not. Then the simulator lacks an instruction, or the result is wrong.
    (NOBUILD, SIM, LLVM, 'simulator', 'look'), (NOBUILD, SIM, LLVM, 'card', 'fail'), (NOBUILD, FAILS, LLVM, 'simulator', 'fail'), (NOBUILD, SIM, GCC, 'simulator', 'fail'),
    (SIM, PASS, GCC, 'simulator', 'fail'),     # the list no longer describes the simulator
]


def cases():
    bad = 0
    for listed, r, clang, target, right in CASES:
        known = {'t.py::x': judge.kind(listed['outcome'], listed['reason'])} if listed else {}
        fail, better = judge.judge({'t.py::x': r}, ['t.py'], known, {'t.py': 1}, 0, clang, target == 'card')
        got = 'fail' if fail else 'look' if better else 'ok'
        if got != right or len(fail) + len(better) > 1:
            bad += 1
            print('FAIL', listed, r, 'LLVM' if clang else 'GCC', target, 'is', got, 'and should be', right)
    print(f'V4a rule: {len(CASES)} cases, {bad} wrong')
    return bad


def replay(folder, target, quick):
    run = {}
    for f in glob.glob(f'{folder}/*.jsonl'):
        with open(f) as o:
            run.update((r['id'], r) for r in map(json.loads, o))
    known, counts, bad = judge.known(target), judge.counts(), 0

    def ask(name, results, clang, find=None, other=None):
        """find: the test that must be the only failure. other: the list to judge with instead of the target's own."""
        nonlocal bad
        fail, better = judge.judge(results, counts, other or known, counts, quick, clang, target == 'card')
        right = len(fail) == 1 and find in fail[0] if find else not fail
        bad += not right
        print('ok  ' if right else 'FAIL', f'{name}: {len(fail)} failures, {len(better)} passes unlike GCC' + (f'. {fail[0][:170]}' if fail else ''))
        return fail

    def first(want):
        return next(i for i in sorted(run) if known.get(i, 'passed') == want)

    passes, skip = first('passed'), first('skipped')
    print(f'{len(run)} results from {target}, {len(known)} tests in its list')
    ask('the run as recorded, as GCC', run, GCC)
    ask('the run as recorded, as if LLVM had built it', run, LLVM)
    ask('planted: a pass becomes a failure', {**run, passes: FAILS}, LLVM, passes)
    ask('planted: a pass becomes a failure that pytest calls skipped', {**run, passes: XFAIL}, LLVM, passes)
    ask('planted: a real skip becomes a failure', {**run, skip: FAILS}, LLVM, skip)
    ask('planted: a real skip becomes a failure that pytest calls skipped', {**run, skip: XFAIL}, LLVM, skip)
    ask('planted: a passing test is missing', {i: r for i, r in run.items() if i != passes}, LLVM, passes.split('::')[0])
    ask('planted: a skipped test is missing', {i: r for i, r in run.items() if i != skip}, LLVM, skip.split('::')[0])
    ask('a listed test passes', {**run, skip: PASS}, LLVM)
    if target == 'card':
        sim = judge.known('simulator')
        only = {i for i, k in sim.items() if k == 'failed' and i in run and run[i]['outcome'] == 'passed'}
        broken = {**run, **{i: FAILS for i in only}}
        found = {l.split(': failed, GCC')[0] for l in judge.judge(broken, counts, known, counts, quick, LLVM, True)[0]}
        excused = len(only - {l.split(': failed, GCC')[0] for l in judge.judge(broken, counts, sim, counts, quick, LLVM, True)[0]})
        bad += found != only
        print('ok  ' if found == only else 'FAIL', f'planted: all {len(only)} tests fail that only the simulator cannot run: {len(found)} found. '
              f'With the simulator\'s list {excused} would be excused (FND-037)')
    return bad


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--replay')
ap.add_argument('--quick', action='store_true')
ap.add_argument('--target', choices=list(judge.LISTS), default='card')
a = ap.parse_args()
bad = cases() + (replay(a.replay, a.target, judge.QUICK if a.quick else 0) if a.replay else 0)
print(f'V4a rule: {"FAIL" if bad else "PASS"}')
sys.exit(bool(bad))
