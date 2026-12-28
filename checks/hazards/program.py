"""Turns a RISC-V ELF for one Tensix thread into the stream of Tensix instructions the coprocessor receives.

What it does: follows the RISC-V control flow (branches, loops, calls), tracks which bits of the registers are known, and finds every
Tensix instruction that is pushed, by .ttinsn or by a store to INSTRN_BUF_BASE. It then replaces each MOP and each REPLAY by the
instructions it expands to, using the configuration and recordings that can reach it. The result is a graph: one node per issued
instruction or RISC-V access that matters, and edges for every order the program can run them in.
What it relies on: spec/instructions.yaml (through table.py) for the instructions, MOPExpander.md and REPLAY.md for the expansion,
PushTensixInstruction.md for .ttinsn. An object file is linked with Tenstorrent's linker first, so that its branches have targets and its
relocations are applied. HARDWARE_SYMBOLS has the names that stand for a fixed address of the chip.
Calls: through ra, and through t0, which is how code built with -msave-restore enters __riscv_save_N (RISC-V's calling convention names both as link
registers). A jump to __riscv_restore_N is a plain jump to a function that returns to the caller's caller.
Jump tables: of addresses, and of distances from an address in the code. The number of entries comes from the comparison before the jump.
What it leaves out, each counted in Program.limits: addresses of other symbols that an object file does not define, indirect jumps to unknown places (a table that cannot be read is one), stores to unknown addresses, MOP and REPLAY whose
contents are not in this binary, what follows a function that begins a recording and returns before it is full (UNFOLLOWED, with the addresses), and recordings that nothing here is seen to play: those are judged as if they were issued once (Node.recorded).
A way is left out as impossible only if that is shown: a branch with two known registers goes one way, and a word that begins a recording is not followed into code that the same condition
rules out (Program._decided). Program.unjudged has the Tensix instructions that are in no way of the result.
A word on the stack is known only if it lies below every variable of the function whose address is taken: the others can
change through a pointer. Long MOP loops are
cut to the shortest form that still has every neighbour pair.
"""
import bisect, collections, functools, itertools, math, os, struct, subprocess, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from table import condition, load, unrot

M32 = 0xffffffff
INSTRN_BUF, PC_BUF, REGFILE, CONFIG, MOP_CFG = 0xFFE40000, 0xFFE80000, 0xFFE00000, 0xFFEF0000, 0xFFB80000
CONFIG_WORDS = 224      # of one of the two configuration states (CFG_STATE_SIZE * 4)
HARDWARE_SYMBOLS = {'__instrn_buffer': INSTRN_BUF}         # tt_metal/hw/toolchain/main.ld:382, the only one that kernels use
LD = '/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-ld'
TABLE = load()
BY_OPCODE = {i.opcode: i for i in TABLE.values()}
LINKS = 1, 5             # ra and t0
CALLER_SAVED = [1, 5, 6, 7, *range(10, 18), 28, 29, 30, 31]
UNFOLLOWED = 'not followed, the recording goes on behind a return'      # a limit for each place, with its addresses behind it
NEVER = 'RISC-V words behind a branch that never goes there'        # both of its registers are known. No doubt is left here, unlike with words that were never reached
UNKNOWN = (0, 0)        # known bits are (mask of known bits, their value)
STATE_BYTES = 4 * CONFIG_WORDS


def const(v):
    return M32, v & M32


# ---------------------------------------------------------------------------------------------------------------- one Tensix word

class TT:
    """A Tensix word of which some bits may be unknown. Fields that are not known are None."""

    def __init__(self, mask, value):
        self.mask, self.value = mask, value
        self.insn = BY_OPCODE.get(value >> 24) if mask >> 24 == 0xff else None
        self.name = self.insn.name if self.insn else '?'
        d = self.insn.d if self.insn else {}
        self.unit, self.known = d.get('unit', '?'), mask == M32
        self.f = {n: self._field(b) for n, b in self.insn.bits.items()} if self.insn else {}
        b = d.get('block_bits', [])
        self.block = 0x1ff if b == 'all' else sum(1 << i for i in b)
        self.reads, self.writes = self.regs('reads'), self.regs('writes')
        self.stall_sees, self.sees_late = self.regs('stall_sees'), self.regs('sees_late_result')
        self.late = bool(d.get('late_write'))
        s = d.get('sub_unit') or []
        self.sub_units = {s} if isinstance(s, str) else set(s)
        self.vector = self.unit == 'vector'
        # Whether a row that asks for a number of instructions can count it. A word of which not even the opcode is known can be a MOP, or set up the next one,
        # and then the units may see nothing of it.
        self.counts = bool(self.insn)

    def _field(self, bits):
        if not all(self.mask >> b & 1 for b in bits):
            return None
        return sum((self.value >> b & 1) << i for i, b in enumerate(bits))

    def may(self, when):
        """False only if the condition is certainly false."""
        if when is None or when is True:
            return True
        try:
            return condition(str(when))(self.f)
        except TypeError:        # a field in it is unknown
            return True

    def regs(self, key):
        """Set of ('L', n), ('G', n) and state names."""
        out = set()
        for e in (self.insn.d.get(key) or []) if self.insn else []:
            if not self.may(e.get('when')):
                continue
            if 'state' in e:
                out.add(e['state'])
            elif 'lreg' in e:
                r = e['lreg']
                r = r if isinstance(r, list) else [self.f[r] if isinstance(r, str) else r]
                out |= {('L', x) for x in (range(8) if r == [None] else r)}
            elif 'gpr' in e:
                g = self.f[e['gpr']]
                if g is None:
                    out.add(('G', None))
                    continue
                g = (g >> 1 if e.get('half') else g) & 63
                n = e.get('count', 1)
                g = g & -n if e.get('aligned') else g
                out |= {('G', x) for x in range(g, g + n)}
        return out

    def text(self):
        if not self.insn:
            return f'.ttinsn {self.value:#010x}' + ('' if self.known else ' (bits unknown)')
        ops = [('L' if self.insn.fields[n]['kind'] == 'lreg' else '') + ('?' if self.f[n] is None else str(self.f[n])) for n in self.insn.operands]
        return (self.insn.mnemonic + ' ' + ','.join(ops)).strip()


@functools.lru_cache(None)
def tt(mask, value):
    return TT(mask, value & mask)


# What a slot of the replay buffer holds that this binary does not fill: exactly one instruction, and not known which. The value keeps it apart from a word that is not known.
SLOT = TT(0, 1)
SLOT.counts = True


# ------------------------------------------------------------------------------------------------------------------------- ELF

class Elf:
    def __init__(self, path):
        b = open(path, 'rb').read()
        if b[:4] != b'\x7fELF' or b[4] != 1:
            raise ValueError(f'{path}: not a 32-bit ELF file')
        unlinked = struct.unpack_from('<H', b, 16)[0] == 1
        if unlinked:
            with tempfile.TemporaryDirectory() as t:
                with open(t + '/hardware.ld', 'w') as f:        # PROVIDE: only if the file uses the name and does not define it
                    f.writelines(f'PROVIDE({n} = {a:#x});\n' for n, a in HARDWARE_SYMBOLS.items())
                subprocess.run([LD, '--no-relax', '--emit-relocs', '--unresolved-symbols=ignore-all', '--no-warn-rwx-segments', '-e', '0', '-Ttext=0x10000', '-o', t + '/a', path, t + '/hardware.ld'], check=True)
                b = open(t + '/a', 'rb').read()
            self.entry = None
        else:
            self.entry = struct.unpack_from('<I', b, 24)[0]
        shoff, = struct.unpack_from('<I', b, 32)
        size, n, _ = struct.unpack_from('<HHH', b, 46)
        sh = [struct.unpack_from('<10I', b, shoff + i * size) for i in range(n)]
        self.code, self.starts, self.funcs, self.symbols, self.gp = {}, [], {}, {}, None
        self.data = [(h[3], b[h[4]:h[4] + h[5]]) for h in sh if h[1] == 1 and h[2] & 2]      # what the program finds in memory
        for h in sh:
            if h[1] == 1 and h[2] & 6 == 6 and h[5]:
                self.code.update((h[3] + 4 * i, w) for i, w in enumerate(struct.unpack_from(f'<{h[5] // 4}I', b, h[4])))
                self.starts.append(h[3])
            if h[1] == 2:
                names = sh[h[6]][4]
                for o in range(h[4], h[4] + h[5], 16):
                    nm, val, _, info, _, section = struct.unpack_from('<IIIBBH', b, o)
                    name = b[names + nm:b.index(b'\0', names + nm)].decode(errors='replace')
                    self.symbols[name] = val
                    if name == '__global_pointer$' and section and not unlinked:      # defined, and an address
                        self.gp = val
                    if info & 15 == 2:
                        self.funcs[val] = name
        self.funcs = {a: n for a, n in self.funcs.items() if a in self.code}
        # The linker takes 0 for a symbol nobody defines. That is no address: {lui or auipc that would load it: name}. A call to such a
        # symbol (R_RISCV_CALL, _CALL_PLT) is not in here: it leaves the code, which is counted as such.
        self.missing = {}
        for h in sh if unlinked else ():
            if h[1] != 4:
                continue
            table = sh[h[6]]
            for o in range(h[4], h[4] + h[5], 12):
                at, info = struct.unpack_from('<II', b, o)
                nm, _, _, _, _, section = struct.unpack_from('<IIIBBH', b, table[4] + (info >> 8) * 16)
                if info >> 8 and section == 0 and info & 255 not in (18, 19) and self.code.get(at, 0) & 127 in (0x37, 0x17):
                    names = sh[table[6]][4]
                    self.missing[at] = b[names + nm:b.index(b'\0', names + nm)].decode(errors='replace')

    def word(self, addr):
        for at, b in self.data:
            if at <= addr and addr + 4 <= at + len(b):
                return struct.unpack_from('<I', b, addr - at)[0]
        return None


# ---------------------------------------------------------------------------------------------------------- RISC-V, known bits only

def sx(v, bits):
    return v - (1 << bits) if v >> (bits - 1) & 1 else v


class EitherState(tuple):
    """The known bits of an address in one of the two configuration states, when the program chooses the state as it runs. `first` is the address in
    state 0. The distance of the states is no power of two, so the bits alone do not say which word it is, and it is the same in both."""
    def __new__(cls, first):
        x, y = const(first), const(first + STATE_BYTES)
        self = super().__new__(cls, bits_of_both(x, y))
        self.first = first
        return self

    def __eq__(self, other):
        return isinstance(other, EitherState) and self.first == other.first

    def __ne__(self, other):
        return not self == other

    def __hash__(self):
        return hash(self.first)


def either_state(x, y):
    """x and y as one EitherState, or None if they are not the same word of the two states."""
    first = [v.first if isinstance(v, EitherState) else
             v[1] - STATE_BYTES * (v[1] >= CONFIG + STATE_BYTES) if v[0] == M32 and CONFIG <= v[1] < CONFIG + 2 * STATE_BYTES else None for v in (x, y)]
    return EitherState(first[0]) if first[0] is not None and first[0] == first[1] else None


