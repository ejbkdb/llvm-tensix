#!/usr/bin/env python3
"""32 variants of one program show that GCC is right about an old value only by luck (FND-049, MSK-040).

  luck.py [--cc compiler] [--seed n]

A pushed SFPSETCC turns lane 0 off. Then comes `v3 = t7`, outside of every v_if. So v3 keeps its old value in lane 0, which is dst_reg[20].
GCC drops the old value. Its result is still right if v3 gets the register that the old v3 had. The variants differ only in the order in
which the variables are declared and in how many there are, and that decides about the registers.

What each variant means is worked out here from the input. A wrong lane with the compiler under test is a failure. GCC's are counted.
What it does not prove: anything about the card, or about waits. It runs on the simulator.
"""
import argparse, itertools, os, re, shutil, subprocess, sys, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
DECLARE = {'v1': 'vInt v1 = vInt(7);', 'v2': 'vFloat v2 = vFloat(dst_reg[25].mode<DataLayout::F32>());',
           'v3': 'vFloat v3 = vFloat(dst_reg[20].mode<DataLayout::F32>());', 'v4': 'vFloat v4 = vFloat(dst_reg[11]);', 'v5': 'vInt v5 = vInt(1);'}
MIDDLE = '''  vFloat t7 = v2;
  int n1 = 1; asm("" : "+r"(n1));
  if (n1) {
    __instrn_buffer[0] = 0x7b000f02u;   // SFPSETCC L15, 0, 2: lane 0 goes off
    t7 = setman((t7 * v2), vUInt(dst_reg[10].mode<DataLayout::U32>()));
  }
  v3 = t7;
  __instrn_buffer[0] = 0x8a00300au;     // SFPENCC 3, 10: all lanes on
'''


def programs():
    orders = [o for names in ('v2 v3', 'v1 v2 v3', 'v2 v3 v4 v5') for o in itertools.permutations(names.split())]
    for order in orders:
        store = [f'dst_reg[{55 + int(v[1])}].mode<DataLayout::{"F32" if v in ("v2", "v3", "v4") else "I32"}>() = {v};' for v in sorted(order)]
        yield '_'.join(order), 'using namespace sfpi;\nvoid program() {\n' + ''.join(f'  {DECLARE[v]}\n' for v in order) + MIDDLE + ''.join(f'  {x}\n' for x in store) + '}\n'


def words(seed):
    """Numbers whose square is a normal number, so that SFPMUL and the host agree on its sign and exponent."""
    r = np.random.default_rng(seed)
    return (r.integers(64, 191, (32, 32), np.uint32) << 23 | r.integers(0, 1 << 23, (32, 32), np.uint32) | r.integers(0, 2, (32, 32), np.uint32) << 31).astype(np.uint32)


def meaning(x):
    """What is in v3 at the end. SETMAN takes the mantissa of dst_reg[10], so of the product only the sign and the exponent count."""
    v2 = x[25].view(np.float32).astype(np.float64)
    t7 = (v2 * v2).astype(np.float32).view(np.uint32) & np.uint32(0xff800000) | x[10] & np.uint32(0x007fffff)
    return {58: np.where(np.arange(32) == 0, x[20], t7)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--cc', default=os.environ.get('LLVM_BUILD', '') + '/bin/clang++')
    ap.add_argument('--seed', type=int, default=1)
    a = ap.parse_args()
    work = tempfile.mkdtemp(prefix='luck-')
    os.makedirs(work + '/cc')
    os.makedirs(work + '/out')
    names = []
    for name, text in programs():
        names.append(name)
        open(f'{work}/cc/{name}.cc', 'w').write(text)
        words(a.seed).tofile(f'{work}/cc/{name}.in')
    open(work + '/expect.py', 'w').write(f'import sys\nsys.path.insert(0, {HERE!r})\nimport luck\nEXPECT = dict.fromkeys({names!r}, luck.meaning)\n')
    r = subprocess.run([sys.executable, f'{HERE}/../v3/run.py', work + '/cc', '--cc', a.cc, '--expect', work + '/expect.py'],
                       env=os.environ | {'OUT': work + '/out', 'EVIDENCE': 'off'}, capture_output=True, text=True)
    if not re.search(rf'^V3: \d+ of {len(names)} programs agree', r.stdout, re.M):
        sys.exit(f'checks/v3/run.py did not finish:\n{r.stdout[-2000:]}\n{r.stderr[-3000:]}')
    where = re.search(r'results of the failures are in (.*)', r.stdout)
    gcc, failures = [], []
    for line in open(where[1] + '/failures.txt') if where else []:
        name, text = line.strip().split(': ', 1)
        if ' (seed ' in name:
            continue  # The two compilers differ. Another line says which of them is wrong.
        # The one lane that has to keep its old value, and no other fault, is what this program is about.
        (gcc if re.match(r'GCC: 1 lanes are not what the program means, first dst_reg\[58\] lane 0:', text) else failures).append(f'{name}: {text}')
    for line in gcc:
        print('GCC wrong ', line)
    for line in failures:
        print('FAIL', line)
    print(f'luck {"FAIL" if failures else "PASS"}: {len(names)} variants, lane 0 of v3 is wrong in {len(gcc)} with GCC, {len(failures)} failures, seed {a.seed}')
    shutil.rmtree(work, ignore_errors=True)
    return bool(failures)


if __name__ == '__main__':
    sys.exit(main())
