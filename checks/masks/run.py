#!/usr/bin/env python3
"""The lane mask model against the simulator and against the meaning of the program, on random programs that are nearly all conditions.

  run.py --count n [--seed n] [--cc compiler] [--depth 6] [--inputs 4]

Three results are compared for each program, as the compiler under test built it:
  the simulator's; the mask model's (model.py), which reads the same instructions; and what the program means (checks/v3/gen/lang.py).
The model must leave the same 64 vectors of Dst as the simulator in all 32 lanes, undefined ones too, because both start from the same
registers. Both must have the program's meaning in every defined lane, with GCC's merging explained.
A wrong lane is reported with the store that wrote it and the lanes that were on then.
With clang the programs are LLVM IR that uses the condition intrinsics (checks/v3/gen/ir.py), so this needs no C++ front end.
A program that the compiler under test refuses because it needs too many vector registers is counted apart, with its name. There are 8, and nothing can
be saved in memory. More than 1 % of them is a failure. The limit says that this does not get worse, not that the compiler does as well as GCC:
every program counted here is one that GCC builds. Any other refusal is a failure, as is every wrong lane.
Default compiler: GCC. Half of the programs are the small integer programs of profile mask, half are of profile cond. With clang all are mask.
"""
import argparse, collections, itertools, os, sys, time
from concurrent.futures import ProcessPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE + '/../v3/gen', HERE + '/../lib', HERE + '/../../tools/trace', HERE]
import batch, binaries, cover, evidence, gen, lang, model
from batch import GXX


REGISTERS = batch.REGISTERS
LIMIT = .01


def one(args):
    (name, body, x), q, o = args
    worst = 'same', '', set(), set()
    for i, (x2, q2) in enumerate([(x, q), *q.more]):
        verdict, text, rules, ids = with_input(body, x2, q2, o)
        if verdict not in batch.OK or i == 0 and verdict == 'refused':
            return name, verdict, text + (f' (input {i})' if i else ''), rules, ids
        worst = next(v for v in ('GCC is wrong', 'merging', 'same') if v in (verdict, worst[0], 'same')), '', worst[2] | set(rules), worst[3] | ids
    return name, *worst


def with_input(body, x, q, o):
    verdict, text, rules = batch.judge(body, x, q, o)
    if verdict in ('refused', 'test refuses', 'stops'):
        return verdict, text, rules, set()
    m = batch.modelled(q)
    if isinstance(m, str):
        return 'model stops', m, rules, set()
    d = np.argwhere(m.dst[:64] != q.dst['test'])
    if len(d):
        vec, lane = d[0]
        return 'model wrong', f'{len(d)} lanes, first {batch.first(m.dst[:64], q.dst["test"], np.ones((64, 32), bool))} as on the ' \
            f'simulator{store(m, vec)}', rules, set()
    if verdict not in batch.OK:
        want = lang.run(body, x, ir=o.llvm_ir)
        d = np.argwhere((m.dst[:64] != want.dst) & want.ok)
        text += store(m, d[0][0]) if len(d) else ''
    return verdict, text, rules, cover.ids(body, [m], rules)