def kb_add(a, b):
    """Known bits of a sum: a bit is known if both inputs and the carry into it are (as LLVM's KnownBits does)."""
    (am, av), (bm, bv) = a, b
    if am == bm == M32:
        return const(av + bv)
    for x, (m, v) in (a, b), (b, a):
        if isinstance(x, EitherState) and m == M32 and CONFIG <= (x.first + v & M32) < CONFIG + STATE_BYTES:
            return EitherState(x.first + v & M32)
    hi = (av | ~am & M32) + (bv | ~bm & M32) & M32
    lo = av + bv & M32
    a0, b0 = am & ~av, bm & ~bv
    carry0 = ~(hi ^ a0 ^ b0) & M32
    carry1 = lo ^ av ^ bv
    m = am & bm & (carry0 | carry1)
    return m, lo & m


def both(x, y):
    """What is known if either x or y is there: the bits that both know and that are equal."""
    if x == y:
        return x
    return either_state(x, y) or bits_of_both(x, y)


def bits_of_both(x, y):
    m = x[0] & y[0] & ~(x[1] ^ y[1])
    return m, x[1] & m


def both_stacks(x, y):
    y = dict(y)
    return tuple((at, v) for at, a in x if at in y and (v := both(a, y[at]))[0])


def join(x, y):
    """What is known of the registers and of the stack if either x or y is there."""
    return *(both(a, b) for a, b in zip(x[:32], y)), x[32] if x[32] == y[32] else both_stacks(x[32], y[32])


def sets(w):
    """The integer register that a RISC-V word writes, or None. The floating-point instructions name one of their own registers in the same
    field, but for comparisons, conversions to an integer, fmv.x.w and fclass."""
    op = w & 127
    if w & 3 != 3 or op in (0x23, 0x63, 0x0f, 0x07, 0x27, 0x43, 0x47, 0x4b, 0x4f) or op == 0x53 and w >> 27 not in (0b10100, 0b11000, 0b11100):
        return None
    return w >> 7 & 31 or None


