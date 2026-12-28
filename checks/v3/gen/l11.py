#!/usr/bin/env python3
"""What the program has put in L11 must make no difference to code that does not read L11 (FND-058), with the headers of an older SFPI.

  l11.py --cc clang++ [--sfpi 7.67.0] [--count 1000] [--seed 1] [--inputs 4]
  l11.py --cc clang++ --name ocreg_l3_d6_0123456789ab

The random programs (profile ocreg) write a word to L11 with instructions of their own and then compute. No program names L11 in an expression, so with
another word the result must be the same. Each program is built twice by the same compiler: once with the words as drawn and once with -1.0, which is what GCC
takes L11 to hold. All results that the program defines must be equal, bit for bit. GCC is no reference for these programs, because it does use L11
as -1.0, and with these headers in every comparison of two floats. The two builds need none, and no list of allowed merges either.

What this shows: the compiler does not use L11 as a constant. Not shown: that the equal results are right. `run.py --sfpi` is about that.
Planted: the GCC of the same release goes through the same comparison. It has the fault, so programs must be found in which its two builds differ. If there
are none, the programs do not show anything and the run fails.
"""
import argparse, itertools, os, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, HERE + '/../../../tools/trace']
import batch, evidence, gen, lang, old

MINUS = 0xbf800000
PLANTED = 200  # programs for GCC


def usual(body):
    """The program with -1.0 in place of every word that it writes to L11."""
    return batch.rewritten(body, lambda q: ['creg', 11, MINUS] if q[:2] == ['creg', 11] else q)


def twice(programs, cc, seed, inputs):
    """name -> (what differs or None, why there is no result or None)."""
    out = {}
    with batch.Folder() as work:
        # Two runs, because the further inputs are drawn from the program's name, which must be the same.
        drawn, minus = (batch.v3([(n, change(b), x) for n, b, x in programs], batch.Options(cc, meaning=True), f'{work}/{k}', seed, inputs)
                        for k, change in enumerate((lambda b: b, usual)))
        for n, body, x in programs:
            a, b = drawn[n], minus[n]
            why = [r.why['test'] for r in (a, b) if 'test' in r.why]
            if why:
                # Both or neither: the word is in a function of its own and cannot change what fits.
                out[n] = (None if len(why) == 2 else 'only one of the two builds gives a result: ' + batch.reason(why[0])), batch.reason(why[0])
                continue
            out[n] = None, None
            for i, (y, r, s) in enumerate([(x, a, b), *((m[0], m[1], k[1]) for m, k in zip(a.more, b.more))]):
                if (r.wrote != s.wrote).any():
                    raise SystemExit(f'l11.py: {n}: the two builds got different inputs')
                if 'test' not in r.dst or 'test' not in s.dst:
                    out[n] = f'input {i}: no result for one of the builds', None
                    break
                ok = lang.run(body, y).ok
                bad = np.argwhere((r.dst['test'] != s.dst['test']) & ok)
                if len(bad):
                    v, l = bad[0]
                    out[n] = f'input {i}, dst_reg[{v}] lane {l}: {r.dst["test"][v, l]:08x} with the drawn word in L11, {s.dst["test"][v, l]:08x} with -1.0, {len(bad)} lanes', None
                    break
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--cc', default=f'{os.environ.get("LLVM_BUILD", "")}/bin/clang++')
    p.add_argument('--sfpi', choices=old.SFPI, default='7.67.0')
    p.add_argument('--count', type=int, default=1000)
    p.add_argument('--seed', type=int, default=1)
    p.add_argument('--inputs', type=int, default=4)
    p.add_argument('--name', nargs='+')
    a = p.parse_args()
    llvm, gcc = old.compilers(a.sfpi, a.cc)
    names = a.name or list(itertools.islice(gen.names('ocreg', None, a.seed, (1, 5), 6), a.count))
    fails, none = [], {}
    with ProcessPoolExecutor(int(os.environ.get('JOBS', '16'))) as pool:
        programs = [(n, body, x) for n, (body, x, _) in zip(names, pool.map(gen.make, names, chunksize=8))]
    for k in range(0, len(programs), 250):
        for n, (what, why) in twice(programs[k:k + 250], llvm, a.seed, a.inputs).items():
            if what:
                fails.append((n, what))
                print(f'FAIL {n}: {what}', flush=True)
            if why:
                none[why] = none.get(why, 0) + 1
    other = sum(any(q[2] != MINUS for q in found(body)) for _, body, _ in programs)
    ran = len(programs) - sum(none.values())
    for why, k in sorted(none.items(), key=lambda t: -t[1]):
        print(f'no result for {k} programs: {why}')
    print(f'{ran} programs compared, {other} of {len(programs)} write something else than -1.0 to L11')
    if not a.name:
        seen = [n for n, (what, _) in twice(programs[:PLANTED], gcc, a.seed, a.inputs).items() if what]
        print(f'planted: GCC {a.sfpi} uses L11 as -1.0, and its two builds differ in {len(seen)} of {min(PLANTED, len(programs))} programs')
        if not seen:
            fails.append(('planted', 'GCC\'s two builds never differ'))
            print('FAIL planted: GCC\'s two builds never differ, so these programs would not show the fault')
        if ran < .8 * len(programs):
            fails.append(('programs', 'too few'))
            print('FAIL more than a fifth of the programs has no result')
    print('L11', 'FAIL' if fails else 'PASS', f'SFPI {a.sfpi}, seed {a.seed}')
    if not a.name:
        evidence.write('v3.l11', target='simulator', seed=a.seed, failures=[f'{n}: {what}' for n, what in fails], ids=['FND-058'],
                       counts={'programs': ran, 'passed': ran - sum(n in names for n, _ in fails), 'no result': len(programs) - ran, 'inputs per program': a.inputs,
                               'write another word to L11': other, 'planted: the two builds of GCC differ': len(seen)})
    return bool(fails)


def found(q):
    """Every statement that writes L11, at any depth."""
    if isinstance(q, list):
        if q[:2] == ['creg', 11]:
            yield q
        for p in q:
            yield from found(p)


if __name__ == '__main__':
    sys.exit(main())
