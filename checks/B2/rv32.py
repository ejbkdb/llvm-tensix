"""Reads ELF files and runs small RISC-V programs, for the checks of B2.

The interpreter knows the instructions of Blackhole's cores that compilers use: rv32im with Zba, Zbb and Zbs, and moves, loads and
stores of single floats. It stops at any other. Registers that nobody set hold values that do not look right, and a program that
returns must have kept the saved ones.
"""
import struct, sys


def elf(path):
    """(sections: name, type, flags, address, bytes, size), symbols: name -> (section, value, size), program headers."""
    b = open(path, 'rb').read()
    phoff, shoff = struct.unpack_from('<II', b, 28)
    phn, _, shn, shs = struct.unpack_from('<HHHH', b, 44)
    raw = [struct.unpack_from('<10I', b, shoff + 40 * i) for i in range(shn)]
    names = b[raw[shs][4]:]
    cut = lambda t, o: t[o:t.index(b'\0', o)].decode()
    secs = [(cut(names, s[0]), s[1], s[2], s[3], b[s[4]:s[4] + s[5]] if s[1] != 8 else bytes(s[5]), s[5]) for s in raw]
    syms = {}
    for i, s in enumerate(raw):
        if s[1] == 2:
            tab = secs[s[6]][4]
            for o in range(0, s[5], 16):
                n, v, size, info, _, shndx = struct.unpack_from('<IIIBBH', secs[i][4], o)
                if n: syms[cut(tab, n)] = (shndx, v, size)
    ph = [struct.unpack_from('<8I', b, phoff + 32 * i) for i in range(phn)]
    return secs, syms, [(p[2], b[p[1]:p[1] + p[4]], p[5], p[6]) for p in ph if p[0] == 1]


def sx(v, bits):
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


