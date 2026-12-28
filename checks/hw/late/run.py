#!/usr/bin/env python3
"""GCC leaves out the wait of HAZ-007, HAZ-008 and HAZ-009. Does that give wrong results on the card?

  run.py [--card] [--seed n] [--sfpi <folder> | --cc <clang>]      seconds. On the card: checks/hw/card run --name late --kind v3 -- checks/hw/late/run.py --card

tied_wait.cc holds 7 small expressions in plain SFPI, each also with an SFPNOP where the wait belongs. GCC builds it, V3 runs it, and
every result word is compared with the meaning of the source (checks/masks/sfpu.py) and with the model that has the late write (late.py).
Passes if the 7 with the wait are right everywhere, and the 7 without it are, on the card, exactly what late.py says and wrong somewhere. The
simulator has no late write, so there all 14 must be right.
--sfpi takes the compiler and the headers of another release: 7.67.0 is in /ref/models/qwen/runtime/sfpi (the user's tt-metal models) and 7.76.0
in /ref/models/ttlab/sfpi (tt-lab). The driver and the other two processors' code stay 7.94.0's.
--cc takes LLVM's clang instead. Then all 14 must be right on the card too, while GCC's build of the same 7 in the same run is wrong: that shows that the card
and these inputs can tell. Until B6 is in, let checks/hw/waits.py judge the object first. A pass with --cc proves nothing about B6 if LLVM chose an order
without the pair: the printed findings of check.py and the instructions say so.
What a pass without --cc proves: this GCC builds these lines wrongly, and the late write explains every bit. A pass is a fault of GCC.
What it does not prove: that any kernel in use has such a pair. checks/hazards/check.py finds them in finished files.
Covers: HAZ-007 HAZ-008 HAZ-009
"""
import argparse, os, shutil, subprocess, sys, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../../..')
sys.path[:0] = [HERE, f'{HERE}/..', f'{ROOT}/checks/masks', f'{ROOT}/tools/trace']
import compiler, evidence, late, model, results, sfpu as s

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--card', action='store_true')
ap.add_argument('--seed', type=int, default=1)
ap.add_argument('--sfpi')
ap.add_argument('--cc')
a = ap.parse_args()
GXX = a.cc or f'{a.sfpi or "/opt/tenstorrent/sfpi"}/compiler/bin/riscv-tt-elf-g++'
print(subprocess.run([GXX, '--version'], capture_output=True, text=True).stdout.splitlines()[0])
target = 'card' if a.card else 'simulator'
CHECK = 'llvm_late' if a.cc else 'gcc_late'
if a.cc:
    compiler.adopt(a.cc)
evidence.start(CHECK, target=target)
W = tempfile.mkdtemp(prefix='late-', dir=os.environ['OUT'])
how = {}
if a.sfpi:      # V3 with two changes: the side under test gets the other release's headers, and none of the kernel library, which needs 7.94.0
    how = dict(args=['--cc', GXX], v3=results.mirror(f'{W}/v3', {}, {"/../cc/setup', f'{W}/sfpi', SFPI, a.cc": f"/../cc/setup', f'{{W}}/sfpi', '{a.sfpi}', a.cc",
                                                    "*inc(f'{W}/sfpi'), '-include', f'{HERE}/driver/program.h'": f"*inc(f'{{W}}/sfpi'), '-include', '{HERE}/plain.h'"}))
if a.cc:
    how = dict(args=['--cc', a.cc])
got, missing = results.run(HERE, target, W, a.seed, **how)
if missing:
    sys.exit(f'no result: {missing}')
g, x, obj = got['tied_wait', 'test' if a.sfpi or a.cc else 'ref']
with np.errstate(over='ignore'):
    product, total, both = s.mul(x[0], x[1]), s.add(x[0], x[1]), s.mad(x[0], x[1], x[2])
    exp, man, sgn = [lambda v, f=f, n=n: f(x[2], v >> n) for f, n in ((s.setexp, 23), (s.setman, 0), (s.setsgn, 31))]
    WANT = [('HAZ-007', 'copyexp(c, a * b)', exp(product)), ('HAZ-007', 'copyexp(c, a + b)', exp(total)),
            ('HAZ-008', 'copyman(c, a * b)', man(product)), ('HAZ-008', 'copyman(c, a + b)', man(total)),
            ('HAZ-009', 'copysgn(c, a * b)', sgn(product)), ('HAZ-009', 'copysgn(c, a + b)', sgn(total)),
            ('HAZ-009', 'copysgn(c, a * b + c)', sgn(both))]
# V3's driver leaves the vector registers unknown to this check, but every register here is loaded before it is used.
dst = model.v3_dst(x.reshape(-1))
plain, slow = model.run(obj, dst), late.run(obj, dst)
fail, counts = [], {'words': 0, 'wrong_without_the_wait': 0, 'wrong_with_it': 0, 'not_as_late_py_says': 0}
print(subprocess.run([sys.executable, f'{ROOT}/checks/hazards/check.py', '--certain', obj], capture_output=True, text=True).stdout)
print(f'{target}, seed {a.seed}. Lanes of 32 that are wrong\n{"row":9}{"source":26}{"as it is built":>17}{"with SFPNOP":>13}{"late.py says":>14}')
for k, (row, text, want) in enumerate(WANT):
    bad, good, said = [int((g[32 + d + k] != want).sum()) for d in (0, 8)] + [int((slow.dst[32 + k] != want).sum())]
    print(f'{row:9}{text:26}{bad:17}{good:13}{said:14}')
    if (plain.dst[32 + k] != want).any() or (plain.dst[40 + k] != want).any():
        fail.append(f'{text}: the instructions do not mean what the source says, also without a late write')
    other = int((g[32 + k] != (slow if a.card else plain).dst[32 + k]).sum())
    if other:
        fail.append(f'{text}: {other} lanes are not what the model says')
    if good:
        fail.append(f'{text}: {good} lanes wrong with the wait')
    if a.cc and bad:
        fail.append(f'{text}: {bad} lanes wrong as LLVM builds it')
    if a.card and not (int((got['tied_wait', 'ref'][0][32 + k] != want).sum()) if a.cc else bad):
        fail.append(f'{text}: right without the wait, as GCC builds it')
    counts['words'] += 64
    counts['wrong_without_the_wait'] += bad
    counts['wrong_with_it'] += good
    counts['not_as_late_py_says'] += other
for f in fail:
    print('FAIL', f)
print(f'{"LLVM" if a.cc else "GCC"} and the late write {"FAIL" if fail else "PASS"}: {counts}, {target}')
evidence.write(CHECK, target=target, seed=a.seed, counts=counts, failures=fail, ids=sorted({w[0] for w in WANT}),
               compilers={'reference': ('/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++', [got['tied_wait', 'ref'][2]]), 'test': (a.cc, [obj])} if a.cc else {'reference': (GXX, [obj])})
shutil.rmtree(W)
sys.exit(bool(fail))
