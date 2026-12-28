#!/usr/bin/env python3
"""Follows what stands in the vector registers while a finished kernel runs, by names for values instead of numbers.

  kernels.py tables <folder or ELF>...        at every lookup the table must be in its registers
  kernels.py same <old folder> <new folder>   two builds of the same kernels must do the same, whatever registers they use
  options: --seeds n (24), --steps n (400000), --jobs n, --plant n: plant n mistakes per kernel instead and count those that are found.
           same --plant takes every kernel of the new folder, and also stops one of two equal runs too early: that must be no difference

A lookup (SFPLUT, SFPLUTFP32) reads its table from L0 to L2, or L0 to L2 and L4 to L6. Raw code or an init function puts it there, often long
before, and nothing in the lookup's own code says so. A compiler that keeps a value of its own in one of these registers gives wrong numbers
without any message. That happened (BLT-sfpreadlreg, BLT-sfpwritelreg), and only the final code shows it for certain.

How: a small RISC-V interpreter runs the ELF alone. Hardware registers and memory that nobody wrote answer with made-up values that depend on
the seed, the address and the number of the read, so two builds get the same answers. From the fourth seed on some flags of the program
(words of its own memory that hold 0 or 1) read inverted, which reaches the ways that a lonely core never takes. Every Tensix word is taken in
the order in which it is sent, from the code or pushed, with MOPs and replays written out. An instruction gives its result a name made of its operation, the
names of what it reads and the lane mask, by the register table of spec/instructions.yaml.

tables: a table register may hold a loaded constant, a loaded vector or what it held at the start, but not the result of a calculation.
same: all other instructions, all stores to hardware registers, and the value, mask and place of each SFPSTORE and SFPCONFIG must agree in order.
How much of the code that differs was reached is printed. Code that no seed reached is not judged.
A run that --steps stops shows nothing about what comes behind that point. A difference in front of it is WRONG. Without one the kernel is `not compared`, neither same nor WRONG,
and its number is printed. More --steps settle it, but not if a made-up parameter is the count of a loop.

What a pass proves: the above, for the ways that were run.
What it does not prove: anything about kernels without a lookup in `tables` (the number of lookups is printed, none at all is a failure), about ways that
were not run, about the time an instruction needs (checks/hazards), or that both builds are right in `same`. SFPLOADMACRO counts as one instruction with its
operand; what its recorded parts do to registers is not followed.
Spec: BLT-sfpreadlreg, BLT-sfpwritelreg, BLT-sfplut, ADR-012
"""
import argparse, collections, difflib, os, random, struct, sys, tempfile
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'hazards'))
from table import condition, load, unrot

M = 0xffffffff
LOCAL, HARDWARE, PUSH, MOP_CFG = 0xffb00000, 0xffb10000, 0xffe40000, 0xffb80000
STACK = 0x800          # from here up local memory is stack; its words are not flags
RETURN = 0xdead0000    # no code is there: the program has returned
INSNS = {i.opcode: i for i in load().values()}
ALL = ('all',)         # the lane mask with every lane on


def signed(x):
    return x - (1 << 32) if x >> 31 else x


def mix(*a):
    h = 0x9e3779b97f4a7c15
    for x in a:
        h = ((h ^ x) * 0xbf58476d1ce4e5b9) & (2**64 - 1)
        h ^= h >> 31
    return h


class Elf:
    def __init__(self, path):
        self.bytes = b = open(path, 'rb').read()
        self.entry, ph, sh = struct.unpack_from('<III', b, 24)
        phnum, = struct.unpack_from('<H', b, 44)
        shnum, = struct.unpack_from('<H', b, 48)
        self.memory, self.text, self.offset, self.gp = {}, {}, {}, 0
        for i in range(phnum):
            kind, off, va, pa, size, _, flags, _ = struct.unpack_from('<8I', b, ph + 32 * i)
            if kind != 1:
                continue
            for k in range(size):
                self.memory[va + k & M] = self.memory[pa + k & M] = b[off + k]
            if flags & 1:
                for k in range(0, size & ~3, 4):
                    self.text[va + k], self.offset[va + k] = struct.unpack_from('<I', b, off + k)[0], off + k
        sections = [struct.unpack_from('<10I', b, sh + 40 * i) for i in range(shnum)]
        for s in sections:
            if s[1] == 2:
                names, want = sections[s[6]][4], b'__global_pointer$\0'
                for k in range(s[4], s[4] + s[5], 16):
                    name, value = struct.unpack_from('<II', b, k)
                    if b[names + name:names + name + len(want)] == want:
                        self.gp = value


