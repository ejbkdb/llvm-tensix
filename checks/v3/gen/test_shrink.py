#!/usr/bin/env python3
"""Shows that a failing program with conditions can be made small in LLVM IR.

  test_shrink.py [--count 12]

No compiler runs. The failure is invented: a program "fails" as long as it has a v_and. run.py's own small() cuts random programs of profile
ircond down with it. Every candidate is written as LLVM IR, as in a real run. Cutting can put a v_and directly into a C++ if or loop, which ir.py cannot
write; that once stopped the shrinker with a TypeError (ircond_l6_d6_a69126b98735). The test fails if no such candidate came up, because then it
shows nothing. It says nothing about whether the small program is the smallest one.
"""
import argparse, importlib.util, os, sys
from concurrent.futures import ProcessPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import batch, cover, gen, ir, lang, shrink
spec = importlib.util.spec_from_file_location('v3_run', HERE + '/run.py')
run = importlib.util.module_from_spec(spec)
sys.modules['v3_run'] = run
spec.loader.exec_module(run)

WHY = 'test refuses', 'the program has a v_and'
tried = {'written': 0, 'cannot be written': 0}


def has_and(body):
    return any(q[0] == 'narrow' or any(map(has_and, lang.bodies(q))) for q in body)


def size(body):
    return sum(1 + sum(map(size, lang.bodies(q))) for q in body)


def judged(args):
    (name, body, _), *_ = args
    return (name, *(WHY if has_and(body) else ('same', '')), [], set(), None, None, None)


def written(programs, o, work, *_):
    for name, body, _ in programs:
        ir.module(body, name, o.llvm_ir)
        tried['written'] += 1
    return {p[0]: None for p in programs}


def module(body, *a, real=ir.module):
    try:
        return real(body, *a)
    except lang.Bad:
        tried['cannot be written'] += 1
        raise


def raw(name):
    """(good, statements before, statements after) for a program with raw code, made smaller as long as it has a multiply-add of its own. None if it has none. Cutting takes
    reservations away, and what is left must still be a program: lang.run refuses raw code without one."""
    def words(ws):
        return any(w[0] == 'mad' or w[0] in ('for', 'when') and words(w[-1]) for w in ws)

    def fails(programs):
        for body, x in programs:
            lang.run(body, x)
        return [any(q[0] == 'run' and any(words(p[3]) for p in q[1]) for q in cover.statements(body)) for body, _ in programs]
    body, x = gen.make(name)[:2]
    if not fails([(body, x)])[0]:
        return None
    cut = shrink.shrink(body, x, fails, seconds=60)[0]
    return size(cut) < size(body) and size(cut) <= 5, size(body), size(cut)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--count', type=int, default=12)
    a = ap.parse_args()
    ir.module, batch.v3, run.one = module, written, judged
    o, bad, done = batch.Options(llvm_ir='ircond'), 0, 0
    with ProcessPoolExecutor(int(os.environ.get('JOBS', 32))) as pool:
        for name in gen.names('ircond', None, 1, (1, 4), 6):
            body, x = gen.make(name)[:2]
            if not has_and(body):
                continue
            cut = run.small(pool, (name, body, x), run.alike(*WHY), o, lambda *_: None)
            good = cut and has_and(cut[0]) and size(cut[0]) < size(body)
            bad += not good
            print(f'{"ok  " if good else "FAIL"} {name}: {size(body)} statements, {size(cut[0]) if cut else "nothing"} left')
            done += 1
            if done == a.count:
                break
        some = [n for n in zip(gen.names('raw', 40, 1, (1, 3), 1), pool.map(raw, gen.names('raw', 40, 1, (1, 3), 1))) if n[1]][:a.count]
        for name, (good, before, after) in some:
            bad += not good
            print(f'{"ok  " if good else "FAIL"} {name}: {before} statements, {after} left')
        bad += not some
    bad += not tried['cannot be written']
    print(f'shrinking {"FAIL" if bad else "PASS"}: {done} programs, candidates {tried}')
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
