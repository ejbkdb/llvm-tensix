#!/usr/bin/env python3
"""Hardware floating point and size optimisation of single functions, as tt-lab uses them (B2, item 8).

Compiles FP with the compiler under test and with GCC of SFPI, with tt-lab's -march and -mabi, for each value of -ffp-contract, with
and without link-time optimisation. Each function must have the same floating-point instructions as GCC's: a multiplication and an
addition become one only where the option allows it, and nothing else is combined or reordered. Without the option the two compilers
differ on purpose of their own: GCC takes `fast`, clang `on`. tt-lab always gives the option.

[[gnu::optimize("Os")]] in a file built with -O2 must give the code of -Os, and "O2" in a file built with -Os that of -O2.

What it does not prove: results on the card. The instructions are the same, so they are as good as GCC's.

    checks/B2/fp.py --cc CLANG++
"""
import argparse
import re
import subprocess
import sys
import tempfile

SFPI = '/ref/models/ttlab/sfpi/compiler'
FP = '''extern "C" {
float one(float a, float b, float c) { return a * b + c; }
float two(float a, float b, float c) { float t = a * b; return t + c; }
float sub(float a, float b, float c) { return a * b - c; }
float nsub(float a, float b, float c) { return c - a * b; }
float nadd(float a, float b, float c) { return -(a * b) - c; }
float call(float a, float b, float c) { return __builtin_fmaf(a, b, c); }
float div(float a, float b) { return a / b; }
float root(float a) { return __builtin_sqrtf(a); }
float order(float a, float b, float c) { return (a + b) + c - a; }
float zero(float a) { return a + 0.0f; }
float half(float a) { return a / 2.0f; }
int toint(float a) { return (int)a; }
float from(int a) { return a; }
}
'''
OS = '''extern "C" void g(int);
#define F(name) void name(int *p) { for (int i = 0; i < 3; ++i) { g(i); if (p[i] > 7) p[i] = p[i] * 10 + 3; else g(p[i]); } }
extern "C" {
F(plain)
[[gnu::optimize("Os")]] F(os)
[[gnu::optimize("O2")]] F(o2)
}
'''


def functions(objdump, path):
    """Name to the instructions, without addresses."""
    out, name = {}, None
    for line in subprocess.run([objdump, '-d', '--no-show-raw-insn', path], capture_output=True, text=True, check=True).stdout.splitlines():
        if m := re.match(r'\w+ <(\w+)>:$', line):
            name = m[1]
            out[name] = []
        elif name and (m := re.match(r' *[0-9a-f]+:\s+(\S+)(.*)', line)):
            out[name].append((m[1], re.sub(r'\b(0x)?[0-9a-f]+ <\w+(\+0x[0-9a-f]+)?>|<\w+(\+0x[0-9a-f]+)?>', '', m[2])))
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--cc', required=True)
    a = p.parse_args()
    objdump = a.cc.rsplit('/', 1)[0] + '/llvm-objdump'
    gcc = [f'{SFPI}/bin/riscv-tt-elf-g++']
    clang = [a.cc, '--target=riscv32-unknown-elf', f'--gcc-install-dir={SFPI}/lib/gcc/riscv-tt-elf/15.1.0', f'--sysroot={SFPI}/riscv-tt-elf']
    base = ['-mcpu=tt-bh', '-march=rv32imf_zba_zbb_zicsr', '-mabi=ilp32f', '-ffreestanding', '-fno-math-errno', '-w']
    w = tempfile.mkdtemp(prefix='fp-')
    open(f'{w}/fp.cc', 'w').write(FP)
    open(f'{w}/os.cc', 'w').write(OS)
    names = re.findall(r'^(?:float|int) (\w+)\(', FP, re.M)
    bad, compared = [], 0

    for contract in ('off', 'on', 'fast'):
        for lto in (False, True):
            got = []
            for cc in (gcc, clang):
                how = ['-c'] if not lto else ['-flto', '-nostdlib', '-Wl,-e,one', *(f'-Wl,-u,{n}' for n in names)] + (['-fuse-ld=lld'] if cc is clang else [])
                subprocess.run([*cc, *base, '-O2', f'-ffp-contract={contract}', *how, f'{w}/fp.cc', '-o', f'{w}/out'], check=True)
                f = functions(objdump, f'{w}/out')
                # Loads, stores and moves may differ. What computes may not. fneg is a sign injection.
                got.append({n: sorted(i for i, _ in f[n] if re.match(r'f(n?m?(add|sub)|mul|div|sqrt|cvt|neg|min|max|sgnjn)', i)) for n in names})
            for n in names:
                compared += 1
                if got[0][n] != got[1][n]:
                    bad.append(f'-ffp-contract={contract}{" -flto" if lto else ""} {n}: GCC {got[0][n]}, LLVM {got[1][n]}')

    built = {}
    for level in ('-O2', '-Os'):
        subprocess.run([*clang, *base, level, '-c', f'{w}/os.cc', '-o', f'{w}/out'], check=True)
        built[level] = functions(objdump, f'{w}/out')
    if built['-O2']['plain'] == built['-Os']['plain']:
        sys.exit('fp: -O2 and -Os give the same code, so the check of the attribute shows nothing')
    for name, level in (('os', '-Os'), ('o2', '-O2')):
        for other in built:
            compared += 1
            if built[other][name] != built[level]['plain']:
                bad.append(f'function with optimize("{level[1:]}") in a file with {other} is not as with {level}')

    for b in bad:
        print('FAIL', b)
    print(f'fp {"FAIL" if bad else "PASS"}: {compared} functions compared, {len(bad)} differ')
    sys.exit(bool(bad))


main()
