#!/usr/bin/env python3
"""Shows how often a compiler gives different answers to the same file, and what run.py does about it.

  test_repeat.py [--cc <clang++>] [--count 200] [--times 5] [--profiles cond,ircond] [--seed 1]

1. Without a compiler. run.py must neither pass nor fail a program for which GCC has more than one answer and which the other side builds rightly. If
   the other side is wrong by the program's meaning, or if GCC always gives the same wrong answer, it must fail. GCC's answers are invented here.
2. With --cc: check V3 builds random programs --times times. Every second time the machine has 16 busy processes more. LLVM must give the same object
   file every time, byte by byte, or the same refusal. GCC's code is counted and not judged: it is known not to be repeatable (FND-048). An object
   one time and an error the next is counted apart from two different objects, which would be worse, because nobody would notice.
"""
import argparse, collections, contextlib, importlib.util, io, multiprocessing, os, re, sys
from concurrent.futures import ProcessPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, HERE + '/../../../tools/trace']
import batch, evidence, gen
spec = importlib.util.spec_from_file_location('v3_run', HERE + '/run.py')
run = importlib.util.module_from_spec(spec)
sys.modules['v3_run'] = run
spec.loader.exec_module(run)


def spin():
    while True:
        pass


def doubtful(args):
    """run.one, but GCC's result counts as wrong."""
    r = list(REAL(args))
    return (r[0], 'reference wrong', 'planted', *r[3:])


REAL = run.one


def verdicts():
    bad, outcomes, judge = 0, batch.outcomes, batch.judge_all
    for what, answers, alone, fails, text in (
            ('GCC has two answers, the other side is right', {'a': 3, 'b': 7}, ('same', '', [], None), False, 'reference not repeatable: 1 programs'),
            ('GCC has two answers, the other side is wrong', {'a': 3, 'b': 7}, ('test wrong', 'planted', [], None), True, ': test wrong: planted'),
            ('GCC always gives the same wrong answer', {}, ('same', '', [], None), True, ': reference wrong: planted')):
        run.one, batch.outcomes, out = doubtful, lambda *_, a=answers: collections.Counter(a), io.StringIO()
        first, run.cover.Drawn.missing = run.cover.Drawn.missing, lambda *_: []
        if not answers:
            batch.outcomes = lambda *_: collections.Counter()
        batch.judge_all = lambda *_: alone
        sys.argv = ['run.py', '--cc', sys.executable, '--name', 'arith_l1_d0_000000000001', '--shrink', '0']
        batch_v3, batch.v3 = batch.v3, lambda p, o, *a: batch_v3(p, batch.Options(batch.GXX), *a)
        said, os.environ['EVIDENCE'] = os.environ.get('EVIDENCE'), 'off'  # planted verdicts are no evidence
        with contextlib.redirect_stdout(out):
            failed = run.main()
        del os.environ['EVIDENCE']
        if said:
            os.environ['EVIDENCE'] = said
        batch.v3, batch.outcomes, batch.judge_all, run.one, run.cover.Drawn.missing = batch_v3, outcomes, judge, REAL, first
        named = bool(re.search('^FAIL ', out.getvalue(), re.M))
        good = named == fails and text in out.getvalue() and 'V3 random PASS: 1 ' not in out.getvalue() and (failed or not fails)
        bad += not good
        print(f'{"ok  " if good else "FAIL"} {what}: {"a failure" if named else "counted apart"}' + ('' if good else '\n' + out.getvalue()))
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--cc')
    ap.add_argument('--count', type=int, default=200)
    ap.add_argument('--times', type=int, default=5)
    ap.add_argument('--profiles', default='cond,ircond')
    ap.add_argument('--seed', type=int, default=1)
    a = ap.parse_args()
    bad = verdicts()
    if a.cc:
        evidence.start('v3.repeat', target='none')
        failures, counts, profiles = [], {}, a.profiles.split(',')
        for profile in profiles:
            o = batch.Options(a.cc, llvm_ir=profile if profile in gen.IR and a.cc != batch.GXX else None)
            seen = {}
            with ProcessPoolExecutor(int(os.environ.get('JOBS', 32))) as pool:
                programs = list(pool.map(batch.make, gen.names(profile, a.count // len(profiles), a.seed, (1, 8), 6), chunksize=8))
            for k in range(a.times):
                busy = [multiprocessing.Process(target=spin, daemon=True) for _ in range(16 * (k % 2))]
                [p.start() for p in busy]
                with batch.Folder() as work:
                    for n, q in batch.v3(programs, o, work, a.seed).items():
                        for side in ('ref', 'test'):
                            seen.setdefault((side, n), collections.Counter())[batch.outcome(q, side, side == 'test' and a.cc != batch.GXX)] += 1
                [p.terminate() for p in busy]
                print(f'{profile}: build {k + 1} of {a.times}', flush=True)
            for side, who in (('ref', 'GCC'), ('test', 'under test')):
                mine = {n: c for (s, n), c in seen.items() if s == side}
                many = {n: c for n, c in mine.items() if len(c) > 1}
                objects = {n: [k for k in c if re.fullmatch('[0-9a-f]{12}', k)] for n, c in many.items()}
                now = {'programs': len(mine), 'always refused': sum(all(' ' in k for k in c) for c in mine.values()),
                       'an object or an error': sum(0 < len(objects[n]) < len(many[n]) for n in many), 'two objects': sum(len(v) > 1 for v in objects.values())}
                counts |= {f'{profile}, {who}: {k}': v for k, v in now.items()}
                print(f'{profile}, {who}, {a.times} builds each: ' + ', '.join(f'{v} {k}' for k, v in now.items()))
                for n, c in many.items():
                    print(f'  {n}: {dict(c)}')
                    if side == 'test' and a.cc != batch.GXX:
                        failures.append(f'{n}: {dict(c)}')
        evidence.write('v3.repeat', target='none', seed=a.seed, counts={'builds of each': a.times, **counts}, failures=failures, ids=['FND-048'])
        bad += len(failures)
    print(f'repeated builds {"FAIL" if bad else "PASS"}, seed {a.seed}')
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
