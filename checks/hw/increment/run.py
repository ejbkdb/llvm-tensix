#!/usr/bin/env python3
"""dst_reg++ between a multiply-add and its reader takes the wait away, in GCC and in LLVM (FND-053). Plain SFPI, built by the compiler, on the card.

  run.py [--card] [--cc <clang++>]      a minute. On the card: checks/hw/card run --name increment --kind v3 -- checks/hw/increment/run.py --card

    vFloat m = a * b;  vFloat s = m * b + a;  dst_reg++;  s = subvec_shflror1(s);

The multiply-add waits for m, so the hardware holds it back. The reader reads s, and the hardware does not make it wait (HAZ-001 to HAZ-017). dst_reg++ is an INCRWC, which
is no wait behind a held writer (FND-051). Three readers that SFPI makes from plain code: the rotation (HAZ-011), a whole number added to the bits (HAZ-004), and min_max
(HAZ-010). Each as written, with an SFPNOP by hand behind the multiply-add, and without dst_reg++, where the compiler sees the pair and waits itself. With -O2, -O3 and -Os.
Each runs twice in a row and 2,000 times in 32 lanes. The first pass is only shown and not judged: its instructions come from memory, and a gap between them is a wait. The right result is worked out here: a and b are small whole numbers, so every product and sum is exact.
On the card without --cc a pass means: GCC is wrong as written wherever its code has the reader behind the INCRWC, and right with a wait. A pass is a fault of GCC.
With --cc LLVM has to be right in every form, and GCC's fault in the same run shows that the card and these inputs can tell.
What it does not prove: other readers or writers, or that a kernel in use has such a pair. On the simulator nothing about hazards (FND-005): there every form must be right.
Covers: HAZ-004 HAZ-010 HAZ-011
"""
import argparse, os, re, shutil, subprocess, sys, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../../..')
sys.path[:0] = [f'{HERE}/..', f'{ROOT}/tools/trace']
import compiler, evidence, results

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--card', action='store_true')
ap.add_argument('--cc')
a = ap.parse_args()
GXX = '/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++'
CHECK = 'llvm_increment' if a.cc else 'gcc_increment'
target = 'card' if a.card else 'simulator'
if a.cc:
    compiler.adopt(a.cc)
evidence.start(CHECK, target=target)
W = tempfile.mkdtemp(prefix='increment-', dir=os.environ['OUT'])
bits = lambda v: v.astype('<f4').view('<u4')
x, y = np.arange(1, 33, dtype=np.float32), np.tile(np.arange(3, 11, dtype=np.float32), 4)
s = x * y * y + x
READ = {'rotate': ('HAZ-011', 's = subvec_shflror1(s);', bits(np.roll(s.reshape(4, 8), 1, 1).reshape(32))),       # each lane gets the one to its left, inside its eight
        'add': ('HAZ-004', 's = as<vFloat>(as<vInt>(s) + as<vInt>(b));', bits(s) + bits(y)),
        'max': ('HAZ-010', 's = min_max(s, c).second;', bits(s))}      # c = s - 1, more than any older value of the register: SFPSWAP compares the old value (SFPSWAP.md:158)
FORM = {'written': ('as written', '', 'dst_reg++;'), 'wait': ('with SFPNOP by hand', '__builtin_rvtt_sfpnop();', 'dst_reg++;'), 'plain': ('without dst_reg++', '', '')}
os.makedirs(f'{W}/p')
shutil.copy(f'{ROOT}/checks/v3/programs/v3.h', f'{W}/p')
with open(f'{HERE}/form.cc') as f:
    text = f.read()
for r, (_, read, want) in READ.items():
    given = np.zeros((32, 32), '<u4')
    given[:4] = bits(x), bits(y), want, bits(s - 1)
    for form, (_, wait, step) in FORM.items():
        with open(f'{W}/p/{r}_{form}.cc', 'w') as f:
            f.write(f'#define READ {read}\n#define WAIT {wait}\n#define STEP {step}\n#define INLINE [[gnu::always_inline]] static inline\n{text}')
        given.tofile(f'{W}/p/{r}_{form}.in')


def code(obj):
    """The Tensix instructions of once(), without the loads in front and the end."""
    t = subprocess.run([GXX[:-3] + 'objdump', '-d', '--disassemble=once', obj], capture_output=True, text=True).stdout
    return [re.sub(r'\s+', ' ', m) for m in re.findall(r'^\s*[0-9a-f]+:\s+[0-9a-f]+\s+((?:sfp|tt)\S*[^\n]*)', t, re.M)]


fail, counts, objects = [], {}, {'ref': [], 'test': []}
print(f'{target}. Wrong lanes: of 32 in the first pass, of 32 in the second, of 64,000 in 2,000 tries')
for opt in ('-O2', '-O3', '-Os'):
    got, missing = results.run(f'{W}/p', target, tempfile.mkdtemp(dir=W), args=[f'--opt={opt}'] + (['--cc', a.cc] if a.cc else []))
    fail += [f'{opt} {n}, {side}: {why[:300]}' for (n, side), why in missing.items()]
    for side, name in [('ref', 'GCC')] + [('test', 'LLVM')] * bool(a.cc):
        for r, (row, _, want) in READ.items():
            for form, (what, _, _) in FORM.items():
                if (f'{r}_{form}', side) not in got:
                    continue
                out, _, obj = got[f'{r}_{form}', side]
                objects[side].append(obj)
                c = code(obj)
                cold, once, many = int((out[34] != want).sum()), int((out[32] != want).sum()), int(out[33].astype(np.int64).sum())
                at = next((i for i, w in enumerate(c) if w.startswith('sfpmad')), 0)
                bare = c[at + 1].startswith('ttincrwc') and not c[at + 2].startswith('sfpnop')
                print(f'{name:5}{opt} {row} {r:7}{what:21}{cold:3}{once:4}{many:7}   ' + ' | '.join(c[at - 1:-2]))
                counts.update({f'{name}{opt}_{r}_{form}_wrong_{k}': v for k, v in (('first', cold), ('second', once), ('of_64000', many))})
                if a.card and side == 'ref' and form == 'written' and bare:
                    if not once or not many:
                        fail.append(f'{name} {opt} {r}: right as written, so this run cannot show the fault')
                elif cold or once or many:
                    fail.append(f'{name} {opt} {r}, {what}: wrong')
for f in fail:
    print('FAIL', f)
print(f'dst_reg++ behind a multiply-add, {"LLVM" if a.cc else "GCC"} {"FAIL" if fail else "PASS"}: {target}')
evidence.write(CHECK, target=target, counts=counts, failures=fail, ids=sorted(v[0] for v in READ.values()),
               compilers={'reference': (GXX, objects['ref']), **({'test': (a.cc, objects['test'])} if a.cc else {})},
               notes='FND-053. ' + ('LLVM has to be right in every form, GCC is the control.' if a.cc else 'A pass is a fault of GCC.') + ' The programs only calculate and leave nothing behind.')
shutil.rmtree(W)
sys.exit(bool(fail))