def store(m, vec):
    if vec not in m.stored:
        return '; never stored'
    n, word, on = m.stored[vec]
    return f'; last stored by instruction {n} (L{word >> 20 & 15}) with lanes {model.hexlanes(on)} on'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--count', type=int, default=1000)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--cc', default=GXX)
    ap.add_argument('--depth', type=int, default=6)
    ap.add_argument('--inputs', type=int, default=4, help='inputs per program; see checks/v3/gen/run.py for why 4')
    ap.add_argument('--live', type=gen.span, default=(1, 8))
    a = ap.parse_args()
    evidence.start('masks.model', target='simulator')
    clang = 'clang' in os.popen(f'{a.cc} --version').read()
    o = batch.Options(a.cc, llvm_ir='mask' if clang else None)
    names = batch.mixed({'mask': 1} if clang else {'mask': 1, 'cond': 1}, a.seed, a.live, a.depth)
    done, n, seen, failures, registers, refused, t0 = 0, collections.Counter(), collections.Counter(), [], [], collections.Counter(), time.time()
    built, drawn, unsteady = {'ref': {}, 'test': {}}, cover.Drawn(), []
    with ProcessPoolExecutor(int(os.environ.get('JOBS', 32))) as pool:
        while done < a.count:
            programs = list(pool.map(batch.make, itertools.islice(names, min(1920, int((a.count - done) * 1.3) + 40)), chunksize=8))
            with batch.Folder() as work:
                res = batch.v3(programs, o, work, a.seed, a.inputs)
                for (name, verdict, text, rules, ids), p in zip(pool.map(one, [(p, res[p[0]], o) for p in programs], chunksize=8), programs):
                    if verdict == 'refused':
                        refused[text] += 1
                        continue
                    if done >= a.count and verdict in batch.OK:
                        continue
                    again = None
                    if len(unsteady) + len(failures) < 40 and (again := batch.unsteady(p, res[name], o, verdict)) and again[1][0] == 'GCC is wrong':
                        verdict, text = again[1]
                    elif again:
                        unsteady.append(name)
                        print(f'reference not repeatable: {name}: {dict(again[0])}. By its meaning alone: {again[1][0]} {again[1][1]}', flush=True)
                        if again[1][0] in batch.OK:
                            continue
                        verdict, text = again[1]
                    done += 1
                    drawn.add(p[1])
                    if verdict == 'test refuses' and REGISTERS in text:
                        registers.append(name)
                        print('refused for registers:', name, flush=True)
                        continue
                    n[verdict] += 1
                    seen.update(ids)
                    if verdict not in batch.OK:
                        failures.append(f'{name}: {verdict}: {text}')
                        print('FAIL', failures[-1], flush=True)
                for side in built:
                    for q in res.values():
                        if side in q.dst:
                            what = binaries.built_by(q.obj[side])[1]
                            built[side][what] = built[side].get(what, 0) + 1
            print(f'{done} of {a.count} programs, {len(failures)} failures, {time.time() - t0:.0f} s', flush=True)
    for text in drawn.missing(a.depth):
        failures.append(text)
        print('FAIL', text)
    print('the programs:', ', '.join(f'{k} {v}' for k, v in drawn.n.items()))
    print(f'no reference for {sum(refused.values())} programs:', '; '.join(f'{k} {w}' for w, k in refused.most_common()))
    defined = cover.defined()
    print('IDs exercised:', ', '.join(f'{i} {seen[i]}' for i in sorted(seen) if i in defined and i[:3] in ('MSK', 'INS')))
    good = n['same'] + n['merging'] + n['GCC is wrong']  # the last by a listed fault. A clang under test is right there, GCC on both sides is wrong twice
    if len(registers) > LIMIT * done:
        failures.append(f'{len(registers)} of {done} programs are refused for registers, more than {LIMIT:.0%}')
        print('FAIL', failures[-1])
    evidence.write('masks.model', target='simulator', seed=a.seed, failures=failures, counts={'programs': done, 'passed': good, 'GCC wrong by a listed fault': n['GCC is wrong'], 'reference not repeatable': len(unsteady), 'refused for registers': len(registers), 'inputs per program': a.inputs, **drawn.n},
                   ids=sorted(i for i in seen if i in defined), compilers={'reference': (GXX, built['ref']), 'test': (a.cc, built['test'])})
    print(f'mask model {"FAIL" if failures else "PASS"}: {good} of {done} programs: model, simulator and meaning agree in every lane, '
          f'{len(registers)} refused for registers, {len(failures)} failures, seed {a.seed}, {time.time() - t0:.0f} s')
    return bool(failures)


if __name__ == '__main__':
    sys.exit(main())
