#!/usr/bin/env python3
"""A model of the vector unit and its lane mask. Runs a compiled `void program()` and gives what is in Dst afterwards.

  model.py <object, assembly or linked file> [--in <4,096-byte input>] [--split-mad] [--trace]

It reads the instruction words themselves, so it takes GCC's output and LLVM's alike. It also runs the RISC-V code around the
vector instructions (loops, addresses, instructions sent through the instruction buffer), the replay buffer, and MOPs of the kind that
ckernel_template programs (two loops).
The mask follows the pages SFPENCC, SFPPUSHC, SFPPOPC, SFPCOMPC, SFPSETCC, SFPIADD, SFPLZ, SFPEXEXP, SFPGT and SFPLE of Tenstorrent's
instruction documents. checks/masks/run.py proves it against the simulator, lane for lane.

A program that breaks a rule of the mask stops the model: a push onto a full stack, a pop from an empty one, a program that
returns with entries on the stack or with lanes off.
Leaves out, and stops at: SFPLOADMACRO, random rounding, and instructions of other units. It does not model time, so a missing
wait goes unseen here: that is the hazard checker's work.
--split-mad computes each merged multiply-add as a multiply, rounded, then an add. If that turns the result of one build into the
result of the other, merging is the whole difference between them.
"""
import argparse, os, struct, subprocess, sys, tempfile
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sfpu as s

BIN = '/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-'
BUFFER, STACK, RETURN = 0xffe40000, 0x80000, 0xdead0000
MOP_CONFIG = 0xffb80000  # the nine words of a MOP's template, in the order of ckernel_template::program
PC_BUFFER, PC_BUFFER_POINTER = 0xffe80000, 0x90000  # ckernel's variable pc_buf_base, which is in no object of a program alone, and what it holds
NOTHING = 0x02000000  # NOP: this place of a MOP's template is empty
M32 = 0xffffffff
NAMES = {0x04: 'REPLAY', 0x37: 'SETRWC', 0x38: 'INCRWC', 0x02: 'NOP', 0x70: 'SFPLOAD', 0x71: 'SFPLOADI', 0x72: 'SFPSTORE',
         0x73: 'SFPLUT', 0x74: 'SFPMULI', 0x75: 'SFPADDI', 0x76: 'SFPDIVP2', 0x77: 'SFPEXEXP', 0x78: 'SFPEXMAN', 0x79: 'SFPIADD',
         0x7a: 'SFPSHFT', 0x7b: 'SFPSETCC', 0x7c: 'SFPMOV', 0x7d: 'SFPABS', 0x7e: 'SFPAND', 0x7f: 'SFPOR', 0x80: 'SFPNOT',
         0x81: 'SFPLZ', 0x82: 'SFPSETEXP', 0x83: 'SFPSETMAN', 0x84: 'SFPMAD', 0x85: 'SFPADD', 0x86: 'SFPMUL', 0x87: 'SFPPUSHC',
         0x88: 'SFPPOPC', 0x89: 'SFPSETSGN', 0x8a: 'SFPENCC', 0x8b: 'SFPCOMPC', 0x8c: 'SFPTRANSP', 0x8d: 'SFPXOR',
         0x8e: 'SFPSTOCHRND', 0x8f: 'SFPNOP', 0x90: 'SFPCAST', 0x91: 'SFPCONFIG', 0x92: 'SFPSWAP', 0x93: 'SFPLOADMACRO',
         0x94: 'SFPSHFT2', 0x95: 'SFPLUTFP32', 0x96: 'SFPLE', 0x97: 'SFPGT', 0x98: 'SFPMUL24', 0x99: 'SFPARECIP'}
MIN_LANES = {1: 0xffffffff, 2: 0x0000ffff, 3: 0x00ff00ff, 4: 0xff0000ff, 5: 0x000000ff, 6: 0x0000ff00, 7: 0x00ff0000,
             8: 0xff000000, 9: 0}


class Fault(Exception):
    """The program did something the vector unit's rules forbid."""


class Unknown(Exception):
    """The program uses something this model does not have."""


def sign(x, bits):
    x &= (1 << bits) - 1
    return x - (1 << bits) if x >> (bits - 1) else x


def bits(m):
    return np.array([m >> i & 1 for i in range(32)], bool)


def hexlanes(b):
    return f'{sum(1 << i for i in range(32) if b[i]):08x}'


