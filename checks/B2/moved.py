#!/usr/bin/env python3
"""tt-metal's loader takes programs of LLVM that tend to put addresses of code into data, and they still run (B2).

The loader moves the code of a kernel after linking. It refuses R_RISCV_32 to code in data ("unexpected dynamic relocations"), so
jump tables must hold differences, and no table of code addresses may appear that is not in the source.

  SOURCE has a dense switch, a switch whose cases are functions, and local variables with addresses of functions and labels. It is
  built for both processors, at each level of optimisation, with and without link-time optimisation, linked by lld with tt-metal's
  own script, and passed through tt-metal's own loader. An interpreter then runs the result with its code at another address. It
  must give the number that GCC's build gives without being moved.

  TABLE has a table of functions in the source. The loader must refuse it, with either compiler. That shows that the loader
  under test sees what it should.

  STRINGS has the sections of DEVICE_PRINT, which the script puts at addresses without memory. Their addresses, their symbols and
  the words that point into them must be the same with lld and with GNU ld, because the host looks strings up by address.

What it does not prove: the same for other constructs. V5 passes every kernel through the loader.

    checks/B2/moved.py --cc CLANG++
"""
import argparse, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rv32 import elf, run
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--cc', required=True)
a = ap.parse_args()
T = '/ref/models/inkling'
G = f'{T}/runtime/sfpi/compiler'
WHEEL = '/opt/venv/lib/python3.10/site-packages/ttnn'
HERE = os.path.dirname(os.path.abspath(__file__))
W = tempfile.mkdtemp(prefix='moved-')
GXX = f'{G}/bin/riscv-tt-elf-g++'
V = subprocess.run([GXX, '-dumpfullversion'], capture_output=True, text=True).stdout.strip()
CLANG = [a.cc, '--target=riscv32-unknown-elf', f'--gcc-install-dir={G}/lib/gcc/riscv-tt-elf/{V}', f'--sysroot={G}/riscv-tt-elf', '-fuse-ld=lld']
FLAGS = ['-std=c++17', '-ffreestanding', '-fno-exceptions', '-fno-rtti', '-w', '-nostdlib', f'-T{T}/runtime/hw/toolchain/blackhole/kernel_brisc.ld',
         '-Wl,--emit-relocs', '-Wl,-z,max-page-size=16', '-Wl,--no-warn-rwx-segments', '-Wl,--defsym=__fw_export_text_end=0x4000',
         '-Wl,--defsym=__fw_export_ldm_end=0x20000']
SOURCE = '''
#define N __attribute__((noinline))
typedef int (*F)(int);
volatile int sum;
N int a(int x) { sum = sum + x; return x + 1; }
N int b(int x) { sum = sum ^ x; return x * 3; }
N int c(int x) { sum = sum - x; return x ^ 5; }
N int d(int x) { sum = sum + 2 * x; return x + 11; }
N int e(int x) { sum = sum * 3; return x - 7; }
N int jumps(int x, int y) {
  switch (x) {
  case 0: a(y); return 1;
  case 1: b(y + 1); return 7;
  case 2: c(y * 2); return 5;
  case 3: d(y ^ 3); return 11;
  case 4: e(4); return y;
  case 5: a(9); b(1); return 13;
  case 6: c(77); return 21;
  }
  return 0;
}
N F pick(int x) {
  switch (x) { case 0: return a; case 1: return b; case 2: return c; case 3: return d; case 4: return e; case 5: return b; }
  return 0;
}
N int call(int x) {
  F f;
  switch (x) { case 0: f = c; break; case 1: f = b; break; case 2: f = a; break; case 3: f = e; break; default: f = d; }
  return f(x);
}
N int use(const F *t, int i) { return t[i](i); }
N int local(int i) { F t[] = {a, b, c, d}; return t[i & 3](i); }
N int escape(int i) { F t[] = {a, b, c, d, e, a, b, c, d, e, a, b, c, d, e, a, b, c}; return use(t, i); }
struct S { F f; int x; F g; int y[4]; };
N int in(const S *s, int i) { return s->f(i) + s->g(s->x) + s->y[i & 3]; }
N int object(int i) { S s = {a, 1, b, {1, 2, 3, 4}}; return in(&s, i); }
N int labels(int i, int y) {
  const void *t[] = {&&l0, &&l1, &&l2, &&l3};
  goto *t[i & 3];
l0: a(y); return 1;
l1: b(y); return 4;
l2: c(y); return y;
l3: return e(y);
}
extern "C" __attribute__((section(".start"))) int _start() {
  unsigned h = 1;
  sum = 5;
  for (int i = 0; i < 8; ++i) {
    h = h * 31 + jumps(i, i + 3);
    if (i < 6) h = h * 31 + pick(i)(i);
    h = h * 31 + call(i); h = h * 31 + local(i); h = h * 31 + escape(i); h = h * 31 + object(i); h = h * 31 + labels(i, h & 255);
    h = h * 31 + sum;
  }
  return h;
}
'''
TABLE = SOURCE.replace('  F t[] = {a, b, c, d}; return', '  static const F t[] = {a, b, c, d}; return') + '''
extern const F table[]; const F table[] = {a, b, c, d};
N int through(int i) { return use(table, i); }
'''
TABLE = TABLE.replace('  return h;\n', '  return h + through(sum & 3);\n').replace('extern "C" __attr', 'int through(int);\nextern "C" __attr')
STRINGS = '''
extern char __device_print_strings_info_start[], __device_print_strings_start[];
struct Info { const char *format, *file; unsigned line; };
__attribute__((section(".device_print_strings"), used)) static const char pad[] = "0123";
__attribute__((section(".device_print_strings"), used)) static const char format[] = "x = {}";
__attribute__((section(".device_print_strings"), used)) static const char file[] = "kernel.cpp";
__attribute__((section(".device_print_strings_info"), used)) static Info first = {format, file, 12};
__attribute__((section(".device_print_strings_info"), used)) static Info second = {pad, file, 13};
extern "C" __attribute__((section(".start"))) unsigned _start() {
  return ((unsigned)&second - (unsigned)__device_print_strings_info_start) / sizeof(Info) + (unsigned)format;
}
'''
bad = []


