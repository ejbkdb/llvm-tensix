#!/usr/bin/env python3
"""A byte that is stored in a structure is there when the structure is read as words, and the other way round (B2).

GCC lets an access of character type touch any object. tt-metal's DEVICE_PRINT needs that: it stores a byte of a record and reads
the record as words. clang looks at the place of the member as well unless -no-struct-path-tbaa is given, which the driver does for these
processors, and drops or moves the store. No message says so.

  RUN    char_member/store.cc and load.cc have a known answer. They are built for both processors, with -O0 to -Os, with and without
         link-time optimisation, also with tt-metal's options, and run by an interpreter. checks/v3/run.py runs them on the simulator.
  TAGS   In the bitcode of -flto, before any pass has removed something, no tag for alias analysis may name a structure and a place in it.
         A tag with a place would let the linker drop the store after all.
  OLD    With -fstruct-path-tbaa, LLVM's default, both parts must fail. That shows that they can see the fault.

What it does not prove: the same for files that are not compiled by the driver. `clang -cc1` alone has LLVM's default.

    checks/B2/char_member.py --cc CLANG++
"""
# Covers: FND-052
import argparse, os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from rv32 import elf, run
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--cc', required=True)
a = ap.parse_args()
G = '/ref/models/inkling/runtime/sfpi/compiler'
W = tempfile.mkdtemp(prefix='char-')
BASE = [a.cc, '--target=riscv32-unknown-elf', '-std=c++17', '-w', '-DSCALAR']
METAL = ['-fno-exceptions', '-fno-rtti', '-ffast-math', '-fno-finite-math-only', '-fsigned-zeros', '-fno-associative-math',
         '-fno-use-cxa-atexit', '-ffreestanding']
ANSWER = {'store': 0x40021005, 'load': 0x1040}
bad, builds, tags = [], 0, 0


def build(name, args):
    exe = f'{W}/{name}.elf'
    main = f'{W}/{name}.cc'
    with open(main, 'w') as f:
        f.write(f'#include "{HERE}/char_member/{name}.cc"\n'
                'extern "C" __attribute__((section(".start"))) int _start() { return int(answer()); }\n')
    r = subprocess.run([*BASE, *args, '-ffreestanding', '-nostdlib', '-fuse-ld=lld', '-Wl,-Ttext=0x10000', '-Wl,-e,_start', '-o', exe, main,
                        f'{W}/lib.o'], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f'{name} {" ".join(args)} does not build: {r.stderr[:400]}')
    return run(exe) & 0xffffffff


def places(name, args):
    """How many tags of the bitcode name a structure as the base of an access, and how many tags there are."""
    bc, ll = f'{W}/{name}.bc', f'{W}/{name}.ll'
    subprocess.run([*BASE, *args, '-Xclang', '-disable-llvm-passes', '-c', '-o', bc, f'{HERE}/char_member/{name}.cc'], check=True)
    subprocess.run([a.cc, '--target=riscv32-unknown-elf', '-w', '-x', 'ir', '-Xclang', '-disable-llvm-passes', '-S', '-emit-llvm', '-o', ll, bc], check=True)
    text = open(ll).read()
    used = set(re.findall(r'!tbaa (!\d+)', text))
    found = dict(re.findall(r'^(!\d+) = !\{(!\d+, !\d+), i64 \d+', text, re.M))
    return sum(len(set(found[t].split(', '))) == 2 for t in used), len(used)


# The compiler may call these for a structure. They must not be turned into calls of themselves.
with open(f'{W}/lib.c', 'w') as f:
    f.write('void *memcpy(void *d, const void *s, unsigned n) { for (unsigned i = 0; i < n; ++i) ((volatile char *)d)[i] = ((char *)s)[i]; return d; }\n'
            'void *memset(void *d, int c, unsigned n) { for (unsigned i = 0; i < n; ++i) ((volatile char *)d)[i] = c; return d; }\n')
subprocess.run([a.cc, '--target=riscv32-unknown-elf', '-mcpu=tt-bh', '-O1', '-w', '-x', 'c', '-c', '-o', f'{W}/lib.o', f'{W}/lib.c'], check=True)

for name, want in ANSWER.items():
    for cpu in 'tt-bh', 'tt-bh-tensix':
        for opt in '-O0', '-O1', '-O2', '-O3', '-Os':
            for lto in [], ['-flto']:
                for more in [], METAL:
                    args = [f'-mcpu={cpu}', opt, *lto, *more]
                    got = build(name, args)
                    builds += 1
                    if got != want:
                        bad.append(f'{name} {" ".join(args)}: {got:#x} instead of {want:#x}')
        n, all_ = places(name, [f'-mcpu={cpu}', '-O2', '-flto'])
        tags += all_
        if n or not all_:
            bad.append(f'{name} -mcpu={cpu} -flto: {n} of {all_} tags name a place in a structure')
    old = ['-mcpu=tt-bh', '-O2', '-fstruct-path-tbaa']
    if build(name, old) == want:
        bad.append(f'{name} gives the right answer with -fstruct-path-tbaa too, so this check sees nothing')
    if not places(name, [*old, '-flto'])[0]:
        bad.append(f'{name}: no tag names a place with -fstruct-path-tbaa, so this check sees nothing')

print('\n'.join(bad[:20]))
print(f'char member {"FAIL" if bad else "PASS"}: {builds} programs run, {tags} tags read, {len(ANSWER)} programs wrong with LLVM\'s default as they should be, '
      f'{len(bad)} wrong')
sys.exit(bool(bad))
