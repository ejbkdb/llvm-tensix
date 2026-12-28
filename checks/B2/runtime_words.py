#!/usr/bin/env python3
"""Run-time words of Tensix instructions: the program that builds one gives the word of the same instruction with a constant.

  runtime_words.py --cc <clang++> [--seed N]

LLVM's generated test has a small function for each intrinsic whose immediate may be known only at run time. For each, llc makes
two programs: one takes the immediate as an argument, the other has the number in it. A small interpreter for the RISC-V part
runs the first with that number. What it stores to the instruction buffer must be the word that stands in the second.

Three intrinsics take any value at run time and have no field that could hold it (PAS-immvar_expand_2). There the program loads
the two halves into a register and uses that. The expected words are those of a constant that also needs two loads, with the
halves of the number in their place.

The compiler may choose another instruction for a constant, such as a move from a constant register for 0. The expected word is
then that of a constant with the plain instruction, with the number in the field that spec/builtins.yaml gives.

What a pass proves: field, place, cut to width and the rest of the word are right for these intrinsics (PAS-synth_opcode).
What it does not prove: that the constant form is right (V1 and V2 do that), or that the instruction does the right thing.
"""
import argparse, os, random, re, struct, subprocess, sys, tempfile
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--cc', required=True)
ap.add_argument('--seed', type=int, default=1)
a = ap.parse_args()
BIN = os.path.dirname(a.cc)
TEST = os.environ['LLVM_SRC'] + '/llvm/test/CodeGen/RISCV/tensix/skeleton/generated/run-time.ll'
W = tempfile.mkdtemp(prefix='rtw-')
MASK = 0xffffffff
WHOLE = {'sfpiadd_i', 'sfpiadd_i_cc', 'sfpwriteconfig_i'}      # as in checks/K1/gen.py
FIXED = [0, 1, 2, 3, 7, 8, 15, 16, 31, 32, 255, 256, 2047, 2048, 4095, 65535, 65536, MASK]


def code(ir):
    """The words of the function in `ir`, or None and why the compiler refuses it."""
    r = subprocess.run([f'{BIN}/llc', '-mtriple=riscv32', '-mcpu=tt-bh-tensix', '-verify-machineinstrs', '-riscv-tt-insert-waits=0',
                        '-filetype=obj', '-o', f'{W}/o'], input=ir, capture_output=True, text=True)
    if r.returncode:
        return None, r.stderr
    subprocess.run([f'{BIN}/llvm-objcopy', '-O', 'binary', '-j', '.text', f'{W}/o', f'{W}/b'], check=True)
    b = open(f'{W}/b', 'rb').read()
    return struct.unpack(f'<{len(b) // 4}I', b), ''


def signed(v, bits):
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


def run(words, i):
    """The Tensix words that the program issues when a0 is the instruction buffer and a1 is `i`."""
    x, out = [0] * 32, []
    x[10], x[11] = 0x1000, i & MASK
    for w in words:
        if w & 3 != 3:                                  # a Tensix word in the instruction stream is rotated left by 2
            out.append(((w >> 2) | (w << 30)) & MASK)
            continue
        op, rd, f3, s, t, f7 = w & 127, w >> 7 & 31, w >> 12 & 7, w >> 15 & 31, w >> 20 & 31, w >> 25
        imm = signed(w >> 20, 12)
        if op == 0x37: v = w & 0xfffff000                                               # lui
        elif op == 0x13 and f3 == 0: v = x[s] + imm                                     # addi
        elif op == 0x13 and f3 == 1 and f7 == 0: v = x[s] << t                          # slli
        elif op == 0x13 and f3 == 5 and f7 in (0, 32): v = (signed(x[s], 32) if f7 else x[s]) >> t   # srai, srli
        elif op == 0x13 and f3 == 7: v = x[s] & imm                                     # andi
        elif op == 0x33 and f3 == 0 and f7 == 0: v = x[s] + x[t]                        # add
        elif op == 0x33 and f3 == 4 and f7 == 4 and t == 0: v = x[s] & 0xffff           # zext.h
        elif op == 0x33 and f3 == 7 and f7 == 0: v = x[s] & x[t]                        # and
        elif op == 0x23 and f3 == 2 and imm >> 5 == 0 and x[s] == 0x1000 and rd == 0:   # sw to the buffer
            out.append(x[t])
            continue
        elif op == 0x67: return out                                                     # ret
        else: sys.exit(f'runtime words: the interpreter does not know {w:#010x}')
        if rd: x[rd] = v & MASK
    sys.exit('runtime words: no return')