def build(cc, name, source, *flags):
    open(f'{W}/{name}.cc', 'w').write(source)
    out = f'{W}/{name}.elf'
    r = subprocess.run([*cc, *FLAGS, *flags, f'{W}/{name}.cc', '-o', out], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f'moved FAIL: {name} {" ".join(flags)} does not link: {r.stderr[:800]}')
    return out


r = subprocess.run(['clang++-20', '-std=c++20', '-O1', f'-I{T}', f'{HERE}/../v5/loader.cpp', '-o', f'{W}/loader', f'-L{WHEEL}/build/lib',
                    f'-Wl,-rpath,{WHEEL}/build/lib', '-ltt_metal', '-Wl,--allow-shlib-undefined'], capture_output=True, text=True)
if r.returncode:
    sys.exit(f'moved FAIL: cannot build the loader tool: {r.stderr[-800:]}')


def load(path):
    """None, or why the loader refuses the program. The result is in path.xip."""
    r = subprocess.run([f'{W}/loader'], input=f'{path}\t{path}.xip\n', capture_output=True, text=True)
    line = next((l for l in r.stdout.splitlines() if l.startswith(('ok\t', 'bad\t'))), f'bad\t\tthe loader stopped: {r.stderr[-200:]}')
    return None if line.startswith('ok') else line.split('\t')[2].split(' backtrace')[0]


wanted = run(build([GXX], 'reference', SOURCE, '-mcpu=tt-bh', '-O1'))
if not isinstance(wanted, int):
    sys.exit(f'moved FAIL: the reference {wanted}')
n = 0
for cpu in ('tt-bh', 'tt-bh-tensix'):
    for level in ('-O0', '-O1', '-O2', '-O3', '-Os'):
        for lto in ([], ['-flto']):
            what = f'{cpu} {level} {" ".join(lto)}'.strip()
            path = build(CLANG, f'k{n}', SOURCE, f'-mcpu={cpu}', level, *lto)
            n += 1
            if why := load(path):
                bad.append(f'{what}: the loader refuses it: {why}')
                continue
            for move in (0, 0x5000):
                if (got := run(f'{path}.xip', move)) != wanted:
                    bad.append(f'{what}, moved by {move:#x}: result {got}, GCC {wanted}')

for who, cc in (('GCC', [GXX]), ('LLVM', CLANG)):
    why = load(build(cc, f'table-{who}', TABLE, '-mcpu=tt-bh', '-O2'))
    if not why or 'dynamic relocations' not in why:
        bad.append(f'a table of functions in the source, built by {who}, is not refused by the loader: {why}')

got = {}
for who, cc in (('GCC and GNU ld', [GXX]), ('LLVM and lld', CLANG)):
    path = build(cc, f'strings-{who[0]}', STRINGS, '-mcpu=tt-bh', '-O2')
    why = load(path)
    secs, syms, _ = elf(path)
    here = {s[0]: s[3] for s in secs if s[0].startswith('.device_print')}
    text, info = (next(s for s in secs if s[0] == n) for n in ('.device_print_strings', '.device_print_strings_info'))
    # What the host does with each entry: find the string by its address.
    words = [int.from_bytes(info[4][o:o + 4], 'little') for o in range(0, len(info[4]), 4)]
    find = lambda w: text[4][w - text[3]:].split(b'\0')[0].decode() if 0 <= w - text[3] < text[5] else hex(w)
    got[who] = here, sorted((find(words[i]), find(words[i + 1]), words[i + 2]) for i in range(0, len(words) - 2, 3)), why
    if run(path) - next(w for w in words if find(w) == 'x = {}') not in (0, 1):
        bad.append(f'{who}: the code and the table have different addresses for a string')
if len({str(v) for v in got.values()}) != 1 or None not in next(iter(got.values())) or '.device_print_strings' not in next(iter(got.values()))[0]:
    bad.append(f'sections of DEVICE_PRINT: {got}')

for b in bad:
    print('FAIL', b[:700])
print(f'moved {"FAIL" if bad else "PASS"}: {n} programs loaded and run at two addresses, 2 refused as they should be, DEVICE_PRINT strings, {len(bad)} wrong')
if bad: print('files:', W)
sys.exit(bool(bad))