class Memory:
    """What the program loads and stores. Made-up answers never depend on addresses of code, which two builds do not share."""
    def __init__(self, elf, seed, sent):
        self.bytes, self.seed, self.sent = dict(elf.memory), seed, sent
        self.reads, self.polls, self.mark = collections.Counter(), collections.Counter(), 0

    def polled(self, x):
        """How often this byte was read since the program last sent something."""
        if len(self.sent) != self.mark:
            self.polls.clear()
            self.mark = len(self.sent)
        self.polls[x] += 1
        return self.polls[x]

    def read(self, a, n):
        a &= M
        if a >= HARDWARE:
            self.reads[a] += 1
            h = mix(self.seed, a & ~3, self.reads[a])
            return [0, 1, 2, 3, h >> 8 & 15, h >> 8 & 0xffff, h >> 8 & M, M][h & 7] & (1 << 8 * n) - 1
        return self.flag(a, sum(self.byte(a + k & M) << 8 * k for k in range(n)))

    def byte(self, x):
        word, shift = x & ~3, 8 * (x & 3)
        if x in self.bytes:
            count = self.polled(x)
            if count < 300:
                return self.bytes[x]
            return mix(self.seed, word, count // 64, len(self.sent)) >> 8 >> shift & 255     # it waits here for another core
        if x >= LOCAL:
            return 0
        turn = self.polled(x) // 64     # a loop that waits for a value gets another one now and then
        h = mix(self.seed, word, turn, len(self.sent) if turn else 0) >> 8
        if turn == 0 or turn > 4 and turn % 2:
            h &= 7 if h & 1 else 63
        elif turn < 5:
            h = [0, 0x80808080, 0, 1, M][turn]
        return h >> shift & 255

    def flag(self, a, v):
        if self.seed >= 4 and v < 2 and LOCAL <= a < LOCAL + STACK and mix(self.seed, a) >> 9 & 1:
            return v ^ 1
        return v

    def write(self, a, v, n):
        a &= M
        if a >= HARDWARE:
            self.sent.append(('store', a, v & (1 << 8 * n) - 1))
            return
        for k in range(n):
            self.bytes[a + k & M] = v >> 8 * k & 255


def bitwise(a, b, f3, f7, sh):
    """The one-operand and shift forms of opcode 0x13."""
    if f3 == 1:
        if f7 == 0x30:
            return {0: 32 - a.bit_length(), 1: (a & -a).bit_length() - 1 if a else 32, 2: bin(a).count('1'),
                    4: (a & 255) - (a >> 7 & 1) * 256, 5: (a & 65535) - (a >> 15 & 1) * 65536}[sh]
        return {0: a << sh, 0x14: a | 1 << sh, 0x24: a & ~(1 << sh), 0x34: a ^ 1 << sh}[f7]
    if f7 == 0x34 and sh == 24:
        return int.from_bytes(a.to_bytes(4, 'little'), 'big')
    if f7 == 0x14 and sh == 7:
        return sum(255 << 8 * k for k in range(4) if a >> 8 * k & 255)
    return {0: a >> sh, 0x20: signed(a) >> sh, 0x30: a >> sh | a << 32 - sh, 0x24: a >> sh & 1}[f7]


OPS = {(0, 0): lambda a, b: a + b, (0, 32): lambda a, b: a - b, (1, 0): lambda a, b: a << (b & 31), (2, 0): lambda a, b: signed(a) < signed(b),
       (3, 0): lambda a, b: a < b, (4, 0): lambda a, b: a ^ b, (5, 0): lambda a, b: a >> (b & 31), (5, 32): lambda a, b: signed(a) >> (b & 31),
       (6, 0): lambda a, b: a | b, (7, 0): lambda a, b: a & b, (0, 1): lambda a, b: a * b, (1, 1): lambda a, b: signed(a) * signed(b) >> 32,
       (2, 1): lambda a, b: signed(a) * b >> 32, (3, 1): lambda a, b: a * b >> 32, (2, 16): lambda a, b: a * 2 + b, (4, 16): lambda a, b: a * 4 + b,
       (6, 16): lambda a, b: a * 8 + b, (4, 5): lambda a, b: min(signed(a), signed(b)), (5, 5): lambda a, b: min(a, b),
       (6, 5): lambda a, b: max(signed(a), signed(b)), (7, 5): lambda a, b: max(a, b), (4, 4): lambda a, b: a & 65535 | b << 16,
       (7, 4): lambda a, b: a & 255 | (b & 255) << 8, (7, 32): lambda a, b: a & ~b, (6, 32): lambda a, b: a | ~b, (4, 32): lambda a, b: ~(a ^ b),
       (1, 48): lambda a, b: a << (b & 31) | a >> 32 - (b & 31), (5, 48): lambda a, b: a >> (b & 31) | a << 32 - (b & 31)}
BRANCH = {0: lambda a, b: a == b, 1: lambda a, b: a != b, 4: lambda a, b: signed(a) < signed(b), 5: lambda a, b: signed(a) >= signed(b),
          6: lambda a, b: a < b, 7: lambda a, b: a >= b}
ATOMIC = {0: lambda a, b: a + b, 1: lambda a, b: b, 4: lambda a, b: a ^ b, 8: lambda a, b: a | b, 12: lambda a, b: a & b}


def run(elf, seed, steps):
    """Runs the program. What it sends: ('word', instruction, address), ('store', address, value), ('csr', ...). Then the addresses that ran, and how it
    ended: 'end' (also a jump to itself), 'lost' (a jump through a made-up pointer) or 'cut' (by the limit). An instruction this interpreter does not know is an error, not an end."""
    sent, reached, r, pc = [], set(), [0] * 32, elf.entry
    r[1], r[2], r[3] = RETURN, 0xffb00ff0, elf.gp
    mem = Memory(elf, seed, sent)
    for _ in range(steps):
        if pc == RETURN:
            return sent, reached, 'end'
        w = elf.text.get(pc)
        if w is None:
            return sent, reached, 'lost'
        reached.add(pc)
        if w & 3 != 3:
            sent.append(('word', unrot(w), pc))
            pc += 4
            continue
        op, d, f3, a, b, f7, sh = w & 127, w >> 7 & 31, w >> 12 & 7, r[w >> 15 & 31], r[w >> 20 & 31], w >> 25, w >> 20 & 31
        imm, following, v = signed(w) >> 20, pc + 4, None
        if op == 0x37:
            v = w & 0xfffff000
        elif op == 0x17:
            v = pc + (w & 0xfffff000)
        elif op == 0x6f:
            v = pc + 4
            following = pc + ((w >> 31) * -(1 << 20) | (w >> 12 & 255) << 12 | (w >> 20 & 1) << 11 | (w >> 21 & 1023) << 1) & M
            if following == pc:         # firmware stops with a jump to itself
                return sent, reached, 'end'
        elif op == 0x67:
            v, following = pc + 4, a + imm & M & ~1
        elif op == 0x63:
            if BRANCH[f3](a, b):
                following = pc + ((w >> 31) * -(1 << 12) | (w >> 7 & 1) << 11 | (w >> 25 & 63) << 5 | (w >> 8 & 15) << 1) & M
        elif op == 0x03:
            n = 1 << (f3 & 3)
            v = mem.read(a + imm, n)
            if f3 < 2 and v >> 8 * n - 1:
                v |= M << 8 * n
        elif op == 0x23:
            mem.write(a + ((signed(w) >> 25) << 5 | d), b, 1 << f3)
        elif op == 0x13:
            v = (bitwise(a, b, f3, f7, sh) if f3 in (1, 5) else
                 {0: a + imm, 2: signed(a) < imm, 3: a < (imm & M), 4: a ^ imm, 6: a | imm, 7: a & imm}[f3])
        elif op == 0x33:
            v = OPS[f3, f7](a, b)
        elif op == 0x2f:
            v = mem.read(a, 4)
            mem.write(a, ATOMIC[f7 >> 2](v, b), 4)
        elif op == 0x73 and f3:
            sent.append(('csr', w >> 20, f3, a if f3 < 4 else w >> 15 & 31))
            v = 0
        elif op not in (0x0f, 0x73):     # fence; ebreak, an assertion about parameters, which are made up here
            raise ValueError(f'{pc:#x}: the interpreter does not know {w:#010x}')
        if v is not None and d:
            r[d] = int(v) & M
        pc = following
    return sent, reached, 'cut'


class Vectors:
    """Takes the words one after the other. out: what has to agree between two builds. lookups: (instruction, table registers, those that hold a calculation)."""
    def __init__(self):
        self.L = {r: ('start', r) for r in range(16)}
        self.calculated = set()     # names of values that a calculation has made
        self.mask, self.stack = ALL, []
        self.cfg, self.buffer, self.record, self.skip_high = {}, {}, None, 0
        self.out, self.history, self.lookups = [], 0, []
        self.time, self.written, self.recent, self.places = 0, {}, collections.deque(maxlen=8), set()

    def event(self, *a):
        self.out.append(a)
        self.history = hash((self.history, a))

    def take(self, sent):
        for e in sent:
            if e[0] == 'word' or e[0] == 'store' and e[1] == PUSH:
                self.word(e[1] if e[0] == 'word' else e[2], e[2] if e[0] == 'word' else None)
            else:
                if e[0] == 'store' and MOP_CFG <= e[1] < MOP_CFG + 36:
                    self.cfg[(e[1] - MOP_CFG) // 4] = e[2]
                self.event(*e)
        return self

    def word(self, w, pc=None):
        i = INSNS.get(w >> 24)
        if i is None:
            raise ValueError(f'unknown Tensix instruction {w:#010x}')
        f = i.decode(w)
        if self.record:
            place, left, execute = self.record
            self.buffer[place % 32] = w
            self.record = (place + 1, left - 1, execute) if left > 1 else None
            if not execute:
                return
        if i.name == 'REPLAY':
            first, count = f['start_idx'], f['len'] or 64
            if f['load_mode']:
                self.record = (first, count, f['execute_while_loading'] & 1)
                return
            for k in range(first, first + count):
                if k % 32 in self.buffer:
                    self.word(self.buffer[k % 32])
                else:
                    self.event('replay of a place that was not recorded', k)
        elif i.name == 'MOP_CFG':
            self.skip_high = w & 0xffff
        elif i.name == 'MOP':
            if any(k not in self.cfg for k in range(9)):
                self.event('MOP that was not set up', w)
            else:
                for x in self.mop(f):
                    self.word(x)
        elif i.name.startswith('SFP'):
            if i.name != 'SFPNOP':
                self.vector(i, f, w, pc)
        elif i.name != 'NOP':
            self.event(i.name, w)

    def mop(self, f):
        c, none = self.cfg, lambda x: x >> 24 == 2
        if f['mop_type'] == 0:
            skip = self.skip_high << 16 | f['zmask_lo16_or_loop_count']
            for k in range(f['loop_count'] + 1):
                yield from ([c[7]] + [c[8]] * (c[1] & 1) if skip >> k & 1 else [c[3]] + [c[4], c[5], c[6]] * (c[1] >> 1 & 1) + [c[2]] * (c[1] & 1))
            return
        outer, two = c[0] & 127, not none(c[6])
        inner = (c[1] & 127) * (1 + two)
        for a in range(outer):
            if not none(c[2]):
                yield c[2]
            for b in range(inner):
                yield (c[7] if a == outer - 1 else c[8]) if b == inner - 1 else c[6] if two and b & 1 else c[5]
            if not none(c[3]):
                yield c[3]
                if not none(c[4]):
                    yield c[4]

    def registers(self, uses, f):
        out = []
        for u in uses or []:
            if 'lreg' in u and ('when' not in u or condition(u['when'])(f)):
                r = u['lreg']
                out += r if isinstance(r, list) else [r if isinstance(r, int) else f[r]]
        return out

    def vector(self, i, f, w, pc):
        n, L = i.name, self.L
        reads, writes = self.registers(i.d['reads'], f), self.registers(i.d['writes'], f)
        if len(writes) == 8 and n != 'SFPTRANSP':
            raise ValueError(n + ' that takes the number of its register from L7')
        rest = tuple(v for k, v in f.items() if i.fields.get(k, i.aliases.get(k, {})).get('kind') != 'lreg')     # the number of a register is not part of a value
        a = tuple(L[r] for r in reads)
        if n in ('SFPLUT', 'SFPLUTFP32'):
            table = [r for r in reads if r not in (3, 7)]
            self.lookups.append((n, table, [r for r in table if L[r] in self.calculated]))
            # For planted mistakes: who could have overwritten a table register so that this lookup sees it.
            self.places |= {(p, r) for p, t in self.recent for r in table if self.written.get(r, -1) < t}
        if n == 'SFPSTORE':
            return self.event(n, rest, a, self.mask if f['mod0'] != 10 else ALL)
        if n in ('SFPCONFIG', 'SFPLOADMACRO'):
            self.event(n, w if n == 'SFPCONFIG' else rest, a, self.mask)
            if n == 'SFPLOADMACRO' or 11 <= f['vd'] <= 14:
                L[f['vd']] = hash((n, rest, a, self.mask, self.history))
            return
        if n == 'SFPPUSHC' and not f['mod1']:
            return self.stack.append(self.mask)
        if n == 'SFPPOPC' and not f['mod1']:
            self.mask = self.stack.pop() if self.stack else ('start of the stack',)
            return
        if n in ('SFPPUSHC', 'SFPPOPC', 'SFPCOMPC'):
            self.mask = hash((n, rest, self.mask, tuple(self.stack[-1:])))
            if n == 'SFPPUSHC':
                self.stack[-1:] = [self.mask]
            return
        if n == 'SFPENCC':
            self.mask = ALL if not f['mod1'] & 8 or f['imm12'] & 2 else hash((n, rest, self.mask))
            return
        results, calculation = [hash((n, rest, a, k)) for k in range(len(writes))], True
        if n == 'SFPLOAD':
            results, calculation = [hash((n, rest, a, self.history))], False
            if f['addr_mod'] != 7:     # the others can move the counters
                self.event(n, rest)
        elif n == 'SFPLOADI':
            calculation = False
            if f['mod0'] in (8, 10):     # one half of the register each, the other one stays
                half = lambda x, k: x[k] if isinstance(x, tuple) and x[0] == 'halves' else hash((x, k))
                results = [('halves', half(a[0], 1), f['imm16']) if f['mod0'] == 8 else ('halves', f['imm16'], half(a[0], 2))]
                calculation = a[0] in self.calculated and not (isinstance(a[0], tuple) and a[0][0] == 'halves')
        elif n == 'SFPMOV' and f['mod1'] in (0, 2):
            results, calculation = [a[0]], False
        elif n == 'SFPSWAP' and f['mod1'] == 0:
            results, calculation = [a[1], a[0]], False
        if calculation:
            self.calculated.update(results)
            if pc is not None and 'vd' in i.fields and n not in ('SFPSWAP', 'SFPTRANSP'):
                self.recent.append((pc, self.time))
        always = self.mask == ALL or n == 'SFPMOV' and f['mod1'] == 2 or n == 'SFPLOAD' and f['mod0'] == 10
        changes = i.d['mask']['changes']
        mask = hash((n, rest, a, self.mask)) if changes == 'always' or changes != 'never' and condition(changes)(f) else self.mask
        for r, v in zip(writes, results):
            if not always and v != L[r]:
                both = hash((self.mask, v, L[r]))
                if v in self.calculated or L[r] in self.calculated:
                    self.calculated.add(both)
                v = both
            L[r] = v
            self.written[r] = self.time
        self.time += 1
        self.mask = mask


def differing(old, new):
    """Addresses of instructions that only one of the two builds has. Where a jump goes does not count."""
    def shape(w):
        return ('jump', w & 0xf80) if w & 127 == 0x6f else ('branch', w & 0x1fff07f) if w & 127 == 0x63 else w
    texts = [sorted(e.text.items()) for e in (old, new)]
    out = (set(), set())
    for tag, *at in difflib.SequenceMatcher(None, *[[shape(w) for _, w in t] for t in texts], False).get_opcodes():
        if tag != 'equal':
            for k in 0, 1:
                out[k].update(a for a, _ in texts[k][at[2 * k]:at[2 * k + 1]])
    return out


def compare(old, new, a, limits=None):
    """The first difference in what two builds do, or None; how much was compared; and the addresses that ran in each.
    limits: other step limits for the two than --steps."""
    first, count, reached = None, collections.Counter(), (set(), set())
    for seed in range(a.seeds):
        outs, ends = [], []
        for k, e in enumerate((old, new)):
            sent, ran, end = run(e, seed, limits[k] if limits else a.steps)
            reached[k].update(ran)
            outs.append(Vectors().take(sent).out)
            ends.append(end)
        x, y = outs
        n = min(len(x), len(y))
        count['runs to the end'] += 'cut' not in ends
        count['events'] += n
        count['stores'] += sum(e[0] == 'SFPSTORE' for e in x[:n])
        at = next((k for k in range(n) if x[k] != y[k]), None)
        if at is None and 'cut' in ends:
            count['runs cut off'] += 1
        elif at is None and (len(x) != len(y) or ends[0] != ends[1]):
            at = n
        if at is not None and first is None:
            first = f'seed {seed}, event {at}: {x[at:at + 1]} became {y[at:at + 1]}' + (f', ends {ends}' if at == n else '')
    return first, count, reached


def patched(elf, address, register):
    """The same program, but the instruction at the address writes another register."""
    w = unrot(elf.text[address])
    low = INSNS[w >> 24].fields['vd']['lsb']
    w = w & ~(15 << low) | register << low
    new = Elf.__new__(Elf)
    new.__dict__.update(elf.__dict__, text={**elf.text, address: (w << 2 | w >> 30) & M})
    return new


def lookups(elf, a):
    count, wrong, places = collections.Counter(), set(), set()
    for seed in range(a.seeds):
        v = Vectors().take(run(elf, seed, a.steps)[0])
        places |= v.places
        for name, table, bad in v.lookups:
            count['lookups'] += 1
            if bad:
                wrong.add(f'{name} with the result of a calculation in ' + ', '.join(f'L{r}' for r in bad))
    return count, wrong, places


def one(job):
    kind, name, paths, a = job
    try:
        elfs = [Elf(p) for p in paths]
        rnd, count = random.Random(1), collections.Counter()
        if kind == 'tables':
            count, wrong, places = lookups(elfs[0], a)
            if not a.plant:
                return name, count, '; '.join(sorted(wrong)) or None
            for address, register in rnd.sample(sorted(places), min(a.plant, len(places))):
                count['planted'] += 1
                count['found'] += bool(lookups(patched(elfs[0], address, register), a)[1])
            return name, count, None
        if not a.plant:
            first, count, reached = compare(*elfs, a)
            changed = differing(*elfs)
            count['differing instructions'] = sum(map(len, changed))
            count['of them reached'] = sum(len(c & r) for c, r in zip(changed, reached))
            return name, count, first or (None if count['events'] else 'sends nothing')
        runs = [run(elfs[1], s, a.steps) for s in range(a.seeds)]
        ran = set().union(*(r[1] for r in runs))
        # One of two equal runs is stopped in the middle, once the old and once the new one.
        half = min(a.steps, len(runs[0][1])) // 2
        for limits in (a.steps, half), (half, a.steps):
            first, cut, _ = compare(elfs[1], elfs[1], a, limits)
            count['planted'] += 1
            count['found'] += first is None and cut['runs cut off'] > 0
        places = [(p, INSNS[unrot(w) >> 24]) for p, w in elfs[1].text.items() if w & 3 != 3 and p in ran]
        places = [p for p, i in places if i.name in ('SFPMAD', 'SFPMUL', 'SFPADD', 'SFPLOAD', 'SFPLOADI')]
        for p in rnd.sample(places, min(a.plant, len(places))):
            now = unrot(elfs[1].text[p])
            count['planted'] += 1
            count['found'] += bool(compare(elfs[1], patched(elfs[1], p, now >> INSNS[now >> 24].fields['vd']['lsb'] & 7 ^ 1), a)[0])
        return name, count, None
    except (ValueError, KeyError) as e:
        return name, collections.Counter(), f'cannot be followed: {type(e).__name__} {e}'


def elfs_in(path):
    if os.path.isfile(path):
        return {os.path.basename(path): path}
    return {os.path.relpath(f'{d}/{f}', path): f'{d}/{f}' for d, _, files in os.walk(path) for f in files if f.endswith('.elf')}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('kind', choices=('tables', 'same'))
    ap.add_argument('path', nargs='+')
    ap.add_argument('--seeds', type=int, default=24)
    ap.add_argument('--steps', type=int, default=400000)
    ap.add_argument('--jobs', type=int, default=int(os.environ.get('JOBS', 8)))
    ap.add_argument('--plant', type=int, default=0)
    a = ap.parse_args()
    jobs, bytes_seen = [], set()
    if a.kind == 'same':
        old, new = map(elfs_in, a.path)
        if set(old) != set(new) or not old:
            sys.exit(f'B3 kernels FAIL: the folders hold different kernels: {sorted(set(old) ^ set(new))[:5]}')
    else:
        old, new = {}, {k: v for p in a.path for k, v in elfs_in(p).items()}
    for name, path in sorted(new.items()):
        e = Elf(path)
        if a.kind == 'same':
            o = Elf(old[name])
            if a.plant or (o.memory, o.entry) != (e.memory, e.entry):
                jobs.append(('same', name, (old[name], path), a))
        else:
            code = tuple(sorted(e.text.items()))
            if hash(code) not in bytes_seen and any(w & 3 != 3 and INSNS.get(unrot(w) >> 24) and INSNS[unrot(w) >> 24].name.startswith('SFPLUT') for _, w in code):
                bytes_seen.add(hash(code))
                jobs.append(('tables', name, (path,), a))
    total, failed, cut = collections.Counter(), 0, 0
    with ProcessPoolExecutor(a.jobs) as pool:
        for name, count, wrong in pool.map(one, jobs):
            total += count
            failed += bool(wrong)
            cut += not wrong and count['runs cut off'] > 0
            if wrong or a.kind == 'same':
                print('WRONG' if wrong else 'not compared' if count['runs cut off'] else 'same', name, dict(count), wrong or '', flush=True)
    what = 'with a lookup' if a.kind == 'tables' else 'whose bytes differ'
    ok = not failed and (total['planted'] == total['found'] > 0 if a.plant else not jobs or cut < len(jobs) if a.kind == 'same' else total['lookups'] > 0)
    print(f"B3 kernels {a.kind} {'PASS' if ok else 'FAIL'}: {len(jobs)} of {len(new)} kernels {what}, {failed} wrong," + f" {cut} not compared (stopped at {a.steps} steps)," * (a.kind == 'same' and not a.plant), dict(total))
    sys.exit(not ok)


if __name__ == '__main__':
    if os.environ.get('PYTHONHASHSEED') != '0':     # names are made with hash(); all processes have to agree on them
        os.environ['PYTHONHASHSEED'] = '0'
        os.execv(sys.executable, [sys.executable] + sys.argv)
    main()