def field(name):
    """(shift, bits) of the run-time immediate in the instruction word, from the spec."""
    entry = re.search(rf'^- id: BLT-{name}$(.*?)(?=^- id:|\Z)', open('spec/builtins.yaml').read(), re.M | re.S)
    line = next(l for l in entry[1].splitlines() if 'run_time:' in l)
    return int(re.search(r'shift: (\d+)', line)[1]) if 'shift:' in line else 0, int(re.search(r'bits: (\d+)', line)[1])


def expected(name, i, plain, program, body):
    """The words for the number `i`, from two constants whose code has the same instructions as `plain`."""
    same = []
    for c in FIXED[1:]:
        words, _ = code(program(re.sub(r'%i\b', str(signed(c, 32)), body)))
        words = run(words, 0) if words else []
        if [w >> 24 for w in words] == [w >> 24 for w in plain] and words not in same:
            same.append(words)
    at = [k for k in range(len(plain)) if len(same) > 1 and same[0][k] != same[1][k]]
    if len(at) != 1:
        sys.exit(f'runtime words: {name}: no constants to compare with')
    shift, bits = field(name)
    mask = (1 << bits) - 1 << shift
    q = list(same[0])
    q[at[0]] = q[at[0]] & ~mask | i << shift & mask
    return q


text = open(TEST).read()
functions = re.findall(r'define void @(\w+)\((.*?)\) nounwind \{\n(.*?)\n\}', text, re.S)
declares = '\n'.join(re.findall(r'^declare.*$', text, re.M))
rnd = random.Random(a.seed)
compared, refused, other, bad = 0, 0, 0, []
for name, args, body in functions:
    def program(b):
        return f'define void @{name}({args}) nounwind {{\n{b}\n}}\n{declares}'
    variable, err = code(program(body))
    if variable is None:
        bad.append(f'{name}: does not compile: {err.strip()[-300:]}')
        continue
    if name in WHOLE:
        HALVES = 0x5678, 0x1234
        words, err = code(program(re.sub(r'%i\b', str(HALVES[1] << 16 | HALVES[0]), body)))
        words = run(words, 0) if words else []
        at = [[k for k, w in enumerate(words) if w >> 24 == 0x71 and w & 0xffff == h] for h in HALVES]     # SFPLOADI
        if [len(k) for k in at] != [1, 1]:
            bad.append(f'{name}: the constant form does not load two halves: {[hex(v) for v in words]} {err}')
            continue
    here = 0
    for i in FIXED + [rnd.getrandbits(rnd.choice((4, 8, 12, 16, 32))) for _ in range(12)]:
        if name in WHOLE:
            here += 1
            p, q = run(variable, i), list(words)
            for (k,), half in zip(at, (i & 0xffff, i >> 16)):
                q[k] = q[k] & 0xffff0000 | half
            if p != q:
                bad.append(f'{name} {i:#x}: run time {[hex(v) for v in p]}, expected {[hex(v) for v in q]}')
            continue
        constant, err = code(program(re.sub(r'%i\b', str(signed(i, 32)), body)))
        if constant is None:            # the constant form has no such value; the run-time form cuts it (interfaces.md section 9)
            refused += 1
            continue
        here += 1
        p, q = run(variable, i), run(constant, i)
        if [w >> 24 for w in p] != [w >> 24 for w in q]:
            other += 1
            q = expected(name, i, p, program, body)
        if p != q or not p:
            bad.append(f'{name} {i:#x}: run time {[hex(v) for v in p]}, constant {[hex(v) for v in q]}')
    compared += here
    if not here:
        bad.append(f'{name}: nothing compared')
for b in bad[:20]:
    print('FAIL', b)
print(f'runtime words {"FAIL" if bad or not functions else "PASS"}: {len(functions)} intrinsics, {compared} words compared, '
      f'{refused} constants out of range, {other} with another instruction, seed {a.seed}, {len(bad)} differ')
sys.exit(bool(bad) or not functions)