BOOL = {1: lambda a, b: b, 2: lambda a, b: ~b, 3: lambda a, b: a & b, 4: lambda a, b: a | b, 5: lambda a, b: a & ~b,
        6: lambda a, b: a | ~b, 7: lambda a, b: ~a & b, 8: lambda a, b: ~a | b, 9: lambda a, b: ~a & ~b,
        10: lambda a, b: ~a | ~b, 11: lambda a, b: a != b, 12: lambda a, b: a == b}


class Vector:
    """L0 to L15, Dst as 96 vectors of 32 words (V3's order), the flags, their stack, and the replay buffer."""

    def __init__(self, dst, split=False, trace=None):
        self.dst = dst.astype(np.uint32).reshape(96, 32).copy()
        self.l = np.zeros((16, 32), np.uint32)
        self.l[:8] = self.dst[64:72]  # as V3's driver leaves them
        self.l[8], self.l[10], self.l[11] = 0x3f56594b, s.ONE, s.MINUS_ONE
        self.l[15] = np.arange(32) * 2
        self.flags = np.ones(32, bool)
        self.use = np.ones(32, bool)
        self.stack = []
        self.rwc = self.rwc_cr = 0
        self.replay, self.record = [None] * 32, []
        self.mop = [None] * 9  # the template for the next MOP
        self.split, self.trace = split, trace
        self.merged = 0      # multiply-adds with both parts at work
        self.count = {}
        self.modes = set()   # (instruction, its lowest four bits) that ran
        self.stored = {}     # vector of Dst: number, word and mask of its last store
        self.sums = []       # (a, b, c, lanes) for each a * b + c that ran, with the signs of the mode bits applied. A product has c = 0, a sum a = 1
        self.signs = []      # (x, lanes) for each sign change
        self.n = 0

    def on(self):
        return self.flags | ~self.use

    def push(self, w):
        """One instruction word, as the coprocessor receives it. A MOP becomes its instructions in front of the replay buffer."""
        if w >> 24 == 1:
            for x in self.expand(w):
                self.push(x)
            return
        if self.record:
            if w >> 24 == 4:
                raise Fault('a REPLAY inside a recording')
            i, run = self.record.pop(0)
            self.replay[i] = w
            if not run:
                return
        elif w >> 24 == 4:
            start, n = w >> 14 & 31, w >> 4 & 63
            if w & 1:
                self.record = [((start + i) % 32, w >> 1 & 1) for i in range(n)]
            else:
                for i in range(n):
                    if self.replay[(start + i) % 32] is None:
                        raise Fault('replays an entry that was never recorded')
                    self.step(self.replay[(start + i) % 32])
            return
        self.step(w)

    def expand(self, w):
        """What a MOP stands for."""
        if not w >> 23 & 1 or None in self.mop:
            raise Unknown(f'MOP {w:08x} of another kind, or without a template')
        outer, inner, start, end0, end1, first, second, last_of_all, last = self.mop
        for j in range(outer):
            yield from [start] * (start != NOTHING)
            for i in range(inner):
                ops = [first] + [second] * (second != NOTHING)
                if i == inner - 1:
                    ops[-1] = last_of_all if j == outer - 1 else last
                yield from ops
            yield from [x for x in (end0, end1) if x != NOTHING]

    def put(self, d, x, lanes=None):
        if d < 8:
            self.l[d] = np.where(self.on() if lanes is None else lanes, x, self.l[d])

    def flag(self, x):
        """New flags in the lanes that are on. Lanes that are off keep theirs."""
        self.flags = np.where(self.on(), x, self.flags)

    def address(self, w):
        a = (w & 0x3ff) + self.rwc
        if a & 1 or a >= 192:
            raise Unknown(f'Dst address {a}')
        return a >> 1

    def step(self, w):
        op = w >> 24
        name = NAMES.get(op)
        if name is None:
            raise Unknown(f'instruction {w:08x}')
        self.n += 1
        self.count[name] = self.count.get(name, 0) + 1
        self.modes.add((name, w & 15))
        before = self.on() if self.trace is not None else None
        getattr(self, name)(w, w >> 12 & 0xfff, w >> 8 & 15, w >> 4 & 15, w & 15)
        if self.trace is not None:
            self.trace.append((self.n, w, name, before, self.on(), len(self.stack)))

    # Other units
    def NOP(self, w, *_):
        pass

    SFPNOP = NOP

    def INCRWC(self, w, *_):
        if w >> 18 & 4:
            self.rwc_cr += w >> 14 & 15
            self.rwc = self.rwc_cr
        else:
            self.rwc += w >> 14 & 15

    def SETRWC(self, w, *_):
        if w >> 22 & 3 or w >> 18 & 15 & ~4 or w & 63 & ~4:
            raise Unknown(f'SETRWC {w:08x}')
        if w & 4:
            self.rwc = self.rwc_cr = (w >> 14 & 15) + (self.rwc_cr if w >> 18 & 4 else 0)

    # Dst
    def SFPLOAD(self, w, *_):
        d, mode, x = w >> 20 & 15, w >> 16 & 15, self.dst[self.address(w)]
        if w >> 13 & 7 != 7 or mode not in (0, 3, 4, 7, 9, 12, 14, 15):
            raise Unknown(f'SFPLOAD mode {mode}, address mode {w >> 13 & 7}')
        if mode in (7, 9, 14, 15):  # 16 bits, as they lie in Dst: sign, 7 bits of mantissa, exponent. The other half stays with 14 and 15, else it is 0
            a = self.address(w)
            if a & 4:
                raise Unknown('SFPLOAD of 16 bits from the lower halves of 32-bit rows')
            x = self.dst[a & 3 | a >> 1 & ~3]  # lang.half_row
            h = x >> 16 & 0x8000 | (x >> 16 & 0x7f) << 8 | x >> 23 & 0xff
            old = self.l[d] if mode >= 14 else s.full(0)
            x = old & 0xffff0000 | h if mode in (9, 14) else old & 0xffff | h << 16
        self.put(d, x)

    def SFPSTORE(self, w, *_):
        r, mode, a = w >> 20 & 15, w >> 16 & 15, self.address(w)
        x = self.l[r]
        if w >> 13 & 7 != 7 or mode not in (0, 3, 4, 7, 9, 12) or r >= 12:
            raise Unknown(f'SFPSTORE mode {mode}, address mode {w >> 13 & 7}, L{r}')
        x = s.flush(x) if mode in (0, 3) else s.raw(x << 16 | x >> 16) if mode == 9 else s.raw(x) if mode == 7 else x
        self.dst[a] = np.where(self.on(), x, self.dst[a])
        self.stored[a] = (self.n, w, self.on())

    def SFPLOADI(self, w, *_):
        d, mode, i = w >> 20 & 15, w >> 16 & 15, w & 0xffff
        if d > 7:
            raise Unknown(f'SFPLOADI to L{d}')
        if mode in (8, 10):
            self.put(d, self.l[d] & 0xffff | i << 16 if mode == 8 else self.l[d] & 0xffff0000 | i)
        elif mode in (0, 1, 2, 4):
            self.put(d, s.full(i << 16 if mode == 0 else i if mode == 2 else sign(i, 16) if mode == 4 else
                               (i >> 15) << 31 | ((i >> 10 & 31) + 112) << 23 | (i & 1023) << 13))
        else:
            raise Unknown(f'SFPLOADI mode {mode}')

    # Arithmetic
    def SFPMAD(self, w, i, c, d, m):
        if m & 12:
            raise Unknown('SFPMAD with a register number from L7')
        va, vb = w >> 16 & 15, w >> 12 & 15
        a, b, c_ = self.l[va], self.l[vb], self.l[c]
        a = a ^ np.uint32(s.SIGN) if m & 1 else a
        c_ = c_ ^ np.uint32(s.SIGN) if m & 2 else c_
        if 10 not in (va, vb) and c != 9:
            self.merged += 1
            if self.split:
                return self.put(d, s.add(s.mul(a, b), c_))
        self.sum(d, a, b, c_)

    SFPADD = SFPMUL = SFPMAD

    def sum(self, d, a, b, c):
        self.sums.append((a.copy(), b.copy(), c.copy(), self.on()))
        self.put(d, s.mad(a, b, c))

    def SFPADDI(self, w, i, c, d, m):
        self.sum(d, s.full((w >> 8 & 0xffff) << 16), s.full(s.ONE), self.l[d] ^ np.uint32((m >> 1 & 1) << 31))

    def SFPMULI(self, w, i, c, d, m):
        self.sum(d, s.full((w >> 8 & 0xffff) << 16), self.l[d] ^ np.uint32((m >> 1 & 1) << 31), s.full(0))

    def SFPMUL24(self, w, i, c, d, m):
        if m & 14 or (self.l[c] >> 23 & 255).any():
            raise Unknown('SFPMUL24 with an addend or a register number from L7')
        self.put(d, s.mul24(self.l[w >> 16 & 15], self.l[w >> 12 & 15], m & 1))

    def SFPLUT(self, w, *_):
        self.put(w >> 20 & 15, s.lut(self.l, w >> 16 & 15))

    def SFPLUTFP32(self, w, i, c, d, m):
        self.put(d, s.lutfp32(self.l, m))

    def SFPARECIP(self, w, i, c, d, m):
        self.put(d, s.arecip(self.l[w >> 12 & 15], self.l[c], m))

    def SFPIADD(self, w, i, c, d, m):
        b = s.full(sign(i, 12)) if m & 1 else 0 - self.l[d] if m & 2 else self.l[d]
        on, r = self.on(), self.l[c] + b
        self.put(d, r)
        if d < 8 and not m & 4:
            self.flags = np.where(on, r >> 31 == 1, self.flags)
        if d < 8 and m & 8:
            self.flags = np.where(on, ~self.flags, self.flags)

    def SFPSHFT(self, w, i, c, d, m):
        x, n = self.l[d], self.l[c]
        if m & 1:
            x, n = n if m & 4 else x, s.full(sign(i, 12))
        self.put(d, s.shift(x, n, m & 2))

    def SFPAND(self, w, i, c, d, m):
        self.put(d, self.l[i & 15 if m & 1 else d] & self.l[c])

    def SFPOR(self, w, i, c, d, m):
        self.put(d, self.l[i & 15 if m & 1 else d] | self.l[c])

    def SFPXOR(self, w, i, c, d, m):
        self.put(d, self.l[d] ^ self.l[c])

    def SFPNOT(self, w, i, c, d, m):
        self.put(d, ~self.l[c])

    def SFPABS(self, w, i, c, d, m):
        self.put(d, s.abs_(self.l[c], m & 1))

    def SFPDIVP2(self, w, i, c, d, m):
        self.put(d, s.divp2(self.l[c], i & 255, m & 1))

    def SFPEXMAN(self, w, i, c, d, m):
        self.put(d, s.exman(self.l[c], not m & 1))

    def SFPSETEXP(self, w, i, c, d, m):
        b = self.l[d]
        self.put(d, s.setexp(self.l[c], s.full(i & 255) if m & 1 else b >> 23 if m & 2 else b))

    def SFPSETMAN(self, w, i, c, d, m):
        self.put(d, s.setman(self.l[c], s.full(i << 11) if m & 1 else self.l[d]))

    def SFPSETSGN(self, w, i, c, d, m):
        self.put(d, s.setsgn(self.l[c], s.full(i & 1) if m & 1 else self.l[d] >> 31))

    def SFPCAST(self, w, i, c, d, m):
        self.put(d, s.cast(self.l[c], m))

    def SFPSTOCHRND(self, w, i, c, d, m):
        rnd = w >> 21 & 7
        if rnd not in (0, 2):
            raise Unknown('SFPSTOCHRND with random rounding')
        self.put(d, s.stochrnd(self.l[c], m & 7, rnd, s.full(w >> 16 & 31) if m & 8 else self.l[w >> 12 & 15]))

    # Moves
    def SFPMOV(self, w, i, c, d, m):
        if m & 8 or m & 4:
            raise Unknown(f'SFPMOV mode {m}')
        if m & 1:
            self.signs.append((self.l[c].copy(), self.on()))
        self.put(d, self.l[c] ^ np.uint32((m & 1) << 31), np.ones(32, bool) if m == 2 else None)

    def SFPCONFIG(self, w, i, c, d, m):
        if not 11 <= d <= 14 or m not in (0, 1):
            raise Unknown(f'SFPCONFIG of {d}, mode {m}')
        on = np.tile(self.on()[:8], 4)
        x = s.full({11: 0xbf800000, 12: 0x3b000000, 13: 0xbf2cc4c7, 14: 0xbeb08ff9}[d]) if m else np.tile(self.l[0][:8], 4)
        self.l[d] = np.where(on, x, self.l[d])

    def SFPSWAP(self, w, i, c, d, m):
        vc, vd = self.l[c].copy(), self.l[d].copy()
        go = self.on() & (np.ones(32, bool) if m == 0 else s.swaps(vc, vd, bits(MIN_LANES[m])))
        self.put(c, vd, go)
        self.put(d, vc, go)

    def SFPTRANSP(self, w, *_):
        on = self.on().reshape(4, 8)
        for base in (0, 4):
            x = self.l[base:base + 4].reshape(4, 4, 8)
            self.l[base:base + 4] = np.where(on, x.transpose(1, 0, 2), x).reshape(4, 32)

    def SFPSHFT2(self, w, i, c, d, m):
        if m == 5:
            return self.put(d, s.shift(self.l[i & 15], self.l[c], False))
        if m not in (3, 4):
            raise Unknown(f'SFPSHFT2 mode {m}')
        x = np.roll(self.l[c].reshape(4, 8), 1, 1)
        if m == 4:
            x[:, 0] = 0
        self.put(d, x.reshape(32))

    # The mask
    def SFPENCC(self, w, i, c, d, m):
        if m & 2:
            self.use = np.full(32, bool(i & 1))
        elif m & 1:
            self.use = ~self.use
        self.flags = np.full(32, bool(i & 2) if m & 8 else True)

    def SFPPUSHC(self, w, i, c, d, m):
        if m == 0:
            if len(self.stack) == 8:
                raise Fault('push onto a full mask stack')
            self.stack.append((self.flags, self.use))
            return
        if not self.stack:
            raise Fault('changes the top of an empty mask stack')
        if m == 13:
            self.flags = ~self.flags
        flags = self.flags if m == 13 else np.full(32, m == 14) if m >= 14 else BOOL[m](self.stack[-1][0], self.flags)
        self.stack[-1] = flags, np.ones(32, bool) if m >= 14 else self.use

    def SFPPOPC(self, w, i, c, d, m):
        if m == 13:
            self.flags = ~self.flags
        elif m >= 14:
            self.flags, self.use = np.full(32, m == 14), np.ones(32, bool)
        elif not self.stack:
            raise Fault('pop from an empty mask stack')
        elif m == 0:
            self.flags, self.use = self.stack.pop()
        else:
            self.flags, self.use = BOOL[m](self.flags, self.stack[-1][0]), self.stack[-1][1]

    def SFPCOMPC(self, w, i, c, d, m):
        flags, use = self.stack[-1] if self.stack else (np.ones(32, bool),) * 2
        self.flags = use & self.use & flags & ~self.flags

    def SFPSETCC(self, w, i, c, d, m):
        x = self.l[c]
        r = (np.zeros(32, bool) if m & 8 else np.full(32, bool(i & 1)) if m & 1 else
             {0: x >> 31 == 1, 2: x != 0, 4: x >> 31 == 0, 6: x == 0}[m])
        self.flag(r & self.use)

    def SFPLZ(self, w, i, c, d, m):
        x, on = self.l[c] & np.uint32(0x7fffffff if m & 4 else M32), self.on()
        self.put(d, s.lz(x))
        if d < 8:
            f = np.where(on & bool(m & 2), x != 0, self.flags)
            self.flags = np.where(on & bool(m & 8), ~f, f)

    def SFPEXEXP(self, w, i, c, d, m):
        r, on = s.exexp(self.l[c], m & 1), self.on()
        self.put(d, r)
        if d < 8:
            f = np.where(on & bool(m & 2), r >> 31 == 1, self.flags)
            self.flags = np.where(on & bool(m & 8), ~f, f)

    def compare(self, r, d, m):
        on = self.on()
        if m & 8:
            self.put(d, np.where(r, M32, 0))
        if m & 1:
            self.flags = np.where(on, r, self.flags)
        if m & 2:
            if not self.stack:
                raise Fault('changes the top of an empty mask stack')
            f, use = self.stack[-1]
            self.stack[-1] = (f | r if m & 4 else f & r), use

    def SFPGT(self, w, i, c, d, m):
        self.compare(s.smaller(self.l[c], self.l[d]), d, m)

    def SFPLE(self, w, i, c, d, m):
        self.compare(~s.smaller(self.l[c], self.l[d]), d, m)