def step(w, pc, r):
    """New (rd, known bits) of a RISC-V word, or None if it writes no register."""
    op, rd, f3, rs1, rs2, f7 = w & 127, w >> 7 & 31, w >> 12 & 7, w >> 15 & 31, w >> 20 & 31, w >> 25
    if sets(w) is None:
        return None
    a, b, imm = r[rs1], r[rs2], sx(w >> 20, 12)
    out = UNKNOWN
    if op == 0x37:
        out = const(w & 0xfffff000)
    elif op == 0x17:
        out = const(pc + (w & 0xfffff000))
    elif op in (0x6f, 0x67):
        out = const(pc + 4)
    elif op == 0x13 and f3 in (0, 4, 6, 7):
        out = logic(f3, a, const(imm))
    elif op == 0x33 and f7 == 0 and f3 in (0, 4, 6, 7):
        out = logic(f3, a, b)
    elif f3 in (2, 3) and (op == 0x13 or op == 0x33 and f7 == 0):    # slti, sltiu, slt, sltu, and so seqz and snez: 0 or 1, whatever they compare
        b = const(imm) if op == 0x13 else b
        out = const(less(f3 == 2, a[1], b[1])) if a[0] == b[0] == M32 else (M32 & ~1, 0)
    elif op == 0x13 and f3 in (1, 5) and f7 == 0:
        out = shift(f3, a, rs2)
    elif op == 0x33 and f3 in (1, 5) and f7 == 0 and b[0] == M32:
        out = shift(f3, a, b[1] & 31)
    elif op == 0x33 and f7 == 0x10 and f3 in (2, 4, 6):          # sh1add, sh2add, sh3add
        out = kb_add(shift(1, a, f3 // 2), b)
    elif op == 0x33 and f7 == 4 and f3 == 4 and rs2 == 0:        # zext.h
        out = a[0] | 0xffff0000, a[1] & 0xffff
    elif op == 0x33 and f7 == 0x20 and f3 == 0 and a[0] == b[0] == M32:
        out = const(a[1] - b[1])
    elif op == 0x03 and f3 in (4, 5):                            # lbu, lhu
        out = (M32 << (8 if f3 == 4 else 16) & M32, 0)
    return rd, out


def logic(f3, a, b):
    (am, av), (bm, bv) = a, b
    if f3 == 0:
        return kb_add(a, b)
    if f3 == 4:
        m = am & bm
        return m, (av ^ bv) & m
    if f3 == 6:
        m = am & bm | av | bv
        return m, (av | bv) & m
    m = am & bm | am & ~av | bm & ~bv
    return m, av & bv & m


def shift(f3, a, n):
    if f3 == 1:
        return a[0] << n & M32 | (1 << n) - 1, a[1] << n & M32
    return a[0] >> n | ~(M32 >> n) & M32, a[1] >> n


def branch_target(w, pc):
    return pc + sx((w >> 31) << 12 | (w >> 7 & 1) << 11 | (w >> 25 & 63) << 5 | (w >> 8 & 15) << 1, 13) & M32


def less(signed, p, q):
    return sx(p, 32) < sx(q, 32) if signed else p < q


def branch_taken(w, p, q):
    """Does the branch w jump, with p and q in its two registers?"""
    f3 = w >> 12 & 7
    return (p == q if f3 < 2 else less(f3 in (4, 5), p, q)) != bool(f3 & 1)


def jal_target(w, pc):
    return pc + sx((w >> 31) << 20 | (w >> 12 & 255) << 12 | (w >> 20 & 1) << 11 | (w >> 21 & 1023) << 1, 21) & M32


# ------------------------------------------------------------------------------------------------------------------------- graph

class Node:
    """kind: plain, tt, store, load, sync (a wait for the coprocessor), mopsync, fence, call, ret, edge (anything can be there: in front of or behind a recording that
    nothing is seen to play).
    tt: the word. addr: where the RISC-V code pushes it. via: how it came there. where, value: of a store or load to a known place.
    choice: None, or which of several contents this is, where each place was asked on its own what can stand there (_replace). Nobody has shown that a way of the
    program has this content together with that of another place. So a step between two nodes with different choices is not shown.
    recorded: None, or the node is in a recording that nothing is seen to play: 'whole', or 'parts' if what some of its slots hold is not known.
    short: it is issued only if the recording in front of it is shorter than on another way, where the same instruction is recorded (_short).
    never: steps between two nodes that the program cannot take while the recording that begins here is made (_decided)."""
    __slots__ = 'kind addr tt via succ ret where value weight rec stores choice recorded short never'.split()

    def __init__(self, kind, addr, tt=None, via=''):
        self.kind, self.addr, self.tt, self.via = kind, addr, tt, via
        self.succ, self.ret, self.where, self.value, self.weight, self.rec, self.stores, self.choice, self.recorded, self.short, self.never = \
            [], None, None, None, {}, None, True, None, None, False, set()

    def text(self):
        return (self.tt.text() if self.tt else 'anything' if self.kind == 'edge' else self.kind + (f' {self.where[0]} {self.where[1]}' if self.where else '')) + self.via


def place(addr):
    """What a known RISC-V address is, for the addresses that matter here."""
    if INSTRN_BUF <= addr < INSTRN_BUF + 0x10000:
        return 'push', 0
    if PC_BUF <= addr < PC_BUF + 32:
        return 'pcbuf', (addr - PC_BUF) // 4
    if REGFILE <= addr < REGFILE + 0x300:
        return 'gpr', (addr - REGFILE) // 4 % 64
    if CONFIG <= addr < CONFIG + 8 * CONFIG_WORDS:
        return 'config', (addr - CONFIG) // 4 % CONFIG_WORDS
    if MOP_CFG <= addr < MOP_CFG + 36:
        return 'mopcfg', (addr - MOP_CFG) // 4
    return None


class Program:
    # For lost.py, which asks what the two rules about impossible ways take away, and whether a step that adds ways removes any. Nothing else sets them.
    both_ways = frozenset()                                      # addresses of branches to follow both ways though both registers are known, or 'every'
    combine = False                                              # follow each length of a recording into each code
    count_turns = True                                           # follow the registers while recording, so that a loop that records has as many turns as it has
    pointers = True                                              # a call to an unknown address can enter each function whose address is held

    def __init__(self, path):
        self.elf = Elf(path)
        self.limits = collections.Counter()
        self.open_tables = set()
        for name in self.elf.missing.values():
            self.limits[f'uses of {name}, whose address this object file does not have'] += 1
        self._riscv()
        there = {(n.addr, n.tt.mask, n.tt.value): (n.tt, 'pushed') for n in self._walk() if n.kind == 'tt' and n.tt.name not in ('MOP', 'REPLAY')}
        reached = {self.real.get(a, a) for a in self.state}
        there.update({(a, M32, unrot(w)): (tt(M32, unrot(w)), 'behind a branch that never goes there' if a in self.dead else 'in code that is never reached') for a, w in self.elf.code.items() if w & 3 != 3 and a not in self.second and self.real.get(a, a) not in reached})
        self._record()
        self._expand()
        self._compress()
        judged = {(n.addr, n.tt.mask, n.tt.value) for n in self.issued if n.kind == 'tt'}
        self.unjudged = {k: v for k, v in there.items() if k not in judged}        # {(address, known bits, value): (word, why)}

    # RISC-V: reach every instruction with the known bits of the registers, and make one node for each

    def _riscv(self):
        code, roots = self.elf.code, []
        if self.elf.entry in code:
            roots.append(self.elf.entry)
        self.state, self.calls, self.counted, self.one_way, self.second = {}, {}, set(), set(), {}
        self._own_copies()
        self.starts = set(self.elf.funcs) | set(self.elf.starts)
        self._starts = sorted(self.starts)
        self.joins, self.jumps_to, self.jals_to = set(), collections.defaultdict(list), set()
        self._index(code)
        others = sorted(set(self.elf.funcs) | set(self.elf.starts))
        self._flow(roots)
        for a in others:
            if a not in self.state:
                roots.append(a)
                self._flow([a])
        self._through_pointers(roots)
        here = lambda x: {self.real.get(a, a) for a in x}
        self.dead = self._dead() - here(self.state)
        self.limits[NEVER] = len(self.dead)
        self.limits['RISC-V words never reached'] = len(here(code) - here(self.state) - self.dead)
        self.nodes = {a: self._node(a) for a in self.state}
        for a, n in self.nodes.items():
            n.succ = [self.nodes[t] for t in self._next(a, self.state[a])[0] if t in self.nodes]
            n.addr = self.real.get(a, a)
            if n.kind == 'call':
                n.ret = self.nodes.get(a + 4)
            elif code[a] & 0x7f == 0x67 and code[a] >> 7 & 31 in LINKS and a + 4 in self.nodes:      # a call to an unknown address: what it issues is not known, but it comes back
                n.succ = [self.nodes[a + 4]]
        roots += sorted(self.entered)
        self.roots = [self.nodes[a] for a in roots]
        self._loops()
        self._choose(set(roots))

    def _index(self, addresses):
        """Where control can come from elsewhere than the instruction before: by branches, by jal and through tables."""
        code = self.elf.code
        for a in addresses:
            w = code[a]
            if w & 127 == 0x63:
                self.jumps_to[branch_target(w, a)].append(a)
            elif w & 127 == 0x6f:
                self.jals_to.add(self.goes.get(a) or jal_target(w, a))
        self.joins |= self.starts | set(self.jumps_to) | self.jals_to

    def _through_pointers(self, roots):
        """A call or a jump to an address that is not known can enter each function whose address the program holds, with anything in the registers. So what the direct calls have in common is
        not known there.

        These functions, with all that they call, run in a second copy of the code. In the first one everything stays as the direct calls make it: with less known there, a jump table could not be read any more and
        a store would have no known address, and a step that is to add ways would remove some.

        Only gp is known, since tables are found through it. A program can set it itself, once, in _start, and calls functions after that. Then it is as at the calls that know it. If anything else writes gp,
        it is as at the calls that can lead here."""
        code, self.entered, before = self.elf.code, set(), None
        # A root is entered with anything already. But if the program sets gp, only the entry point is: at the others gp is not known, and here it is.
        roots = [self.elf.entry] if self._gp() == UNKNOWN else roots
        once = self.elf.entry in code and {self._function(a) for a, w in code.items() if sets(w) == 3} == {self._function(self.elf.entry)}
        while self.pointers:
            unknown = [a for a, r in self.state.items() if code[a] & 127 == 0x67 and r[code[a] >> 15 & 31][0] != M32 and not self._returns(a, r) and not self._table(a)]
            if not unknown:
                return
            held = {w for _, b in self.elf.data for w, in struct.iter_unpack('<I', b[:len(b) & ~3])}
            for a, r in self.state.items():
                if sets(code[a]) and code[a] & 127 not in (0x6f, 0x67):
                    m, v = self._out(a, r)[sets(code[a])]
                    if m == M32:
                        held.add(v)
            new = (held & set(self.elf.funcs)) - set(roots)
            calls = [a for a in self.state if code[a] & 127 in (0x6f, 0x67) and code[a] >> 7 & 31 in LINKS and self.state[a][3] != UNKNOWN] if once else unknown
            gp = functools.reduce(both, [self.state[a][3] for a in calls] or [UNKNOWN])
            if not new or (new, gp) == before:
                return
            before = new, gp
            if not self.second:
                self._second_copy()
            self.entered = {f + self.apart for f in new}
            self._flow(sorted(self.entered), gp)

    def _second_copy(self):
        code = self.elf.code
        self.apart = next(d for d in range(0x10000000, 1 << 32, 0x10000000) if not any(a + d & M32 in code for a in code))
        self.second = {a + self.apart & M32: a for a in list(code)}
        code.update((c, code[a]) for c, a in self.second.items())
        self.goes.update({a + self.apart & M32: t + self.apart & M32 for a, t in self.goes.items()})
        self.real.update({c: self.real.get(a, a) for c, a in self.second.items()})
        self.starts |= {a + self.apart & M32 for a in self.starts}
        self._index(self.second)

    def _here(self, a, to):
        """Where a jump at a to an address that the program computes goes: it stays in its copy of the code."""
        return to + self.apart & M32 if a in self.second else to

    def _dead(self):
        """The words that only a branch with two known registers could lead to, on its other side. That the program never gets there is known, while nothing is known of other words that
        this did not reach."""
        code, seen = self.elf.code, set()
        work = [x for a, r in self.state.items() if code[a] & 127 == 0x63 for x in (a + 4, branch_target(code[a], a)) if x not in self._next(a, r)[0]]
        while work:
            a = work.pop()
            if a in seen or a in self.state or a not in code:
                continue
            seen.add(a)
            w = code[a]
            op, link = w & 127, w >> 7 & 31
            work += [jal_target(w, a)] * (op == 0x6f) + [branch_target(w, a)] * (op == 0x63) + [a + 4] * (op not in (0x6f, 0x67) or link > 0)
        return {self.real.get(a, a) for a in seen}

    def _own_copies(self, most=32):
        """A small function that issues words gets a copy for each call, as if it were inlined. Otherwise the arguments of all calls run together, and a
        function such as wait(mask) { STALLWAIT(unit, mask) } pushes a wait of which the mask is unknown, which then counts as none. Only functions that call nothing,
        have no jump but branches and their return, and take no address of their own. The nodes of a copy have the addresses of the function itself."""
        code, self.real, self.goes, at = self.elf.code, {}, {}, 0x40000000
        starts = sorted(set(self.elf.funcs) | set(self.elf.starts))
        def body(f):
            i = bisect.bisect_right(starts, f)
            end = f
            while end in code and (i == len(starts) or end < starts[i]):
                end += 4
                if end - f > 4 * most:
                    return None
            words, stores = range(f, end, 4), False
            for x in words:
                w = code[x]
                if w & 3 != 3:
                    continue
                op = w & 127
                stores |= op == 0x23
                if op == 0x17 or x in self.elf.missing or op in (0x6f, 0x67) and w >> 7 & 31 or op == 0x67 and (w >> 15 & 31) != 1 \
                        or op in (0x63, 0x6f) and (branch_target if op == 0x63 else jal_target)(w, x) not in words:
                    return None
            return words if stores else None
        bodies = {}
        for a, w in sorted(code.items()):
            if w & 0xfff not in (0x0ef, 0x06f):          # jal ra, or j: the last call of a function
                continue
            f = jal_target(w, a)
            if f in self.elf.funcs and f not in bodies:
                bodies[f] = body(f)
            if bodies.get(f):
                self.goes[a] = at
                self.real.update((at + x - f, x) for x in bodies[f])
                at += 4 * len(bodies[f]) + 64
        code.update((c, code[x]) for c, x in self.real.items())

    def _gp(self):
        """What is known of gp where the program is entered."""
        # A kernel of tt-metal never sets gp: its firmware has set it to the address of this symbol before (checks/hazards/test_gp.py). The linker
        # resolves every address that is written as a distance from gp against the same symbol. So with another value in gp the program itself would be
        # wrong, and not only this reading of it. If an instruction of the program writes gp, only what follows from the program's own code counts.
        # An ordinary call keeps gp by the ABI.
        return UNKNOWN if self.elf.gp is None or any(sets(w) == 3 for w in self.elf.code.values()) else const(self.elf.gp)

    def _flow(self, starts, gp=None):
        code, state = self.elf.code, self.state
        # Element 32 is the stack: by offset from sp the words of which some bits are known. Compilers keep addresses such as INSTRN_BUF_BASE
        # there, and instruction words with a field that is known at run time only.
        gp = self._gp() if gp is None else gp
        top = (*({0: const(0), 3: gp}.get(i, UNKNOWN) for i in range(32)), ())
        work = [(a, top) for a in starts]
        while work:
            a, new = work.pop()
            if a not in code:
                self.limits['jumps out of the code'] += 1
                continue
            old = state.get(a)
            if old is not None:
                new = join(old, new)
                if new == old:
                    continue
            state[a] = new
            succ, ret = self._next(a, new)
            out = self._out(a, new)
            work += [(t, out) for t in succ]
            if ret:                                  # after the call: what the callee may change is unknown
                changed = self._changes(succ[0]) if succ and code[a] >> 7 & 31 == 5 else CALLER_SAVED
                out = list(out)
                for i in changed:
                    out[i] = UNKNOWN
                if 2 in changed:                     # the words on the stack are found by their distance from sp
                    out[32] = ()
                work.append((ret, tuple(out)))

    def _out(self, a, r):
        w = self.elf.code[a]
        if w & 3 != 3:
            return r
        op, f3, base, rd, stack = w & 127, w >> 12 & 7, w >> 15 & 31, w >> 7 & 31, r[32]
        if op in (0x23, 0x27) and base == 2:                 # sw, fsw
            at = sx((w >> 25) << 5 | rd, 12)
            value = r[w >> 20 & 31]
            stack = tuple(x for x in stack if x[0] != at & ~3)
            if op == 0x23 and f3 == 2 and value[0]:
                stack = tuple(sorted((*stack, (at, value))))
            return r[:32] + (stack,)
        a = self.real.get(a, a)
        u = step(w, a, r)
        if not u:
            return r
        if a in self.elf.missing:
            u = rd, UNKNOWN
        if op == 3 and base == 2 and f3 == 2:
            at = sx(w >> 20, 12)
            u = rd, dict(stack).get(at, UNKNOWN) if at < self._taken(a) else UNKNOWN
        if rd == 2:
            by = sx(w >> 20, 12)
            stack = tuple((o - by, v) for o, v in stack) if op == 0x13 and f3 == 0 and base == 2 else ()
        return r[:rd] + (u[1],) + r[rd + 1:32] + (stack,)

    def _taken(self, a):
        """The lowest offset from sp whose address the function around `a` takes. What lies there is an array or a variable of unknown length."""
        if not hasattr(self, '_lowest'):
            self._lowest = {}
            for x, w in self.elf.code.items():
                op, f3, rs = w & 127, w >> 12 & 7, (w >> 15 & 31, w >> 20 & 31)
                if w & 3 != 3 or sets(w) in (None, 2):
                    continue
                if op == 0x13 and rs[0] == 2 or op == 0x33 and 2 in rs:
                    f = self._function(x)
                    self._lowest[f] = min(self._lowest.get(f, 1 << 31), sx(w >> 20, 12) if op == 0x13 and f3 == 0 else -1 << 31)
        return self._lowest.get(self._function(a), 1 << 31)

    def _function(self, a):
        """The name of the function around `a`, the same for the part of it that GCC moves away as .cold."""
        a = self.real.get(a, a)
        i = bisect.bisect_right(self._starts, a) - 1
        return self.elf.funcs.get(self._starts[i], self._starts[i]).split('.cold')[0] if i >= 0 and self._starts[i] in self.elf.funcs else i

    def _next(self, a, r):
        """(successors, address after the call or None)."""
        w = self.elf.code[a]
        op, rd = w & 127, w >> 7 & 31
        if w & 3 != 3 or op not in (0x63, 0x6f, 0x67):
            return [a + 4] if w != 0x00100073 else [], None
        if op == 0x63:
            # Both registers known: one way only. The other can lead anywhere. memset(p, 0, 80) has a computed jump for lengths below 16, and with 80 its target
            # is in the middle of another function.
            (m, x), (k, y) = r[w >> 15 & 31], r[w >> 20 & 31]
            if m == k == M32 and not (self.both_ways and ('every' in self.both_ways or self.real.get(a, a) in self.both_ways)):
                self.one_way.add(self.real.get(a, a))
                return [branch_target(w, a) if branch_taken(w, x, y) else a + 4], None
            return [a + 4, branch_target(w, a)], None
        if op == 0x6f:
            return [self.goes.get(a) or jal_target(w, a)], a + 4 if rd in LINKS else None
        base = r[w >> 15 & 31]
        if self._returns(a, r):
            return [], None
        if base[0] != M32:
            return ([], a + 4) if rd in LINKS else (self._table(a), None)
        return [self._here(a, base[1] + sx(w >> 20, 12) & M32 & ~1)], a + 4 if rd in LINKS else None

    def _returns(self, a, r):
        """Is this jump the end of a function? `jr t0` is one unless t0 holds an address that no call through t0 left there."""
        w = self.elf.code[a]
        if w & 127 != 0x67 or w >> 7 & 31 or (w >> 15 & 31) not in LINKS:
            return False
        if (w >> 15 & 31) == 1:
            return True
        m, v = r[5]
        return self.elf.code.get(v - 4, 0) & 0xfff in (0x2ef, 0x2e7) if m == M32 else not self._table(a)

    def _changes(self, start):
        """The registers that a function called through t0 writes. No convention says which it may, so this reads it to its end."""
        seen, work, regs = set(), [start], {5}
        while work:
            a = work.pop()
            if a in seen:
                continue
            seen.add(a)
            w = self.elf.code.get(a)
            op, rd = (w or 0) & 127, (w or 0) >> 7 & 31
            if w is None or op in (0x6f, 0x67) and rd or op == 0x67 and (w >> 15 & 31) != 5:
                return range(1, 32)
            if op == 0x6f:
                work.append(jal_target(w, a))
            elif op == 0x63:
                work += [a + 4, branch_target(w, a)]
            elif op != 0x67:
                work.append(a + 4)
                if sets(w):
                    regs.add(rd)
        return regs

    def _table(self, a):
        """The targets of a jump to table[i], or to table[i] + base, or [] if the code before it does not say so."""
        code, state = self.elf.code, self.state

        def before(at, reg):
            """The instruction that gave reg its value at `at`, if every way there passes it."""
            while at not in self.joins:
                at -= 4
                w = code.get(at)
                if w is None or w & 127 in (0x6f, 0x67):
                    return None
                if sets(w) == reg:
                    return at
            return None

        def is_(at, op, f3, f7=None):
            return at is not None and code[at] & 127 == op and code[at] >> 12 & 7 == f3 and f7 in (None, code[at] >> 25)

        def sides(at):
            x, y = code[at] >> 15 & 31, code[at] >> 20 & 31
            return (x, y), (y, x)

        def value(at, reg):
            m, v = state.get(at, (UNKNOWN,) * 32)[reg]
            return v if m == M32 else None

        if code[a] >> 20:
            return []
        load, base = before(a, code[a] >> 15 & 31), 0
        if is_(load, 0x33, 0, 0):                                  # table[i] + base
            for x, y in sides(load):
                if is_(before(load, x), 0x03, 2) and value(load, y) is not None:
                    load, base = before(load, x), value(load, y)
                    break
        if not is_(load, 0x03, 2):
            return []
        at, index, table = before(load, code[load] >> 15 & 31), None, None
        if is_(at, 0x33, 4, 0x10):                                 # sh2add
            index, table = code[at] >> 15 & 31, value(at, code[at] >> 20 & 31)
        elif is_(at, 0x33, 0, 0):
            for x, y in sides(at):
                s = before(at, x)
                if is_(s, 0x13, 1, 0) and code[s] >> 20 & 31 == 2 and value(at, y) is not None:
                    at, index, table = s, code[s] >> 15 & 31, value(at, y)
                    break
        if table is None:
            return []
        table += sx(code[load] >> 20, 12)
        m, v = state.get(at, (UNKNOWN,) * 32)[index]
        size = min(self._bound(at, index) or M32, (v | ~m & M32) + 1)
        out = []
        for i in range(min(size, 1024)):
            to = self.elf.word(table + 4 * i & M32)
            to = None if to is None else to + base & M32
            if to not in code:
                if size <= 1024:
                    return []                                      # the program has an entry there that this does not understand
                break
            out.append(self._here(a, to))
        if size > 1024 and out:
            self.open_tables.add(a)
        self.joins.update(out)
        self.jals_to.update(out)
        return out

    def _bound(self, at, index, depth=64):
        """The number of values that the comparison before `at` leaves for the register: every way there has to pass one."""
        code, state = self.elf.code, self.state

        def allowed(b, taken):
            w = code[b]
            x, y, f3 = w >> 15 & 31, w >> 20 & 31, w >> 12 & 7
            if f3 not in (6, 7) or index not in (x, y) or b not in state:
                return None
            below = (f3 == 6) == taken                             # what holds behind it: x < y, or x >= y
            m, limit = state[b][y if index == x else x]
            if m != M32 or below != (index == x):
                return None
            return limit if below else limit + 1

        if not depth:
            return None
        if at in self.starts or at in self.jals_to:
            return None
        ways = [allowed(b, True) for b in self.jumps_to.get(at, ())]
        w = code.get(at - 4)                                       # and the way from the instruction before
        op = 0x6f if w is None else w & 127
        if op == 0x63:
            ways.append(allowed(at - 4, False) or self._bound(at - 4, index, depth - 1))
        elif op not in (0x6f, 0x67):
            ways.append(None if sets(w) == index else self._bound(at - 4, index, depth - 1))
        return None if None in ways or not ways else max(ways)

    def _limit(self, what, a):
        """Counts an instruction once, however many copies of its function there are."""
        if (what, self.real.get(a, a)) not in self.counted:
            self.counted.add((what, self.real.get(a, a)))
            self.limits[what] += 1

    def _node(self, a):
        w, r = self.elf.code[a], self.state[a]
        if w & 3 != 3:
            return Node('tt', a, tt(M32, unrot(w)))
        op, rd = w & 127, w >> 7 & 31
        if op in (0x6f, 0x67) and rd in LINKS:
            if op == 0x67 and r[w >> 15 & 31][0] != M32:
                self._limit('indirect calls', a)
                return Node('plain', a)              # its successor is the instruction behind it, see below
            return Node('call', a)
        if self._returns(a, r):
            return Node('ret', a)
        if op == 0x67 and r[w >> 15 & 31][0] != M32:
            if not self._table(a):
                self._limit('indirect jumps', a)
            elif a in self.open_tables:
                self._limit('jump tables whose length no comparison says, read up to the first word that is no address in the code', a)
        if op == 0x0f:
            return Node('fence', a)
        if op not in (0x03, 0x23):
            return Node('plain', a)
        imm = sx(w >> 20, 12) if op == 3 else sx((w >> 25) << 5 | rd, 12)
        at = kb_add(r[w >> 15 & 31], const(imm))
        m, base = const(at.first) if isinstance(at, EitherState) else at
        if m != M32:
            # Regions are aligned, so known high bits say which one: a store to an unknown general register or configuration word.
            for name, lo, bits in (('gpr', REGFILE, 12), ('config', CONFIG, 12), ('push', INSTRN_BUF, 16)):
                if m >> bits == M32 >> bits and base >> bits == lo >> bits:
                    n = Node('store' if op == 0x23 else 'load', a)
                    n.where = name, None
                    return n
            return Node('plain', a)
        p = place(base)
        if not p:
            return Node('plain', a)
        if p[0] == 'pcbuf':
            return Node({1: 'sync', 2: 'mopsync'}.get(p[1], 'plain') if op == 3 else 'plain', a)
        if op == 0x23 and p[0] == 'push':
            return Node('tt', a, tt(*r[w >> 20 & 31]), ' (stored)')
        n = Node('store' if op == 0x23 else 'load', a)
        n.where, n.value = p, r[w >> 20 & 31]
        return n

    def _choose(self, roots):
        """Where a branch decides on the address of a store, on the word it pushes or on a word for the MOP, the known bits are what both ways have in common, and that can be next to
        nothing. LLVM picks two values and stores once where GCC stores on each way. So look back for the values, and put one node for each in place of the store."""
        ways = collections.defaultdict(list)                       # address: [(address before it, registers that are lost on the way)]
        for a, r in self.state.items():
            succ, ret = self._next(a, r)
            for t in succ:
                ways[t].append((a, ()))
            if ret:
                ways[ret].append((a, self._changes(succ[0]) if succ and self.elf.code[a] >> 7 & 31 == 5 else CALLER_SAVED))
        begins = lambda n: n.kind == 'tt' and n.tt.known and n.tt.name == 'REPLAY' and n.tt.f['load_mode']
        recordings = {}                                            # address of what begins a recording: {word that can be pushed there: its node}
        for a, n in list(self.nodes.items()):
            w, r = self.elf.code[a], self.state[a]
            if w & 127 not in (0x03, 0x23) or n.kind not in ('plain', 'store', 'load', 'tt'):
                continue
            base, data = r[w >> 15 & 31], r[w >> 20 & 31]
            lost = base[0] != M32 and not isinstance(base, EitherState)
            word = n.kind == 'tt' and not n.tt.known or n.kind == 'store' and n.where[0] == 'mopcfg' and data[0] != M32
            if not lost and not word:
                continue
            imm = sx(w >> 20, 12) if w & 127 == 3 else sx((w >> 25) << 5 | w >> 7 & 31, 12)
            at = self._values(ways, roots, a, w >> 15 & 31) if lost else {base.first if isinstance(base, EitherState) else base[1]}
            if at is None:
                if w & 127 == 0x23:
                    self._limit('stores to an unknown address', a)
                continue
            new = {}
            for p in {place(x + imm & M32) for x in at}:
                if w & 127 == 0x23 and p and p[0] in ('push', 'mopcfg'):
                    for v in sorted({data} if data[0] == M32 else {const(v) for v in self._values(ways, roots, a, w >> 20 & 31) or ()} or {data}):
                        if p[0] == 'push':
                            new['tt', v] = Node('tt', n.addr, tt(*v), ' (stored)')
                        else:
                            new[p, v] = x = Node('store', n.addr)
                            x.where, x.value = p, v
                elif not p or p[0] == 'pcbuf' and w & 127 == 0x23:
                    new['plain'] = Node('plain', n.addr)
                elif p[0] == 'pcbuf':
                    kind = {1: 'sync', 2: 'mopsync'}.get(p[1], 'plain')
                    new[kind] = Node(kind, n.addr)
                else:
                    new[p] = x = Node('store' if w & 127 == 0x23 else 'load', n.addr)
                    x.where, x.value = p, data
            for x in new.values():
                x.succ, x.weight = list(n.succ), n.weight
            if any(begins(x) for x in new.values()):
                recordings[a] = {x.tt.value: x for x in new.values() if begins(x)}
            n.kind, n.tt, n.where, n.value, n.via, n.succ, n.weight = 'plain', None, None, None, '', list(new.values()), {}

        recordings.update({a: {n.tt.value: n} for a, n in self.nodes.items() if begins(n)})
        for a, words in () if self.combine else recordings.items():
            self._decided(ways, roots, a, words, recordings)

    def _decided(self, ways, roots, a, words, recordings):
        """A recording begins at a, with one of these words. The condition that chose the word, 12 or 18 instructions, or this REPLAY of two, often chooses the code behind it again.
        Then the word goes with one side of that second branch, and the other side is no way of the program: Node.never of the word's node has it.

        Nothing is guessed. Two branches have the same condition if they compare the same two registers in the same way and no way from one to the other writes one of them. For each
        such condition all ways to a are followed forward from the last branch on it, or from the last write of its registers, where the condition is not known. A word has a side only if
        every way on which this word can be pushed at a comes from this side."""
        code, state = self.elf.code, self.state

        def condition(b):
            """((comparison, register, register), its result if the branch jumps), or None."""
            w = code[b]
            x, y, f3 = w >> 15 & 31, w >> 20 & 31, w >> 12 & 7
            if w & 127 != 0x63 or branch_target(w, b) == b + 4:
                return None
            return (f3 >> 1, *(sorted((x, y)) if f3 < 2 else (x, y))), not f3 & 1

        def leave(p, r, changed):
            """The registers behind the instruction at p, or behind the call there, as in _flow."""
            r = list(self._out(p, r))
            for i in changed:
                r[i] = UNKNOWN
            if 2 in changed:
                r[32] = ()
            return tuple(r)

        def recorded(regs=()):
            """What can be reached from a while it records, with whether a way there writes one of the registers. A MOP or a REPLAY cannot be recorded."""
            seen, work = set(), [(t, False) for t in self._next(a, state[a])[0]]
            while work:
                t, written = work.pop()
                n = self.nodes.get(t)
                if (t, written) in seen or n is None:
                    continue
                seen.add((t, written))
                if t == a or t in recordings or n.kind == 'tt' and n.tt.name in ('MOP', 'MOP_CFG', 'REPLAY'):
                    continue
                succ, ret = self._next(t, state[t])
                work += [(x, written or sets(code[t]) in regs) for x in succ]
                if ret:
                    changed = self._changes(succ[0]) if succ and code[t] >> 7 & 31 == 5 else CALLER_SAVED
                    work.append((ret, written or bool(set(changed) & set(regs))))
            return seen

        def sides(key):
            """{(known bits, word) that can be pushed: results of the condition on the ways with it, None for a way where it is not known}. None: too many ways."""
            starts, inside, seen, work = [(a, state[a], None)] * (a in roots), collections.defaultdict(list), {a}, [a]
            while work:
                t = work.pop()
                for p, changed in ways[t]:
                    c = condition(p)
                    if c and c[0] == key:
                        starts.append((t, state[p], c[1] == (t == branch_target(code[p], p))))
                    elif sets(code[p]) in key[1:] or set(changed) & set(key[1:]):
                        starts.append((t, leave(p, state[p], changed), None))
                    else:
                        inside[p].append((t, changed))
                        if p not in seen:
                            seen.add(p)
                            work.append(p)
                            if p in roots:
                                starts.append((p, state[p], None))
            out, seen = collections.defaultdict(set), set()
            while starts:
                t, r, side = starts.pop()
                if (t, r, side) in seen:
                    continue
                seen.add((t, r, side))
                if len(seen) > 5000:
                    return None
                if t == a:
                    out[r[code[a] >> 20 & 31] if code[a] & 127 == 0x23 else UNKNOWN].add(side)
                succ = self._next(t, r)[0]
                starts += [(x, leave(t, r, changed), side) for x, changed in inside[t] if changed or x in succ]
            return out

        there = {t for t, _ in recorded()}
        for key in {c[0] for c in map(condition, there) if c}:
            again = recorded(key[1:])
            branches = [b for b in there if (condition(b) or (0,))[0] == key and (b, True) not in again]
            found = sides(key) if branches else None
            for word, n in words.items() if found else ():
                side = set().union(*(s for (m, v), s in found.items() if not (word ^ v) & m))
                if len(side) == 1 and None not in side:
                    for b in branches:
                        other = branch_target(code[b], b) if condition(b)[1] not in side else b + 4
                        if other in self.nodes:
                            n.never.add((self.nodes[b], self.nodes[other]))

    def _values(self, ways, roots, a, reg, most=8):
        """Every value that the register can have before the instruction at a, if they are constants and at most `most`. None otherwise. A computation is done for every
        pair of its operands' values, also for pairs that no path brings together."""
        code, state, busy, left = self.elf.code, self.state, {}, [400]

        def look(at, reg, done):
            """done: computations on the way from here to a."""
            while True:
                have = state[at][reg]
                if isinstance(have, EitherState):
                    return {have.first, have.first + STATE_BYTES}
                if have[0] == M32:
                    return {have[1]}
                left[0] -= 1
                if left[0] < 0 or at in roots or not ways[at]:
                    return None
                if len(ways[at]) > 1:
                    break
                p, changed = ways[at][0]
                if reg in changed:
                    return None
                if sets(code[p]) == reg:
                    return made(p, done)
                at = p
            if (at, reg) in busy:                                # a loop. If it only hands the value on, it adds none
                return set() if busy[at, reg] == done else None
            busy[at, reg] = done
            out = set()
            for p, changed in ways[at]:
                x = None if reg in changed else made(p, done) if sets(code[p]) == reg else look(p, reg, done)
                if x is None or len(out | x) > most:
                    return None
                out |= x
            del busy[at, reg]
            return out

        def made(p, done):
            w, r = code[p], state[p]
            op, x, y = w & 127, w >> 15 & 31, w >> 20 & 31
            m, v = self._out(p, r)[sets(w)]                       # known at once, from the stack too
            if m == M32:
                return {v}
            if p in self.elf.missing or op not in (0x13, 0x33):
                return None
            done += w & 0xfff0707f != 0x13                        # not for a plain move
            regs = [x] if op == 0x13 or x == y else [x, y]
            each = [look(p, i, done) for i in regs]
            if None in each:
                return None
            out = set()
            for values in itertools.product(*each):
                r2 = list(r)
                for i, v in zip(regs, values):
                    r2[i] = const(v)
                m, v = step(w, p, r2)[1]
                if m != M32 or len(out) >= most and v not in out:
                    return None
                out.add(v)
            return out
        return look(a, reg, 0) or None

    def _loops(self):
        """Single-block loops with a known trip count get a weight, so that a loop of SFPNOPs counts as the wait it is. If several blocks enter it,
        the smallest count is the one that is sure. There is none if one of them is unknown: an entry by a call, by a return or from outside the
        program, or a jump into the middle, which makes the first turn shorter."""
        # By the keys of self.nodes: the copies of a function have the addresses of the function itself (_own_copies).
        key = {n: a for a, n in self.nodes.items()}
        into = collections.defaultdict(list)
        for p, n in self.nodes.items():
            for m in n.succ + ([n.ret] if n.ret else []):
                into[key[m]].append((p, n))
        roots = {key[n] for n in self.roots}
        for a in list(self.nodes):
            w = self.elf.code[a]
            if w & 127 != 0x63 or branch_target(w, a) > a:
                continue
            top = branch_target(w, a)
            body = range(top, a, 4)
            if any(x not in self.nodes or self.nodes[x].kind in ('call', 'ret') or self.elf.code[x] & 127 in (0x63, 0x6f, 0x67) for x in body):
                continue
            loop = {*body, a}
            if loop & roots or any(p not in loop for x in loop - {top} for p, _ in into[x]):
                continue
            entries = [(p, n) for p, n in into[top] if p != a]
            if not entries or any(n.kind in ('call', 'ret') for _, n in entries):
                continue
            trips = min(self._turns(body, w, self._out(p, self.state[p])) for p, _ in entries)
            if trips > 1 and a + 4 in self.nodes:                # a loop that is known to have no end has nothing behind it
                n = sum(self.nodes[b].kind == 'tt' and self.nodes[b].tt.counts for b in body)
                self.nodes[a].weight[id(self.nodes[a + 4])] = (trips - 1) * n

    def _turns(self, body, branch, r):
        """How often a loop runs that is entered with the registers r, 0 if that is not known."""
        x, y = branch >> 15 & 31, branch >> 20 & 31
        for turn in range(1, 5001):
            for b in body:
                r = self._out(b, r)
            if r[x][0] != M32 or r[y][0] != M32:
                return 0
            if not branch_taken(branch, r[x][1], r[y][1]):
                return turn
        return 5000

    # REPLAY that loads: the instructions pushed behind it are recorded, and not issued unless the exec bit is set. Code can branch while
    # it records, and the same code can also run without being recorded, so the recorded stretch gets nodes of its own.
    # A function that is called there gets nodes of its own for each call, so that its return goes back to that call, with the number of instructions
    # recorded by then. If the recording ends inside the function, the rest of it is copied too (`behind`), up to the return.

    CALLS = 6                                                    # calls inside calls that are followed while recording, as many as after() remembers

    def _record(self):
        ends = []                                                # (last instruction of a recording, what is executed behind it, copies)
        real = {}                                                # copy behind a recording: the node it is a copy of
        pushed = {}                                              # REPLAY: what the program pushes behind it. Its own successors become the recorded copies
        again = collections.Counter()                            # REPLAY in such a copy: how many recordings led to it, each through a call
        self._keys = {n: a for a, n in self.nodes.items()}       # node: its key in self.nodes. The choices that _choose put behind an instruction have the key of that
        self._choices = {x: a for a, n in self.nodes.items() for x in n.succ if x not in self._keys}
        self._keys.update(self._choices)
        nodes = self._walk()
        for n in nodes:                                          # a copy behind a recording can record again: such copies are added while this runs
            if n.kind != 'tt' or n.tt.name != 'REPLAY' or n.tt.f['load_mode'] == 0:
                continue
            start, count, issue = n.tt.f['start_idx'], n.tt.f['len'], n.tt.f['execute_while_loading']
            if start is None or count is None:
                self.limits['REPLAY recordings of unknown place or length'] += 1
                n.rec = 'all'
                continue
            count, pushed[n] = count or 64, n.succ
            # Each chain of calls has copies of its own. A recording that a chain of functions makes, with several calls in each, has too many chains: then
            # what is recorded in a function is followed once for each number of instructions before it, and returns to all that called it at that number.
            # That leaves out no way. If there are several such callers it adds some, so no pair on it is certain (Node.choice).
            for together in (False, True):
                if self._copy(n, start, count, issue, together, ends, real, pushed, again, nodes):
                    break
        self.__dict__.pop('_sites', None)
        self._short(ends, real)

    def _behind(self, n, a, r):
        """The registers behind n, the instruction at the key a of self.nodes, with r in front of it."""
        if n.succ and n.succ[0] in self._choices and n not in self._choices:       # what it pushes stands behind it, see _choose
            return r
        w, r = self.elf.code[a], self._out(a, r)
        if n.kind != 'call' and w & 3 == 3 and w & 127 in (0x6f, 0x67) and w >> 7 & 31 in LINKS:      # a call that is not followed
            r = tuple(UNKNOWN if i in CALLER_SAVED else x for i, x in enumerate(r))
        return r

    def _ways(self, n, a, r, key):
        """The successors of n, the instruction at the key a, that the program can go to with the registers r. key(node): its key in self.nodes."""
        w = self.elf.code[a]
        if not self.count_turns or w & 3 != 3 or w & 127 != 0x63:
            return n.succ
        (m, x), (k, y) = r[w >> 15 & 31], r[w >> 20 & 31]
        if m != M32 or k != M32:
            return n.succ
        to = branch_target(w, a) if branch_taken(w, x, y) else a + 4
        return [t for t in n.succ if key(t) == to]

    def _copy(self, n, start, count, issue, together, ends, real, pushed, again, nodes):
        """Gives the REPLAY n copies of what it records, with what is executed behind that. together: see _record. Returns False, with nothing done, if the calls have to be
        followed together."""
        copies, behind, new = {}, {}, []                         # copies: {(original node, instructions recorded before it, calls): copy}
        last_ones, called, waiting, cut, dropped = [], collections.defaultdict(list), collections.defaultdict(list), 0, 0
        todo, rest, deep, unfollowed = [], [], False, set()
        regs, taken = {}, set()                                  # regs: {key of a copy: the registers in front of it}; taken: the steps that were made before

        def enter(calls, m, entry, done):
            """`calls` in the function `entry`, called by m. calls: where the functions return to that were called while it recorded, or together the one (entry, done)."""
            if not together:
                return calls + (m.ret,)
            f = entry, done
            if (m.ret, calls) not in called[f]:
                called[f].append((m.ret, calls))
                for link in waiting[f]:
                    link(m.ret, calls)
            return (f,)

        def leave(calls, link, first=True):
            """link(return site, calls there) for each place that the function returns to. A call that never returns has none. first: this return was not here before."""
            if not together:
                if calls[-1]:
                    link(calls[-1], calls[:-1])
                return
            def known(site, outer):
                if site:
                    link(site, outer)
            if first:
                waiting[calls[0]].append(known)
            for x in list(called[calls[0]]):
                known(*x)

        def back(m, calls):
            """What is issued behind the recording from m on."""
            if not calls:
                return m
            if (m, calls) not in behind:
                c = behind[m, calls] = Node('plain' if m.kind == 'ret' else m.kind, m.addr, m.tt, m.via)
                c.where, c.value, real[c] = m.where, m.value, real.get(m, m)
                if c.kind == 'tt' and c.tt.name == 'REPLAY':
                    new.append(c)
                rest.append((c, m, calls))
            return behind[m, calls]

        def copy(m, done, calls, last, r):
            """The copy of m that comes behind the copy `last`, with the registers r, or None if there is none or if this step was made before and leads out of the recording."""
            nonlocal cut, dropped, deep
            if (last, m, done, calls) in taken:
                if (m, done, calls) in copies:
                    arrive((m, done, calls), r)
                return copies.get((m, done, calls))
            taken.add((last, m, done, calls))
            if done == count:
                m = back(m, calls)
                last_ones.append((last, m, copies))
                return m
            # A copy behind a recording can record again, through a call each time. Without a limit a loop over a function that records past its own return has no end.
            if m.kind == 'call' and (not m.succ or (0 if together else len(calls)) + again[n] >= self.CALLS):
                cut += 1
                deep = deep or bool(m.succ)
                return back(m, calls)
            if m.kind == 'ret' and not calls:
                # The function that began the recording returns before it is full. What its caller pushes next is recorded too, and that is not followed. It can also be a way that
                # no program has, like those below, but nothing here shows which. So it is no pass: each place is named.
                unfollowed.add(m.addr)
                return None
            if m.kind == 'tt' and m.tt.name in ('MOP', 'MOP_CFG', 'REPLAY'):
                # Undefined behaviour (PushTensixInstruction.md:69), so no program gets here: two branches that depend on each other
                # were followed in a combination that cannot happen.
                dropped += 1
                return None
            if (m, done, calls) not in copies:
                c = copies[m, done, calls] = Node('plain' if m.kind in ('call', 'ret') else m.kind, m.addr, m.tt, m.via)
                c.where, c.value = m.where, m.value
                if m.kind == 'tt' and not issue:
                    c.kind = 'plain'
                c.succ = []
            arrive((m, done, calls), r)
            return copies[m, done, calls]

        def arrive(at, r):
            old = regs.get(at)
            new = r if old is None else join(old, r)
            if new != old:
                regs[at] = new
                todo.append(at)

        def add(c, y):
            if y and y not in c.succ:
                c.succ.append(y)
        # The registers are followed along the copies. A copy is one instruction at one number of instructions recorded, so in a loop that records, each turn has registers of its
        # own, and a branch with two known registers goes one way: a loop that records 31 times is left after 31 turns and not before. Without that, what the program pushes
        # much later was taken as the rest of the recording. A copy that is reached again with other registers knows only what both have in common, and is done again. That can only
        # add steps, never take one away.
        key = lambda x: self._keys[real.get(x, x)]
        r = self._behind(n, key(n), self.state[key(n)])
        first = [x for x in (copy(m, 0, (), None, r) for m in pushed[n]) if x]
        ended = set()
        while todo or rest:
            if todo:
                at = todo.pop()
                m, done, calls = at
                c, r = copies[at], self._behind(m, key(m), regs[at])
                done += m.kind == 'tt'
                if m.kind == 'ret':
                    leave(calls, lambda site, outer, c=c, done=done, at=at: add(c, copy(site, done, outer, c, regs[at])), at not in ended)
                    ended.add(at)
                else:
                    for x in self._ways(m, key(m), regs[at], key):
                        if (m, x) in n.never:                    # the word of n was chosen by the same condition
                            continue
                        add(c, copy(x, done, enter(calls, m, x, done) if m.kind == 'call' else calls, c, r))
            else:
                c, m, calls = rest.pop()
                c.succ = []
                if m.kind == 'ret':
                    leave(calls, lambda site, outer, c=c: add(c, back(site, outer)))
                elif m.kind == 'call':
                    c.succ, c.ret = m.succ, back(m.ret, calls) if m.ret else None
                else:
                    ahead = pushed.get(m, m.succ)
                    c.succ = [back(x, calls) for x in ahead]
                    c.weight = {id(y): m.weight[id(x)] for x, y in zip(ahead, c.succ) if id(x) in m.weight}
            if deep and not together and again[n] < self.CALLS:
                return False
        mixed = any(len(x) > 1 for x in called.values())         # then a function may return to a caller that it was not called by, on a way that no program has
        for c in (*copies.values(), *behind.values()) if mixed else ():
            c.choice = id(c)
        n.succ, n.rec = first, (start, count, copies)
        nodes += new
        again.update({c: again[n] + 1 for c in new})
        ends += last_ones
        for name, k in (('REPLAY recordings cut short by a call', cut), ('impossible paths dropped', dropped)):
            if k:
                self.limits[name] += k
        for a in unfollowed:
            self.limits[f'{UNFOLLOWED}: REPLAY at {n.addr:#x}, return at {a:#x}'] = 1        # a copy of the REPLAY is the same place
        return True

    def _short(self, ends, real):
        """Marks what is issued only behind a recording that ends inside code which another way records. A kernel that chooses between 12 and 18 instructions chooses the
        length and the code by the same condition, but here every length is followed into every code. So the last 6 of the 18 look issued behind a recording of
        12. Which of the ways the program has depends on conditions that are not compared here, so nothing is certain on this one. An instruction that can be
        reached in another way as well is not marked."""
        recorded = set()                                         # recorded on a way to the end of a recording: the others are known to be impossible
        for copies in {id(k): k for _, _, k in ends}.values():
            of, before = {c: real.get(m, m) for (m, _, _), c in copies.items()}, collections.defaultdict(list)
            for c in of:
                for y in c.succ:
                    before[y].append(c)
            work, been = [c for c, _, k in ends if k is copies], set()
            while work:
                c = work.pop()
                if c not in been:
                    been.add(c)
                    recorded.add(of[c])
                    work += before[c]
        inside = {(c, m) for c, m, _ in ends if real.get(m, m) in recorded}
        if inside:
            seen, work = set(), list(self.roots)
            while work:
                n = work.pop()
                if n not in seen:
                    seen.add(n)
                    work += [m for m in n.succ if (n, m) not in inside] + ([n.ret] if n.ret else [])
            for n in self._walk():
                n.short = n not in seen

    # What the coprocessor and the RISC-V configuration hold when a node is reached

    def explore(self, start, change, wanted, kills=None, cap=2000):
        """Every value the state can have at each wanted node. change(node, state) gives the state behind the node. If kills is given, the
        state is a tuple and kills(node) lists the parts the node overwrites whatever they were, or -1 if it changes one in another way.
        Parts that nothing reads any more are reset, so that states which differ only in old values count as one.

        A function is followed once for each state it is entered with, whoever calls it, and the states it returns with are handed to all those
        callers. Remembering the way to it instead, call by call, took a firmware with many small shared functions past every limit of time."""
        nodes, before = self._walk(), collections.defaultdict(set)
        for n in nodes:
            for m in self.return_sites(n) if n.kind == 'ret' else n.succ:
                before[m].add(n)
        live, quiet = self._live(nodes, before, len(start), wanted, kills) if kills else (None, ())
        roots = set(self.roots)                                  # entered from outside too, which `before` does not show
        out, seen, work = collections.defaultdict(set), set(), []
        callers, results = collections.defaultdict(set), collections.defaultdict(set)     # by (function, state at its entry)

        def reach(n, inside, s):
            """Node n is reached with state s, in the function and entry state `inside`. None: outside any call that was followed."""
            if live is not None:
                m = live[n]
                if not m:
                    return                                       # no wanted node behind it depends on the state
                s = tuple(x if m >> i & 1 else y for i, (x, y) in enumerate(zip(s, start)))
            if len(before[n]) != 1 or n in roots:                # every loop has such a node, so the rest need no memory
                if (n, inside, s) in seen:
                    return
                seen.add((n, inside, s))
            work.append((n, inside, s))
        for r in self.roots:
            reach(r, None, start)
        while work:
            n, inside, s = work.pop()
            if wanted(n):
                if len(out[n]) >= cap and s not in out[n]:
                    self.limits['states not followed'] += 1
                    continue
                out[n].add(s)
            s = change(n, s)
            if n in quiet and n.ret:
                reach(n.ret, inside, s)
            elif n.kind == 'call' and n.ret:
                for m in n.succ:
                    f = m, s
                    if (n.ret, inside) not in callers[f]:
                        callers[f].add((n.ret, inside))
                        for x in list(results[f]):
                            reach(n.ret, inside, x)
                    reach(m, f, s)
            elif n.kind == 'ret' and inside:
                if s not in results[inside]:
                    results[inside].add(s)
                    for m, outer in list(callers[inside]):
                        reach(m, outer, s)
            else:
                for m in self.return_sites(n) if n.kind == 'ret' else n.succ:
                    reach(m, inside, s)
        return out

    def arrivals(self, start, writes, wanted, cap=2000):
        """explore() for a state that instructions only overwrite, part by part, with values that they hold themselves: writes(node) is {part:
        value}. What a function does is then the same for every state it is entered with, so it is followed once, from "each part as at the
        entry". Then the states at the entries are put in. With 660 different entry states for each of many functions this is what ends at all.
        Compared with explore() on programs that explore() can finish: 258 with coprocessor instructions had the same findings and limits. 160 of data movement had too, but they hold
        no pair, so there only the limits say something. The firmware this was written for, tt-lab's batch_mtp, has no result of explore() to compare with."""
        nodes, before = self._walk(), collections.defaultdict(set)
        for n in nodes:
            for m in self.return_sites(n) if n.kind == 'ret' else n.succ:
                before[m].add(n)
        put = {n: w for n in nodes if (w := writes(n))}
        live, quiet = self._live(nodes, before, len(start), wanted, lambda n: put.get(n, ()))
        matter = {n for n in nodes if n in put or wanted(n) or n.kind == 'ret' or n.kind == 'call' and n.ret and n not in quiet}
        same, ahead = object(), {}
        over = lambda s, e: tuple(x if y is same else y for x, y in zip(s, e))       # state s, then the effect e
        # The same state is kept once, however many nodes it reaches: in GCC's build of attn_prefill_compute that is the difference between 1.9 and 0.9 GB.
        once = {}

        def useful(n, s):
            s = tuple(x if live[n] >> i & 1 else y for i, (x, y) in enumerate(zip(s, start)))
            return once.setdefault(s, s)

        def next_that_matter(n):
            """From n on, the first nodes that read or overwrite the state, or where a function begins or ends. Most of a program lies in between."""
            if n not in ahead:
                there, been, todo = [], {n}, [n]
                while todo:
                    x = todo.pop()
                    if x in matter:
                        there.append(x)
                        continue
                    new = [y for y in ([x.ret] if x in quiet else x.succ) if y not in been]
                    been.update(new)
                    todo += new
                ahead[n] = tuple(there)
            return ahead[n]

        # By function, None for what is outside any call that was followed: who calls it with which effect so far, its effects as a whole, and
        # the effects from its entry to each wanted node.
        callers, effects, here = (collections.defaultdict(set) for _ in range(3))
        seen, work = set(), []

        def reach(first, inside, e):
            for n in next_that_matter(first):
                if live[n]:                                      # otherwise no wanted node behind it depends on the state
                    x = n, inside, useful(n, e)
                    if x not in seen:
                        seen.add(x)
                        work.append(x)
        for r in self.roots:
            reach(r, None, start)
        while work:
            n, inside, e = work.pop()
            if wanted(n):
                here[inside].add((n, e))
            if n in put:
                e = tuple(put[n].get(i, x) for i, x in enumerate(e))
            if n.kind == 'call' and n.ret and n not in quiet:
                for f in n.succ:
                    if (n.ret, inside, e) not in callers[f]:
                        callers[f].add((n.ret, inside, e))
                        for x in list(effects[f]):
                            reach(n.ret, inside, over(e, x))
                        reach(f, f, (same,) * len(start))
            elif n.kind == 'ret' and inside:
                if e not in effects[inside]:
                    effects[inside].add(e)
                    for m, outer, x in list(callers[inside]):
                        reach(m, outer, over(x, e))
            else:
                for m in [n.ret] if n in quiet else self.return_sites(n) if n.kind == 'ret' else n.succ:
                    reach(m, inside, e)
        calls, entries, work = collections.defaultdict(set), collections.defaultdict(set, {None: {start}}), [(None, start)]
        for f, who in callers.items():
            for _, inside, e in who:
                if live[f]:
                    calls[inside].add((f, e))
        while work:
            inside, s = work.pop()
            for f, e in calls[inside]:
                x = useful(f, over(s, e))
                if x not in entries[f]:
                    entries[f].add(x)
                    work.append((f, x))
        out = collections.defaultdict(set)
        for inside, pairs in here.items():
            for n, e in pairs:
                for s in entries[inside]:
                    x = over(s, e)
                    if len(out[n]) >= cap and x not in out[n]:
                        self.limits['states not followed'] += 1
                        break
                    out[n].add(x)
        return out

    def _live(self, nodes, before, size, wanted, kills):
        """({node: bit mask of the state parts that a wanted node behind it still reads}, calls to functions that leave the state alone)."""
        dead = {n: list(kills(n)) for n in nodes}
        kept = {n: ~sum(1 << i for i in k if i >= 0) for n, k in dead.items()}
        live = {n: (1 << size) - 1 if wanted(n) else 0 for n in nodes}
        work = [n for n in nodes if live[n]]
        while work:
            n = work.pop()
            for p in before[n]:
                new = live[p] | live[n] & kept[p]
                if new != live[p]:
                    live[p] = new
                    work.append(p)
        quiet = set()
        for c in nodes:
            if c.kind == 'call' and c.ret:
                inside, work = set(), list(c.succ)
                while work:
                    n = work.pop()
                    if n not in inside:
                        if dead[n] or wanted(n):
                            break
                        inside.add(n)
                        work += n.succ + ([n.ret] if n.kind == 'call' and n.ret else [])
                else:
                    quiet.add(c)
        return live, quiet

    def after(self, n, stack):
        """(next node, call stack, Tensix instructions a counted loop issued on the way)."""
        if n.kind == 'call':
            k = (stack + (n.ret,))[-6:] if n.ret else stack
            return [(m, k, 0) for m in n.succ]
        if n.kind == 'ret':
            if stack:
                return [(stack[-1], stack[:-1], 0)]
            return [(m, (), 0) for m in self.return_sites(n)]
        return [(m, stack, n.weight.get(id(m), 0)) for m in n.succ]

    def return_sites(self, ret):
        if not hasattr(self, '_sites'):
            self._sites = collections.defaultdict(set)
            entries = collections.defaultdict(set)
            for c in self._walk():
                if c.kind == 'call' and c.ret:
                    for e in c.succ:
                        entries[e].add(c.ret)
            for e, sites in entries.items():
                seen, work = set(), [e]
                while work:
                    n = work.pop()
                    if n in seen:
                        continue
                    seen.add(n)
                    if n.kind == 'ret':
                        self._sites[n] |= sites
                    work += [n.ret] if n.kind == 'call' and n.ret else n.succ
        return self._sites[ret]

    @staticmethod
    def _different(choices):
        """The choices without repeats: two recordings, or two orders of recording, can leave the same words."""
        return list({repr([([(a, x.mask, x.value, *rest) for a, x, *rest in items], links and sorted(links)) for items, links in c]): c
                     for c in choices}.values())

    @staticmethod
    def _any(choices):
        """One choice that has all these in it, which are equally long: at each layer any of the instructions that one of them has there, in any order."""
        out = []
        for layers in zip(*choices, strict=True):
            items = {(a, w.mask, w.value, via): (a, w, via) for here, _ in layers for a, w, via, *_ in here}
            alone = len(items) == 1 and not any(len(i) > 3 for here, _ in layers for i in here)
            out.append((list(items.values()) if alone else [(*i, True) for i in items.values()], None))
        return out

    def _replace(self, n, *chains, one_by_one=False):
        """Put coprocessor instructions in place of node n. A chain is a list of places that follow each other, and at each place stands one of several choices,
        whatever stands at the others. A choice is a list of layers, one for each instruction issued: (items, links). Items are the instructions that can be there,
        (address, word, how it got there), and True behind them if the place was asked on its own what can stand there. Links are the pairs (index in the layer before, index here) that can follow each other, None for all.
        one_by_one: the places of the chains were asked on their own too, so each of several choices at a place is marked as one (Node.choice).
        The nodes are made from the last layer to the first. Where the same word is followed by the same nodes, two choices share the node: the ways through the
        program stay exactly the same, and the choices of a MOP often end alike."""
        after, n.kind = list(dict.fromkeys(n.succ)), 'plain'
        have, succ = {}, []
        for i, chain in enumerate(chains):
            first = after
            for j, choices in reversed(list(enumerate(chain))):
                ends, first = first, []
                for c, layers in enumerate(choices):
                    behind, into = ends, None                    # the nodes that come next, and the links to them
                    mine = (id(n), i, j, c) if one_by_one and len(choices) > 1 else None
                    for d, (items, links) in reversed(list(enumerate(layers))):
                        here = []
                        for a, (addr, w, via, *alone) in enumerate(items):
                            to = list(dict.fromkeys(x for b, x in enumerate(behind) if into is None or (a, b) in into))
                            choice = (id(n), i, j, c, d, a) if alone else mine
                            key = addr, w.mask, w.value, via, choice, frozenset(map(id, to))
                            if key not in have:
                                have[key] = Node('tt', addr, w, via)
                                have[key].succ, have[key].choice = to, choice
                            here.append(have[key])
                        behind, into = here, links
                    first += [x for b, x in enumerate(behind) if into is None or (0, b) in into]
                first = list(dict.fromkeys(first))
            succ += first
        n.succ = list(dict.fromkeys(succ))

    def assume(self, words):
        """What if the program pushed one of these words where the checker does not know the word? words: {address: [(known bits, value)]}. Only for a program
        read to the end. The unknown word stays one of the choices, and a word that contradicts the known bits is left out."""
        for n in self.issued:
            if n.kind == 'tt' and not n.tt.known:
                fit = [w for w in words.get(n.addr, ()) if not (w[1] ^ n.tt.value) & w[0] & n.tt.mask]
                if fit:
                    self._replace(n, [[[([(n.addr, w, n.via)], None)] for w in dict.fromkeys([*(tt(*w) for w in fit), n.tt])]])
        self.__dict__.pop('_sites', None)
        self.issued = self._walk()

    @staticmethod
    def _layers(rec):
        """(items, links) for each instruction of a recording, True behind an item as in _replace. Code can branch while it records, so an instruction can have alternatives.
        Following the recording's own graph keeps their number small, where a list of all its paths would grow without bound."""
        _, count, copies = rec
        at, mine, which = collections.defaultdict(list), {id(c) for c in copies.values()}, {}
        for (m, d, _), c in copies.items():
            if m.kind == 'tt':
                which[id(c)] = len(at[d])                        # the same instruction can stand here twice, reached by two calls
                at[d].append((m, c))
        out = []
        for d in range(count):
            links = set()
            for a, (_, c) in enumerate(at[d - 1] if d else ()):
                seen, work = set(), list(c.succ)
                while work:
                    x = work.pop()
                    if id(x) in seen or id(x) not in mine:
                        continue
                    seen.add(id(x))
                    if id(x) in which:
                        links.add((a, which[id(x)]))
                    else:
                        work += x.succ
            out.append(([(m.addr, m.tt, *[True] * (c.choice is not None)) for m, c in at[d]], links))
        return out

    # MOP (MOPExpander.md:11-250) and REPLAY (REPLAY.md). A MOP often runs a REPLAY, and which recording is there depends on the path that
    # also set the MOP configuration, so the two are followed together. A slot holds the number of its content, None if unknown.
    # Slots are followed only for the range a REPLAY plays.

    def _expand(self):
        def mop_writes(n):
            """{part of the state: what the instruction puts there}"""
            if n.kind == 'store' and n.where[0] == 'mopcfg':
                return {n.where[1]: n.value}
            return {9: (n.tt.mask & 0xffff, n.tt.value & 0xffff)} if n.kind == 'tt' and n.tt.name == 'MOP_CFG' else {}

        def played(w):
            """(first slot, count) of a REPLAY that plays, None if it does not play or the fields are unknown."""
            if w.name == 'REPLAY' and w.f['load_mode'] == 0 and None not in (w.f['start_idx'], w.f['len']):
                return w.f['start_idx'], w.f['len'] or 64
            return None
        walk = self._walk()
        mops = [n for n in walk if n.kind == 'tt' and n.tt.name == 'MOP']
        plays = [n for n in walk if n.kind == 'tt' and n.tt.name == 'REPLAY']
        recordings = [n for n in plays if n.rec and n.rec != 'all']
        content, known, filled = [], {}, {}                      # content: (items, number of what follows in the recording, links to it)
        for n in recordings:
            new, follows, links = self._layers(n.rec), None, None
            filled[n] = [None] * len(new)
            for d in range(len(new) - 1, -1, -1):
                items, into = new[d]
                if items:
                    # Where neither side has alternatives the link says nothing. Equal words from different recordings are then the same content.
                    plain = follows is None or len(items) == len(content[follows][0]) == 1
                    c = items, None if plain else follows, None if plain else links
                    key = repr(([(a, x.mask, x.value, *alone) for a, x, *alone in items], c[1], c[2] and sorted(c[2])))
                    if key not in known:
                        known[key] = len(content)
                        content.append(c)
                    filled[n][d] = known[key]
                follows, links = filled[n][d], into
        blank = (UNKNOWN,) * 10
        configs = self.arrivals(blank, mop_writes, set(mops).__contains__) if mops else {}
        seqs = {n: {c: self._mop(n.tt, c) for c in configs.get(n, ())} for n in mops}
        users = collections.defaultdict(set)
        for n in plays:
            users[played(n.tt)].add(n)
        for n in mops:
            for q in seqs[n].values():
                for w in q:
                    users[played(w)].add(n)
        users.pop(None, None)
        found, issued = {}, set()                                # issued: content that some word plays
        for (start, count), nodes in users.items():
            index = {(start + i) & 31: i for i in range(min(count, 32))}
            joint = any(n in seqs for n in nodes)

            def written(n):
                """{part of the state: what a recording puts there}"""
                if n.rec == 'all':
                    return {10 + i: None for i in range(len(index))}
                if not n.rec:
                    return {}
                return {10 + index[n.rec[0] + d & 31]: c for d, c in enumerate(filled[n]) if n.rec[0] + d & 31 in index}

            def writes(n):                                       # ten parts of MOP configuration, then the slots
                return written(n) if n.rec else mop_writes(n) if joint else {}
            not_followed = self.limits['states not followed']
            ways = self.arrivals(blank + (None,) * len(index), writes, nodes.__contains__)
            here = collections.defaultdict(set)
            for n, states in ways.items():
                for s in states:
                    here[n, (start, count), s[:10] if n in seqs else None].add(tuple(s[10 + i % 32] for i in range(count)))
            # Recordings that vary independently multiply: in tt-lab's trisc1_pf, 12 slots or more with two contents each. Past 64 ways ask for each slot on its own what can be in it.
            # That allows orders of words that no single way has, and it leaves out none.
            # The same where arrivals() has reached its limit: there it has dropped states, and which ones depends on chance. For a MOP they hold its configuration too.
            full = {n for n, states in ways.items() if len(states) >= 2000}
            many = full | {k[0] for k, v in here.items() if len(v) > 64}
            slots = {n: [set() for _ in index] for n in many}
            for i in range(len(index)) if many else ():
                one = lambda n: {0: w[10 + i]} if n.rec and 10 + i in (w := written(n)) else {}
                # The second part is never overwritten. arrivals() goes on only where something of the start is still read, and a slot is often overwritten on every way.
                for n, states in self.arrivals((None, None), one, many.__contains__).items():
                    slots[n][i] = {s[0] for s in states}
            for k, v in here.items():
                found[k] = slots[k[0]] if len(v) > 64 else v
            for n in full:
                for cfg in configs[n] if n in seqs else (None,):
                    found[n, (start, count), cfg] = slots[n]
            if full:
                self.limits['states not followed'] = not_followed      # every node with dropped states has just been asked again

        def sequence(slots, addr, via, unknown):
            """The layers of these slots' contents, see _replace. unknown: the word for a slot without one."""
            prev, out = None, []
            for x in slots:
                items = [(addr, unknown)] if x is None else content[x][0]
                follows = None not in (prev, x) and content[prev][1] == x
                out.append(([(a, w, via, *alone) for a, w, *alone in items], content[prev][2] if follows else None))
                prev = x
            return out

        def play(n, w, cfg, via):
            """The choices one word of the stream turns into, see _replace."""
            r = played(w)
            if w.name != 'REPLAY':
                return [[([(n.addr, w, via)], None)]]
            if w.f['load_mode']:
                return [[]]
            out = []
            have = found.get((n, r, cfg), ()) if r else [(None,)]
            if isinstance(have, list) and r:                     # each slot on its own
                here, layers = f'{via} (in ttreplay at {n.addr:#x})', []
                for i in range(r[1]):
                    items = {}
                    for x in sorted(have[i % 32], key=str):
                        items.update({(a, w.mask, w.value): (a, w, here) for a, w, *_ in ([(n.addr, SLOT)] if x is None else content[x][0])})
                    layers.append((list(items.values()) if len(items) == 1 else [(*x, True) for x in items.values()], None))
                self.limits['REPLAY of instructions this binary does not record'] += any(None in x for x in have)
                issued.update(*have)
                return [layers]
            for slots in sorted(have, key=str):
                if None in slots:
                    self.limits['REPLAY of instructions this binary does not record'] += 1
                issued.update(slots)
                out.append(sequence(slots, n.addr, f'{via} (in ttreplay at {n.addr:#x})', SLOT if r else tt(0, 0)))
            return self._different(out)
        for n in plays:
            self._replace(n, [play(n, n.tt, None, '')])
        for n in mops:
            # Each word may have several contents. The same word has the same content all through one MOP.
            ways = [(q, {w: play(n, w, cfg, ' (in ttmop)') for w in dict.fromkeys(q)}) for cfg, q in seqs[n].items()]
            if sum(math.prod(map(len, have.values())) for _, have in ways) <= 16:
                self._replace(n, [self._different([[x for w in q for x in pick[w]] for q, have in ways
                                                   for pick in (dict(zip(have, c)) for c in itertools.product(*have.values()))])])
                continue
            # A program that stores one of three words into three places of the template looks like 27 configurations here. Past 16 ways only the places count:
            # at each one any word that stands there in one of the ways, and for a REPLAY at each slot any of its contents. That allows ways that no configuration
            # has, and it leaves out none.
            places = collections.defaultdict(list)
            for q, have in ways:
                chain = places[len(q)] or places[len(q)].extend([] for _ in q) or places[len(q)]
                for at, w in zip(chain, q):
                    at.append(self._any(have[w]))
            self._replace(n, *([self._different(at) for at in chain] for chain in places.values()), one_by_one=True)
        # What plays a recording can be out of sight: a MOP whose word or template is not known, a word that is not known, or another program. Then this is where
        # its instructions are judged: played once from the first to the last, all of them if any is not seen to be played, because nobody knows where such a
        # play begins. Anything can be in front of it and behind it. It gets an entry of its own, so nothing is known there of what was issued or set up before.
        done = set()
        for n in recordings:
            slots = tuple(filled[n])
            if n.tt.f['execute_while_loading'] == 1 or slots in done or all(c is None or c in issued for c in slots):
                continue
            done.add(slots)
            via = f' (recorded at {n.addr:#x}, nothing is seen to play it)'
            front, behind = Node('edge', n.addr, via=f' in front of the recording at {n.addr:#x}'), Node('edge', n.addr, via=f' behind the recording at {n.addr:#x}')
            between = Node('plain', n.addr)
            front.succ, between.succ = [between], [behind]
            self._replace(between, [[sequence(slots, n.addr, via, SLOT)]])
            inside, work = {id(behind)}, [front]
            while work:
                x = work.pop()
                if id(x) not in inside:
                    inside.add(id(x))
                    x.recorded = 'parts' if None in slots else 'whole'
                    work += x.succ
            behind.recorded = front.recorded
            self.roots.append(front)
            self.limits['REPLAY recordings that nothing is seen to play, judged as if played once'] += 1

    def _mop(self, w, cfg):
        word = [tt(m, v) for m, v in cfg]
        nop = lambda x: x.name == 'NOP'
        # Type 0 cannot be read without its flags in word 1. Word 1 of type 1 is the inner count, often a run-time value: the instructions are known without it.
        if w.f['mop_type'] is None or (cfg[1] == UNKNOWN if w.f['mop_type'] == 0 else all(c == UNKNOWN for c in cfg[2:9])):
            self.limits['MOP with a configuration this binary does not set'] += 1
            return [tt(0, 0)]
        if w.f['mop_type'] == 0:
            flags, count, lo = cfg[1][1], w.f['loop_count'], w.f['zmask_lo16_or_loop_count']
            hi = cfg[9][1] if cfg[9][0] & 0xffff == 0xffff else 0
            a = [word[3]] + ([word[4], word[5], word[6]] if flags & 2 else [])
            b = [word[2]] if flags & 1 else []
            skip = [word[7]] + ([word[8]] if flags & 1 else [])
            count = 3 if count is None else count
            mask = None if lo is None else hi << 16 | lo
            # Equal iterations repeat the same neighbours, so four of them show all there is.
            bits = [0] * min(count + 1, 4) if mask == 0 else [0, 0, 1, 1, 0] if mask is None else [mask >> i & 1 for i in range(count + 1)]
            return [x for m in bits for x in (skip if m else a + b)]
        outer, inner = [None if m & 1023 != 1023 else v & 1023 for m, v in cfg[:2]]
        start, end0, end1, loop, loop1, last_all, last_in = word[2:9]
        two = not nop(loop1)
        # Three outer and four inner iterations keep every neighbour pair up to three apart.
        outer = 3 if outer is None else min(outer, 3)
        inner = 3 if inner is None else inner
        inner = min(inner, 2) * 2 if two else min(inner, 4)
        out = []
        for o in range(outer):
            out.append(start)
            for i in range(inner):
                x = loop if not (two and i & 1) else loop1
                if i == inner - 1:
                    x = last_all if o == outer - 1 else last_in
                out.append(x)
            out.append(end0)
            if not nop(end0):
                out.append(end1)
        return [x for x in out if not nop(x)]

    def _walk(self):
        seen, work = [], list(self.roots)
        ids = set()
        while work:
            n = work.pop()
            if id(n) in ids:
                continue
            ids.add(id(n))
            seen.append(n)
            work += n.succ + ([n.ret] if n.ret else [])
        return seen

    def _compress(self):
        """Drop nodes that only pass control on. A path keeps its instructions and their order."""
        live = self._walk()

        def skip(n):
            seen = set()
            while n.kind == 'plain' and len(n.succ) == 1 and not n.weight and id(n) not in seen:
                seen.add(id(n))
                n = n.succ[0]
            return n
        new = {}
        for n in live:
            new[n] = list(dict.fromkeys(skip(m) for m in n.succ))
        for n in live:
            n.weight = {id(skip(m)): n.weight[id(m)] for m in n.succ if id(m) in n.weight}
        for n in live:
            n.succ = new[n]
            n.ret = skip(n.ret) if n.ret else None
        self.roots = [skip(r) for r in self.roots]
        self.__dict__.pop('_sites', None)
        self.issued = self._walk()
        del self.nodes


if __name__ == '__main__':
    for p in sys.argv[1:]:
        q = Program(p)
        for n in sorted(q.issued, key=lambda n: n.addr):
            if n.kind not in ('plain', 'fence'):
                print(f'{n.addr:#x}  {n.kind:8}{n.text()}')
        print(p, len(q.issued), 'nodes', dict(q.limits))
