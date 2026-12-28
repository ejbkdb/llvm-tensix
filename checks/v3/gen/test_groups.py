#!/usr/bin/env python3
"""Shows that a result of check V3 always belongs to the program, the side and the input it is reported for, whatever else in its group fails.

  test_groups.py

V3 links up to 64 programs into one image and starts them by number. If a program that fails moved the numbers of the others, two programs could
exchange results, and "agree" would mean nothing. So 150 programs (three groups) each store a number of their own, one more on the side under test, and
their input. Some are made to fail on one side or on both, at the beginning, in the middle and at the end of the list and of groups: they do not
compile, they do not link, or the simulator stops at them. Then
- every other program must have its own number and its own input in its result, on both sides, for all 4 inputs, and
- every failing one must have no result on that side, and the reason that was planted.
The last step exchanges two results by hand and expects to be told. GCC on both sides; run.py links and numbers the objects of any compiler alike.
"""
import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import batch, gen

N = 150
AT = (0, 1, 31, 62, 63, 64, 65, 100, 127, 128, 129, 148, 149)  # groups hold 64 programs that build
FAULTS = {'does not compile': ('#error planted', 'does not build'), 'does not link': ('void nowhere(); struct S { S() { nowhere(); } };', 'does not link'),
          'stops the simulator': ('', 'UnsupportedFunctionality')}
# SFPLUTFP32 with a 32-bit table, which the simulator does not have.
STOP = 'dst_reg[40] = lut(vFloat(dst_reg[1]), vLut32si(vFloat(1.0f), vFloat(2.0f)), vLut32si(vFloat(1.0f), vFloat(2.0f)), vLut32si(vFloat(1.0f), vFloat(2.0f)));'


def source(k, plan):
    out = ['using namespace sfpi;', '#ifdef TEST_SIDE', '#define SIDE 1', '#else', '#define SIDE 0', '#endif']
    inside = ''
    if k in plan:
        what, side = plan[k]
        on = {'ref': '#if !SIDE', 'test': '#if SIDE', 'both': '#if 1'}[side]
        if what == 'does not compile':
            out += [on, '#error planted', '#endif']
        elif what == 'does not link':
            out += ['void nowhere();']
            inside = f'\n{on}\n  nowhere();\n#endif'
        else:
            inside = f'\n{on}\n  {STOP}\n#endif'
    return '\n'.join(out + ['void program() {', f'  dst_reg[32].mode<DataLayout::U32>() = vUInt({2 * k + 1000}u + SIDE);',
                            '  dst_reg[33].mode<DataLayout::U32>() = vUInt(dst_reg[0].mode<DataLayout::U32>());' + inside, '}', ''])


def wrong(names, res, plan):
    out = []
    for k, n in enumerate(names):
        for s, side in enumerate(('ref', 'test')):
            planted = k in plan and plan[k][1] in (side, 'both')
            for i, (x, q) in enumerate([(res[n][0], res[n][1]), *res[n][1].more]):
                if planted:
                    if side in q.dst or FAULTS[plan[k][0]][1] not in q.why.get(side, ''):
                        out.append(f'{n}, {side}, input {i}: {plan[k][0]} was planted, but it has {"a result" if side in q.dst else q.why}')
                elif side not in q.dst:
                    if not (k in plan and i):  # extra inputs run only if both sides gave a result
                        out.append(f'{n}, {side}, input {i}: no result: {q.why}')
                elif not ((q.dst[side][32] == 2 * k + 1000 + s).all() and (q.dst[side][33] == np.asarray(x).reshape(32, 32)[0]).all()):
                    out.append(f'{n}, {side}, input {i}: the result of another program or input: number {int(q.dst[side][32][0])}, not {2 * k + 1000 + s}')
    return out


def main():
    names = sorted(f'arith_l1_d0_{k:012x}' for k in range(N))
    xs = [gen.inputs(np.random.default_rng(k), ['any']) for k in range(N)]
    kinds = [(what, side) for what in FAULTS for side in ('ref', 'test', 'both')]
    bad, write = 0, gen.write
    for turn in range(3):
        plan = {k: kinds[(i + 4 * turn) % 9] for i, k in enumerate(AT)}

        def planted(folder, name, *a, **kw):
            write(folder, name, *a, **kw)
            open(f'{folder}/{name}.cc', 'w').write(source(names.index(name), plan))
        gen.write = planted
        with batch.Folder() as work:
            got = batch.v3([(n, [], x) for n, x in zip(names, xs)], batch.Options(batch.GXX, test_args='-DTEST_SIDE'), work, 1, 4)
        res = {n: (x, got[n]) for n, x in zip(names, xs)}
        w = wrong(names, res, plan)
        n = sum(1 + len(q.more) for _, q in res.values())
        print(f'{"FAIL" if w else "ok  "} {len(plan)} of {N} programs fail, turn {turn + 1}: {n} runs a side looked at, {len(w)} not as planted', *w[:4], sep='\n     ' if w else '')
        bad += bool(w)
    a, b = names[10], names[11]
    res[a][1].dst['ref'], res[b][1].dst['ref'] = res[b][1].dst['ref'], res[a][1].dst['ref']
    w = wrong(names, res, plan)
    print(f'{"ok  " if len(w) == 2 else "FAIL"} two results exchanged by hand: {len(w)} reported')
    bad += len(w) != 2
    print(f'groups {"FAIL" if bad else "PASS"}')
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