def link(path, out):
    """Give an object or assembly file fixed addresses. Returns the file to load."""
    src = path
    if path.endswith('.s'):
        subprocess.run([BIN + 'g++', '-mcpu=tt-bh-tensix', '-c', '-o', out + '.o', path], check=True, capture_output=True)
        src = out + '.o'
    r = subprocess.run([BIN + 'ld', '--no-relax', '-Ttext=0x1000', '-e', 'program', '--defsym', f'__instrn_buffer={BUFFER:#x}',
                        '--defsym', f'_ZN7ckernel11pc_buf_baseE={PC_BUFFER_POINTER:#x}', '-o', out, src], capture_output=True, text=True)
    if r.returncode:
        raise Unknown('does not link alone: ' + r.stderr[-300:])
    return out


def load(path):
    """Memory and the address of `program` from a linked file."""
    b = open(path, 'rb').read()
    phoff, shoff = struct.unpack_from('<II', b, 28)
    phsize, phn, shsize, shn, _ = struct.unpack_from('<HHHHH', b, 42)
    mem = {}
    for k in range(phn):
        t, off, va, _, fs, _, _, _ = struct.unpack_from('<8I', b, phoff + k * phsize)
        if t == 1:
            data = b[off:off + fs] + b'\0' * (-fs % 4)
            if va % 4:
                raise Unknown('a segment that is not aligned')
            mem.update((va + i, w) for i, (w,) in zip(range(0, len(data), 4), struct.iter_unpack('<I', data)))
    sh = [struct.unpack_from('<10I', b, shoff + k * shsize) for k in range(shn)]
    for h in sh:
        if h[1] == 2:
            names = sh[h[6]][4]
            for o in range(h[4], h[4] + h[5], 16):
                n, v = struct.unpack_from('<II', b, o)
                if b[names + n:b.index(b'\0', names + n)] == b'program':
                    return mem, v
    raise Unknown('no symbol called program')


