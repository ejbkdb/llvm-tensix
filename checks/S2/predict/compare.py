#!/usr/bin/env python3
"""Compares predictions of GCC's mask code with what GCC writes.

  compare.py FOLDER [--show NAME]     FOLDER holds <n>.cc and <n>.txt, the prediction, an assembly listing

Both listings are read into the same form, which leaves out what spec/masks.md does not claim to fix: register numbers, plain copies, the
order of loads, and scalar code. What remains and must be equal, in order:
  - every instruction that changes the mask, with its mode and what its operands hold
  - between two of these, the stores, and every write marked LV with the value it writes and the old value it keeps
  - loop labels and branches back to them
What a register holds is written as an expression of loads, constants and operations.
"""
import argparse, glob, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + '/..')
import examples as X
from examples import evidence

SORTED = {'SFPAND', 'SFPOR', 'SFPXOR', 'SFPMUL', 'SFPADD'}


def normal(lines):
    val = {'L9': 0, 'L10': 0x3f800000, 'L11': 0xbf800000}
    out, block, k, phi = [], [], 0, None

    def full(r):
        nonlocal phi
        if r not in val:
            val[r] = 'undefined'
        if val[r] is None:  # comes from before a label; named by the order of first use
            val[r] = f'before-label-{phi}'
            phi += 1
        return val[r]

    def read(r):  # in the lanes that are on
        v = full(r)
        return v[2] if isinstance(v, tuple) and v[1] == k else v

    def close(e):
        out.extend(sorted(block)); block.clear(); out.append(e)

    def text(v):
        return f'keep({text(v[2])} | {text(v[3])})' if isinstance(v, tuple) else f'{v:#x}' if isinstance(v, int) else v
    for l in lines:
        l = l.strip()
        lv = '# LV' in l
        c = l.split('#')[0].split('//')[0].strip()
        if not c:
            continue
        if re.fullmatch(r'[.\w]+:', c):
            close('label'); k += 1; phi = 0
            for r in list(val):
                if r not in ('L9', 'L10', 'L11'):
                    val[r] = None
            for i in range(8):
                val.setdefault(f'L{i}', None)
            continue
        op, _, rest = c.partition(' ')
        a = [x.strip() for x in rest.split(',')] if rest else []
        if re.fullmatch(r'b\w*|j', op):
            close('branch'); continue
        if not op.startswith('SFP'):
            continue
        n = lambda i: int(a[i], 0)
        t = lambda r: text(read(r))
        if op in ('SFPPUSHC', 'SFPPOPC', 'SFPCOMPC', 'SFPENCC'):
            close(' '.join([op, *a])); k += 1; continue
        if op == 'SFPSETCC':
            close(f'SFPSETCC {t(a[0])}, {n(2)}'); k += 1; continue
        if op in ('SFPGT', 'SFPLE'):
            close(f'{op} {t(a[0])}, {t(a[1])}, {n(3)}'); k += 1; continue
        if op == 'SFPSTORE':
            block.append(f'store {n(1)}, format {n(2)}: {t(a[0])}'); continue
        d, sets = a[0], False
        if op == 'SFPLOAD':
            new = f'load({n(1)}, format {n(2)})'
        elif op == 'SFPLOADI':
            i, m = n(1) & 0xffff, n(2)
            old = read(d) if m in (8, 10) else 0
            new = {0: lambda: i << 16, 2: lambda: i, 4: lambda: (i ^ 0x8000) - 0x8000 & 0xffffffff, 8: lambda: old & 0xffff | i << 16,
                   10: lambda: old & 0xffff0000 | i}[m]()
            if m in (8, 10):  # completes a constant, no LV in the sense of the rules
                val[d] = new; continue
        elif op == 'SFPMOV' and n(2) in (0, 2):
            if n(2) == 2:
                val[d] = full(a[1]); continue
            new = read(a[1])
        elif op == 'SFPIADD':
            m = n(3)
            new = f'add({t(a[1])}, immediate {n(2)})' if m & 1 else f'sub({t(a[1])}, {t(d)})' if m & 2 else 'add(' + ', '.join(sorted([t(a[1]), t(d)])) + ')'
            sets = not m & 4
        else:
            src = [t(d)] * (op == 'SFPXOR') + [t(x) if re.fullmatch(r'L\d+', x) else x for x in a[1:]]
            new = f'{op}({", ".join(sorted(src) if op in SORTED else src)})'
        if lv:
            old = full(d)
            old = old[3] if isinstance(old, tuple) and old[1] == k else old
            block.append(f'write {text(new)}, keep {text(old)}')
            val[d] = ('keep', k, new, old)
        else:
            val[d] = new
        if sets:
            close(f'SFPIADD {n(3)}: {text(new)} sets the mask'); k += 1
    return out + sorted(block)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folder')
    ap.add_argument('--show')
    a = ap.parse_args()
    evidence.start('s2.predict', target='none')
    gxx = X.SFPI + '/compiler/bin/riscv-tt-elf-g++'
    bad = n = missing = 0
    failures = []
    for f in sorted(glob.glob(f'{a.folder}/*.cc')):
        name = os.path.basename(f)[:-3]
        asm = X.compile_one(gxx, open(f).read(), [], 'asm')
        got = normal(asm)
        if a.show in (name, 'all'):
            print(f'== {name}\n' + '\n'.join(asm) + '\n--\n' + '\n'.join(got))
        p = f[:-3] + '.txt'
        if not os.path.exists(p):
            print(f'{name}: no prediction'); missing += 1; failures.append(f'{name}: no prediction'); continue
        n += 1
        want = normal(open(p).read().splitlines())
        if want != got:
            bad += 1
            failures.append(f'{name} differs')
            print(f'DIFFERS {name}\n--- predicted\n' + '\n'.join(want) + '\n--- GCC\n' + '\n'.join(got) + '\n')
    print(f'{n - bad} of {n} predictions equal, {missing} missing')
    evidence.write('s2.predict', target='none', counts={'predictions': n, 'equal': n - bad}, failures=failures, compilers=X.built_by(),
                   notes='Shows that spec/masks.md is enough to predict GCC. Names no IDs, because no program tests one rule alone.')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