def run(path, move=0):
    """Run the program from _start until it returns. The result is in a0. Its code is placed `move` bytes further on, its data is not."""
    _, syms, load = elf(path)
    mem = bytearray(0x40000)
    for addr, data, _, flags in load:
        if flags & 1: addr += move
        mem[addr:addr + len(data)] = data
    x, f, M = [0] * 32, [0xdead0000 + i for i in range(32)], 0xffffffff
    for i in range(1, 32): x[i] = 0xbad00000 + i            # a value that nobody passed must not look right
    pc, x[1], x[2], x[3] = syms['_start'][1] + move, 0x3fff0, 0x3f000, syms.get('__global_pointer$', (0, 0))[1]
    saved = x[8:10] + x[18:28] + [x[2]], f[8:10] + f[18:28]
    for _ in range(200000):
        if pc == 0x3fff0:
            if (x[8:10] + x[18:28] + [x[2]], f[8:10] + f[18:28]) != saved: return 'a saved register changed'
            return x[10]
        w, = struct.unpack_from('<I', mem, pc)
        op, rd, f3, s, t, f7 = w & 127, w >> 7 & 31, w >> 12 & 7, w >> 15 & 31, w >> 20 & 31, w >> 25
        i, nxt, v = sx(w >> 20, 12), pc + 4, None
        si = sx(f7 << 5 | rd, 12)
        if op == 0x37: v = w & 0xfffff000
        elif op == 0x17: v = pc + (w & 0xfffff000)
        elif op == 0x6f:
            v, nxt = pc + 4, pc + sx((w >> 31) << 20 | (w >> 12 & 255) << 12 | (w >> 20 & 1) << 11 | (w >> 21 & 1023) << 1, 21)
        elif op == 0x67: v, nxt = pc + 4, (x[s] + i) & 0xfffffffe
        elif op == 0x63:
            A, B = x[s], x[t]
            sA, sB = sx(A, 32), sx(B, 32)
            if {0: A == B, 1: A != B, 4: sA < sB, 5: sA >= sB, 6: A < B, 7: A >= B}[f3]:
                nxt = pc + sx((w >> 31) << 12 | (w >> 7 & 1) << 11 | (w >> 25 & 63) << 5 | (w >> 8 & 15) << 1, 13)
        elif op in (0x03, 0x07):
            n = 1 << (f3 & 3)
            adr = (x[s] + i) & M
            if adr % n: return f'load of {n} bytes from {adr:#x}'
            v = int.from_bytes(mem[adr:adr + n], 'little')
            if op == 0x07: f[rd], v = v, None
            elif f3 < 2: v = sx(v, 8 * n)
        elif op in (0x23, 0x27):
            n = 1 << f3
            adr = (x[s] + si) & M
            if adr % n: return f'store of {n} bytes to {adr:#x}'
            mem[adr:adr + n] = ((f if op == 0x27 else x)[t] & ((1 << 8 * n) - 1)).to_bytes(n, 'little')
        elif op in (0x13, 0x33):
            A, B = x[s], x[t] if op == 0x33 else i & M
            sA, sB, sh, k = sx(A, 32), sx(B, 32), B & 31, f7 if op == 0x33 or f3 in (1, 5) else 0
            key = (k, f3)
            if key == (0, 0): v = A + B
            elif key == (32, 0): v = A - B
            elif key == (0, 1): v = A << sh
            elif key == (0, 2): v = int(sA < sB)
            elif key == (0, 3): v = int(A < B)
            elif key == (0, 4): v = A ^ B
            elif key == (0, 5): v = A >> sh
            elif key == (32, 5): v = sA >> sh
            elif key == (0, 6): v = A | B
            elif key == (0, 7): v = A & B
            elif key == (32, 4): v = ~(A ^ B)
            elif key == (32, 6): v = A | ~B
            elif key == (32, 7): v = A & ~B
            elif key in ((16, 2), (16, 4), (16, 6)): v = (A << f3 // 2) + B                         # sh1add, sh2add, sh3add
            elif op == 0x33 and key == (1, 0): v = A * B
            elif op == 0x33 and key == (1, 3): v = A * B >> 32
            elif op == 0x33 and key == (4, 4) and t == 0: v = A & 0xffff                            # zext.h
            elif op == 0x33 and k == 5: v = {4: min(sA, sB), 5: min(A, B), 6: max(sA, sB), 7: max(A, B)}[f3]
            elif op == 0x13 and key == (48, 1) and t in (4, 5): v = sx(A, 8 if t == 4 else 16)      # sext.b, sext.h
            elif op == 0x33 and key in ((36, 1), (36, 5)): v = A & ~(1 << sh) if f3 == 1 else A >> sh & 1
            elif op == 0x33 and key in ((20, 1), (52, 1)): v = A | 1 << sh if k == 20 else A ^ 1 << sh
            elif op == 0x13 and key == (48, 5) or op == 0x33 and key == (48, 5): v = A >> sh | A << (32 - sh)
            elif op == 0x13 and key == (52, 5) and t == 24: v = int.from_bytes(A.to_bytes(4, 'little'), 'big')     # rev8
            elif op == 0x33 and key == (4, 4): v = A & 0xffff | B << 16                             # pack
        elif op == 0x53 and f7 == 0x78 and f3 == 0: f[rd] = x[s]; pc = nxt; continue
        elif op == 0x53 and f7 == 0x70 and f3 == 0: v = f[s]
        elif op == 0x53 and f7 == 0x10 and f3 == 0: f[rd] = f[s] & 0x7fffffff | f[t] & 0x80000000; pc = nxt; continue
        if v is None and op in (0x13, 0x33, 0x53) or op not in (0x37, 0x17, 0x6f, 0x67, 0x63, 3, 7, 0x23, 0x27, 0x13, 0x33, 0x53):
            sys.exit(f'rv32: the interpreter does not know {w:#010x} at {pc:#x} in {path}')
        if v is not None and rd: x[rd] = v & M
        pc = nxt
    return 'does not end'