def riscv(mem, pc, vec, limit=200000):
    """Run from pc until it returns. Vector instructions, inline or through the instruction buffer, go to vec."""
    x = [0] * 32
    x[1], x[2] = RETURN, STACK
    mem[PC_BUFFER_POINTER] = PC_BUFFER

    def read(a, n):
        w = mem.get(a & ~3, 0) >> 8 * (a & 3)
        return w & (1 << 8 * n) - 1

    for _ in range(limit):
        if pc == RETURN:
            return
        if pc not in mem:
            raise Fault(f'jumps to {pc:#x}')
        w = mem[pc]
        if w & 3 != 3:
            vec.push((w >> 2 | w << 30) & M32)
            pc += 4
            continue
        op, rd, f3, r1, r2, f7 = w & 127, w >> 7 & 31, w >> 12 & 7, x[w >> 15 & 31], x[w >> 20 & 31], w >> 25
        i, nxt, v = sign(w >> 20, 12), pc + 4, None
        if op == 0x37:
            v = w & 0xfffff000
        elif op == 0x17:
            v = pc + (w & 0xfffff000)
        elif op == 0x6f:
            v = nxt
            nxt = pc + sign((w >> 31) << 20 | (w >> 12 & 255) << 12 | (w >> 20 & 1) << 11 | (w >> 21 & 1023) << 1, 21)
        elif op == 0x67:
            v, nxt = nxt, r1 + i & ~1 & M32
        elif op == 0x63:
            a, b = (r1, r2) if f3 & 2 else (sign(r1, 32), sign(r2, 32))
            if (a == b if f3 < 2 else a < b) != bool(f3 & 1):
                nxt = pc + sign((w >> 31) << 12 | (w >> 7 & 1) << 11 | (w >> 25 & 63) << 5 | (w >> 8 & 15) << 1, 13)
        elif op == 0x03:
            a = r1 + i & M32
            v = read(a, 1 << (f3 & 3))
            v = sign(v, 8 << (f3 & 3)) if f3 < 4 else v
        elif op == 0x23:
            a, n = r1 + sign(f7 << 5 | rd, 12) & M32, 1 << f3
            if BUFFER <= a < BUFFER + 0x10000:
                vec.push(r2)
            elif MOP_CONFIG <= a < MOP_CONFIG + 36:
                vec.mop[(a - MOP_CONFIG) // 4] = r2
            else:
                m = (1 << 8 * n) - 1 << 8 * (a & 3)
                mem[a & ~3] = mem.get(a & ~3, 0) & ~m | r2 << 8 * (a & 3) & m
        elif op in (0x13, 0x33):
            v = alu(op == 0x33, f3, f7, w >> 20 & 31, r1, r2 if op == 0x33 else i & M32, w)
        elif op == 0x0f:
            pass
        else:
            raise Unknown(f'RISC-V instruction {w:08x} at {pc:#x}')
        if v is not None and rd:
            x[rd] = v & M32
        pc = nxt & M32
    raise Fault(f'still running after {limit} instructions')


def alu(reg, f3, f7, sh, a, b, w):
    sa, sb = sign(a, 32), sign(b, 32)
    if reg:
        sh = b & 31
        k = f7, f3
        if f7 == 1:
            return [a * b, sa * sb >> 32, sa * b >> 32, a * b >> 32, None, None, None, None][f3]
        zb = {(0x20, 0): a - b, (0x20, 7): a & ~b, (0x20, 6): a | ~b, (0x20, 4): ~(a ^ b), (0x10, 2): 2 * a + b, (0x10, 4): 4 * a + b,
              (0x10, 6): 8 * a + b, (5, 4): min(sa, sb), (5, 5): min(a, b), (5, 6): max(sa, sb), (5, 7): max(a, b),
              (0x30, 1): a << sh | a >> (32 - sh), (0x30, 5): a >> sh | a << (32 - sh), (4, 4): a & 0xffff | (b & 0xffff) << 16,
              (4, 7): a & 255 | (b & 255) << 8, (0x20, 5): sa >> sh}
        if k in zb:
            return zb[k]
        if f7:
            raise Unknown(f'RISC-V instruction {w:08x}')
    elif f3 == 1 and f7:
        r = {0: 32 - a.bit_length(), 1: (a & -a).bit_length() - 1 if a else 32, 2: bin(a).count('1'), 4: sign(a, 8), 5: sign(a, 16)}
        if f7 != 0x30 or sh not in r:
            raise Unknown(f'RISC-V instruction {w:08x}')
        return r[sh]
    elif f3 == 5 and f7:
        if f7 == 0x20:
            return sa >> sh
        if f7 == 0x30:
            return a >> sh | a << (32 - sh)
        if w >> 20 == 0x698:
            return int.from_bytes(a.to_bytes(4, 'little'), 'big')
        raise Unknown(f'RISC-V instruction {w:08x}')
    return [a + b, a << sh, int(sa < sb), int(a < b), a ^ b, a >> sh, a | b, a & b][f3]


def run(path, dst, split=False, trace=None):
    """path: object, .s or linked file. dst: 96 vectors in V3's order. Returns the Vector after the program."""
    with tempfile.TemporaryDirectory() as t:
        mem, pc = load(link(path, t + '/linked'))
    vec = Vector(dst, split, trace)
    with np.errstate(over='ignore'):
        riscv(mem, pc, vec)
    if vec.stack:
        raise Fault(f'returns with {len(vec.stack)} entries on the mask stack')
    if vec.record:
        raise Fault('returns inside a recording')
    if not vec.on().all():
        raise Fault(f'returns with lanes off: on are {hexlanes(vec.on())}')
    return vec


def v3_dst(words, stat=None):
    """Dst as V3's driver sets it: 32 input vectors, a pattern in the output, and what the registers start with."""
    stat = np.random.default_rng(0).integers(0, 1 << 32, 1024, dtype=np.uint32) if stat is None else stat
    return np.concatenate([words, np.arange(1024, dtype=np.uint32) | 0xA5A50000, stat]).reshape(96, 32)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('file')
    ap.add_argument('--in', dest='input')
    ap.add_argument('--split-mad', action='store_true')
    ap.add_argument('--trace', action='store_true')
    a = ap.parse_args()
    words = np.fromfile(a.input, '<u4') if a.input else np.arange(1024, dtype=np.uint32)
    trace = [] if a.trace else None
    try:
        vec = run(a.file, v3_dst(words[:1024]), a.split_mad, trace)
    finally:
        for n, w, name, was, now, depth in trace or []:
            print(f'{n:4} {name:11} {w & 0xffffff:06x}  on {hexlanes(was)} -> {hexlanes(now)}  stack {depth}')
    for k in range(32, 64):
        if k in vec.stored:
            print(f'dst_reg[{k}]', ' '.join(f'{x:08x}' for x in vec.dst[k]))
    print('instructions:', ', '.join(f'{k} {v}' for k, v in sorted(vec.count.items())))


if __name__ == '__main__':
    main()
