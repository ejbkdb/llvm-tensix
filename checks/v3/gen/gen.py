#!/usr/bin/env python3
"""Writes random vector programs for V3 (checks/v3/run.py).

  gen.py <folder> --profile P [--n 100] [--seed 1] [--live 1-8] [--depth 6]
  gen.py <folder> --name <name>...     write these programs again

A program's name holds all it was made from: <profile>_l<live>_d<depth>_<seed in hex>. The name and this generator's commit give the
same program and the same input, always. For each program the folder gets
  <name>.cc     SFPI C++                              <name>.in     its input, with edge values
  <name>.undef  lanes with no defined value           <name>.ll     LLVM IR with the same meaning (profiles ir, ircond, irpush)
  <name>.json   the program as lists, the words it should leave in dst_reg[0..63], and what it exercises

Profiles
  arith  no conditions: arithmetic, bit operations, format changes, loads and stores, scalar loops and branches
  cond   v_if, v_elseif, v_else, v_and and blocks up to --depth deep, with loops around and inside them
  mask   small integer programs that are nearly all conditions, for the lane mask model
  ir     ordinary arithmetic only, also written as LLVM IR
  ircond the arithmetic of ir inside the conditions of cond, also written as LLVM IR
  push   as cond, with stores and builtins in between that push SFPSETCC and SFPENCC (lang.PUSHED). They change the lanes, and nothing in the
         source tells the compiler so. GCC gets many of these wrong (FND-049), so it is no reference here. SFPPUSHC, SFPPOPC and SFPCOMPC
         are never pushed, so these runs say nothing about them: checks/B4/pushed.py and LLVM's tests in mask/ have them
  irpush the same with the arithmetic of ir, also written as LLVM IR
  oarith, ocond, oloop   as arith and cond, and cond with more C++ loops and branches, in what the headers of SFPI 7.67.0 take: no subvec_transp of eight, no order of vSMag,
         and no lookup with 6 registers, because GCC 7.67.0 refuses the mode that its own header gives.
         Input 1 always has the edge values, because the old comparisons differ there. With these headers a program means what lang.OLD says
  creg   as cond, but functions of the program write L11 to L14 by hand first, and it uses -1.0, 1.0, 0 and changes of sign more often. GCC takes L11 to be -1.0
         always (FND-058), so it is no reference here. Only C++. vConstNeg1, which names L11 itself, is not used
  ocreg  as creg, in what the older headers take. No GCC of them is a reference here either, so l11.py builds each program twice instead
  half   as cond, with loads of one half of a register, which keep the other (SFPLOAD 14 and 15, SFPLOADI 8 and 10), by the builtins. Only where all lanes are on,
         because GCC crashes on them inside a condition
  lreg   as cond, but the values come from L0 to L7 (sfpreadlreg) and go back to them at the end (sfpwritelreg), in random orders, and more SFPTRANSP, SFPSWAP and lookups
         stand between, SFPTRANSP with its operands in any order. GCC refuses many of these, so a program's meaning is the reference
  raw    as cond, with instructions that the program writes itself between the statements (lang.py, 'run' and 'count'): they take values that sfpwritelreg gives, write
         L0 to L7 and Dst, change lanes and turn them on again, in branches and loops too, and sfpreadlreg takes the results. The program's other variables live
         across, often as many as fit. Dst's counter is moved by INCRWC and SETRWC. GCC is no reference for a variable that is used again after raw code changed the
         register that it was given to, so a program's meaning is the reference
  kernel as raw, in the shape of real kernels: values are loaded, used, given to a run of raw code and not used again, and its results are worked on and stored. How
         many registers a run has, how many are given and how many are read behind it is drawn as often as in the kernels (RUNS)
  call   as cond, with calls of functions that are not inlined while variables live: scalar functions, and some that use vectors themselves
  branched  as raw, or with the runs of kernel, and an if/else around each raw word that writes, reads or stores a register, with a condition that is known only at run time
  chosen as raw, and some words are chosen by a condition that is known only at run time: TTI_X(c ? A : B)
  replay as raw, and in each run words are recorded into the replay buffer and played again, or a MOP runs them, also behind operations of the program and in loops
  card   as arith, with the instruction modes that the simulator does not have (group card in lang.py). For checks/v3/run.py --card
  fault  as cond, with the forms that GCC builds wrongly or not at all, made on purpose (ADR-012). The other profiles avoid them, so that
         GCC is a valid reference. The forms: v_and with "or" (MSK-034), x && (y || z) (MSK-063), four or more v_elseif (MSK-064), a
         run-time value in a condition (MSK-065), a value used again after a kept assignment (MSK-066), and those that this
         generator found: v_and in a loop, a first assignment deep inside, setman with a constant (checks/v3/gen/found.py),
         a C++ if in a condition whose value is tested again later (MSK-068), reading a variable that nothing has set (MSK-069), and
         x = x before and in a C++ branch or loop (MSK-070), and a load soon after a store as F32 to the same place, of a value that may be
         a denormal (FND-041). The same load further away, or of a value that no denormal can be, stays in all profiles, for C2
--live is the number of vector values alive from start to end, 1 to 8. A range draws one per program. The chip has 8 registers and
nothing can spill, so the generator counts what each expression needs on top. GCC still refuses a few programs: fuzz.py replaces those.
"""
import argparse, hashlib, json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ir, lang
from lang import OPS, Bad

PROFILES = ('arith', 'cond', 'mask', 'ir', 'card', 'fault', 'ircond', 'push', 'irpush', 'creg', 'oarith', 'ocond', 'oloop', 'ocreg', 'half', 'lreg', 'raw', 'kernel', 'replay', 'chosen', 'call', 'branched')  # their numbers are part of the seed: add at the end
EDGE_F = [0, 0x80000000, 0x7f800000, 0xff800000, 0x7fc00000, 0xffc00001, 0x7f800001, 1, 0x80000001, 0x007fffff, 0x00800000, 0x80800000,
          0x7f7fffff, 0xff7fffff, 0x3f800000, 0xbf800000, 0x3f000000, 0x40000000, 0x3f7fffff, 0x3f800001, 0x4b000000, 0x477fff00]
EDGE_I = [0, 1, 2, 0xffffffff, 0xfffffffe, 0x7fffffff, 0x80000000, 0x80000001, 0x7ffffffe, 31, 32, 0xffff, 0x10000, 0xffff8000, 0x7ff, 0x800,
          0xfffff800, 0xfffff7ff]

# Runs of raw code that write L0 to L7 in a function with SFPI, and how many there are with so many registers touched, given or read, given by sfpwritelreg, and
# read by sfpreadlreg. From the LLVM IR of 5,629 programs of V5 and 2,548 of V4a, together 938 runs (runs.py). In one a value of the program is alive across the run, in 937 none.
RUNS = {'registers': {1: 204, 2: 271, 3: 189, 4: 94, 5: 24, 6: 96, 8: 60}, 'given': {0: 596, 1: 141, 2: 190, 3: 1, 4: 10}, 'read': {0: 596, 1: 141, 2: 190, 3: 11}}


def pick(r, seq):
    return seq[int(r.integers(0, len(seq)))]


def weighted(r, table):
    w = np.array(list(table.values()), float)
    return list(table)[int(r.choice(len(w), p=w / w.sum()))]


OLD = ('oarith', 'ocond', 'oloop', 'ocreg')        # for the headers of SFPI 7.67.0 and 7.76.0
BY_HAND = ('creg', 'ocreg')                        # L11 to L14 are written by hand
CONDITIONS = ('cond', 'mask', 'fault', 'ircond', 'push', 'irpush', 'creg', 'ocond', 'oloop', 'ocreg', 'half', 'lreg', 'raw', 'kernel', 'replay', 'chosen', 'call', 'branched')  # the profiles that have some
IR = ('ir', 'ircond', 'irpush')                   # those of ordinary arithmetic, for LLVM IR
PUSH = ('push', 'irpush')                         # those that push SFPSETCC and SFPENCC themselves


def fbits(x):
    return np.asarray(x, np.float32).view(np.uint32)


def inputs(r, kinds):
    """32 vectors. Kinds: whole small numbers, ordinary floats, floats over the whole range, edge values, small integers, any bits.
    Some vectors repeat most lanes of an earlier one, so that comparisons for equality have both answers."""
    x = np.zeros((32, 32), np.uint32)
    for v in range(32):
        k = pick(r, kinds)
        any_ = r.integers(0, 1 << 32, 32, dtype=np.uint32)
        x[v] = {'whole': lambda: fbits(r.integers(-8, 9, 32)), 'float': lambda: fbits(r.normal(0, 4, 32)),
                'wide': lambda: any_ & 0x807fffff | r.integers(1, 255, 32).astype(np.uint32) << 23,
                'edgef': lambda: np.array(EDGE_F, np.uint32)[r.integers(0, len(EDGE_F), 32)],
                'edgei': lambda: np.array(EDGE_I, np.uint32)[r.integers(0, len(EDGE_I), 32)],
                'int': lambda: r.integers(-9, 10, 32).astype(np.int32).view(np.uint32), 'any': lambda: any_}[k]()
        if v and r.random() < .25:
            x[v] = np.where(r.random(32) < .6, x[r.integers(0, v)], x[v])
        if k in ('whole', 'float') and r.random() < .3:
            x[v] = np.where(r.random(32) < .2, np.array(EDGE_F, np.uint32)[r.integers(0, len(EDGE_F), 32)], x[v])
    return x


def kinds(r, profile):
    """The kinds of values one input holds."""
    return ['int', 'int', 'int', 'edgei', 'any'] if profile == 'mask' else \
        pick(r, [['whole', 'int'], ['float', 'whole', 'int'], ['float', 'wide', 'edgef', 'edgei', 'int', 'any'], ['edgef', 'edgei', 'int']])


def edges(r, profile, i):
    """The kinds for input i. One input of a program for the old headers always has NaN, infinities, both zeros and INT_MIN."""
    return ['edgef', 'edgei', 'edgef', 'edgei', 'whole'] if profile in OLD and i == 1 else kinds(r, profile)


def extra(name, i):
    """Input number i of a program, from 1; number 0 is the one it was made with. It depends on the name and i alone."""
    r = np.random.default_rng([i, *hashlib.sha256(name.encode()).digest()[:8]])
    return inputs(r, edges(r, name.split('_')[0], i))


class Maker:
    def __init__(self, r, profile, live, depth):
        self.r, self.profile, self.live, self.depth = r, profile, live, depth
        self.ints = profile == 'mask'
        self.simple = profile in ('mask', *IR)
        self.faulty = profile == 'fault'
        self.vars = []       # (name, type), innermost last
        self.maybe = set()   # names that may be undefined in some lane
        self.unset = {}      # names declared empty and not assigned yet -> how many conditions were around the declaration
        self.copies = set()  # names last set inside a condition
        self.values = 0
        self.value = {}      # name -> what it was last given, if that was a plain copy or a constant: equal means the same value
        self.split = 0       # C++ branches and loops around this point
        self.n = 0
        self.row = 0         # where Dst's counter stands
        self.regs = set()    # which of L12 to L14, counted from 0, a function of the program has written
        self.counters = []   # (name, times)
        self.nest = 0        # conditions around this point
        self.stack = 0       # entries of the mask stack they may use
        self.loops = 0
        self.out = 32
        self.size = 0
        self.table = {}
        for name, op in OPS.items():
            if op.group in ('cross', 'half') or profile in OLD and name == 'lut6' or (op.group == 'card' and profile != 'card') or (profile in IR) != (op.group == 'ir' or profile in IR and bool(op.ir)) or (self.ints and (name[0] not in 'ia' or 'F' in op.args + op.ret or
                                       'S' in op.args + op.ret or op.group == 'rare')):
                continue
            self.table.setdefault(op.ret, {})[name] = {'main': 1, 'rare': .25, 'as': .5, 'card': 1.5, 'ir': 1}[op.group] * (
                3 if name in ('fadd', 'fsub', 'fmul', 'iadd', 'isub') or name == 'fneg' and profile in BY_HAND else 1)

    def chance(self, p):
        return self.r.random() < p

    def name(self, prefix='v'):
        self.n += 1
        return f'{prefix}{self.n}'

    def type(self):
        return weighted(self.r, {'I': 3, 'U': 1} if self.ints else {'F': 2, 'I': 1} if self.profile in IR else
                        {'F': 5, 'I': 3, 'U': 1.5, 'S': .7})

    def const(self, t):
        r = self.r
        if self.profile in BY_HAND and t in 'FI' and self.chance(.6 if t == 'F' else .1):
            return ['c', t, pick(r, (0xbf800000, 0xbf800000, 0xbf800000, 0x3f800000, 0x3f800000, 0, 0x80000000))]
        if t == 'F':
            w = weighted(r, {'whole': 5, 'short': 3, 'any': 2, 'edge': 2})
            return ['c', 'F', int({'whole': lambda: fbits(r.integers(-8, 9)), 'short': lambda: fbits(r.integers(-64, 65) / 16),
                                   'any': lambda: fbits(r.normal(0, 10)), 'edge': lambda: pick(r, EDGE_F)}[w]())]
        w = weighted(r, {'small': 6, 'twelve': 2, 'any': 2, 'edge': 2})
        x = int({'small': lambda: r.integers(-9, 10), 'twelve': lambda: r.integers(-2100, 2100), 'any': lambda: r.integers(0, 1 << 32),
                 'edge': lambda: pick(r, EDGE_I)}[w]()) & 0xffffffff
        return ['c', t, x if t != 'S' or x < 1 << 31 or x >> 16 != 0xffff else x & 0x800000ff]

    def index(self, low, high):
        """An index in low..high-1, sometimes through a loop counter."""
        if self.counters and not self.simple and self.chance(.5):  # the LLVM IR has no run-time addresses
            c, times = pick(self.r, self.counters)
            if high - low > times:
                return [c, int(self.r.integers(low, high - max(times, 1) + 1))]
        return int(self.r.integers(low, high))

    def load(self, t):
        return ['ld', t, pick(self.r, lang.LOADS[t]) if not self.simple else lang.LOADS[t][0], self.index(0, 32)]

    def usable(self, t, defined):
        # Reading a variable that nothing has set stops GCC (MSK-069).
        return [n for n, k in self.vars if k == t and (n not in self.unset or self.faulty and self.chance(.5)) and not (defined and n in self.maybe)]

    def leaf(self, t, room, defined, const=True):
        """A variable needs no register of its own; a constant or a load needs one."""
        if self.regs and t in 'FI' and room >= 1 and self.chance(.08):
            x = ['pr', pick(self.r, sorted(self.regs))]
            return x if t == 'I' else ['op', 'asIF', None, x]
        mine = self.usable(t, defined)
        others = [(n, k) for n, k in self.vars if k != t and n not in self.unset and not (defined and n in self.maybe)]
        x = self.r.random()
        if mine and x < .7 or room < 1:
            if mine:
                return ['v', pick(self.r, mine)]
            if others:
                n, k = pick(self.r, others)
                return ['op', f'as{k}{t}', None, ['v', n]]
        if const and x < .88:
            if t in 'FI' and not self.simple and (self.nest == 0 or self.faulty) and self.chance(.1):
                return ['rt', *self.const(t)[1:]]  # the first use of a run-time value inside a condition stops GCC (MSK-065)
            return self.const(t)
        return self.load(t)

    def expr(self, t, room, depth, defined=False, name=None):
        """room: registers this may use beyond the variables, its own result included."""
        if depth == 0 or room < 1 or not name and self.chance(.2):
            return self.leaf(t, room, defined)
        name = name or weighted(self.r, self.table[t])
        op = OPS[name]
        if op.temps + 1 > room:
            return self.leaf(t, room, defined)
        left, args = room - op.temps, []
        # Shapes that GCC merges: products in sums, and signs of both.
        inner = pick(self.r, {'fadd': [0, 1], 'fsub': [0, 1], 'fneg': [0]}.get(name, [None])) if self.chance(.35) else None
        for i, k in enumerate(op.args):
            a = self.expr(k, left - (len(op.args) > 1), depth - 1, defined,
                          (pick(self.r, ('fmul', 'fadd', 'fmul')) if name == 'fneg' else 'fmul') if inner == i else None)
            if a[0] != 'v' and not (a[0] == 'op' and OPS[a[1]].group == 'as' and a[3][0] == 'v'):
                left -= 1
            args.append(a)
        if not self.faulty and name in ('fsetman', 'fcopyman') and (args[1][0] != 'op' or OPS[args[1][1]].group == 'as'):
            args[1] = self.load(op.args[1])  # GCC gets a constant mantissa wrong (FND-035), also through a variable
        if all(a[0] == 'c' for a in args) and self.vars:
            args[0] = self.leaf(op.args[0], 0, defined, False)
        if self.profile in IR and name in ('fadd', 'fsub') and left > 0 and self.chance(.06):
            # A product of two constants in a sum, which LLVM may fold or merge.
            args[int(self.r.integers(0, 2))] = ['op', 'fmul', None, self.const('F'), self.const('F')]
        return ['op', name, op.imm(self.r) if op.imm else None, *args]

    def room(self):
        return 8 - len(self.vars)

    def cond(self, depth, room):
        while True:
            c = self.any_cond(depth, room)
            if (self.faulty or not lang.fence(c)[1]) and not any(map(lang.branches, lang.operands(c))):
                return c

    def narrow(self, depth, first=False):
        """v_and. Unless it comes first in a v_block, its condition may not be complemented: GCC's SFPCOMPC would turn lanes on that
        were already off (found.py, v_and_or)."""
        while True:
            c = self.cond(depth, self.room())
            if self.profile in OLD and not first and lang.flips(c):
                continue
            if first or lang.fence(c)[0] == self.faulty or self.faulty and self.chance(.3):
                return ['narrow', c]

    def any_cond(self, depth, room):
        x = self.r.random()
        if depth and x < .3:
            return [pick(self.r, ('and', 'or')), self.any_cond(depth - 1, room), self.any_cond(depth - 1, room)]
        if depth and x < .4:
            return ['not', self.any_cond(depth - 1, room)]
        t = self.type()
        room = max(room, 0)
        if x > .94 and not self.simple:
            return ['is', pick(self.r, list(lang.TESTS)), self.leaf('F', room, True, False)]
        if x > .88 and t != 'F':
            return ['any', self.expr(t, room, 1, True)]
        a = self.expr(t, room - 1, 1, True)
        if a[0] == 'c':
            a = self.leaf(t, 0, True, False)
        b = self.leaf(t, room - 1, True) if self.chance(.5) else self.const(t)
        rel = pick(self.r, list(lang.RELATIONS) if t != 'S' or self.profile not in OLD else ['eq', 'ne'])
        if self.profile in OLD and b[0] == 'c' and t != 'S' and self.chance(.6):
            n = 0 if self.chance(.3) else b[2]
            if t != 'F' or n >> 23 & 255 not in (0, 255) or not n & 0x7fffffff:
                return ['cmp', rel, t, a, ['num', t, n if t != 'F' or n & 0x7fffffff else 0]]
        return ['cmp', rel, t, *((b, a) if b[0] != 'c' and self.chance(.5) else (a, b))]

    # Statements

    def set(self):
        # The first assignment to an empty variable stands at most one condition deeper than its declaration. Deeper ones make GCC lose
        # lanes: it drops the old value in a later v_else further out (found.py, first_set_nested).
        n, t = pick(self.r, [v for v in self.vars if self.faulty or self.unset.get(v[0], self.nest) >= self.nest - 1])
        room = self.room()
        e = self.expr(t, room + 1, int(self.r.integers(1, 4)))
        if self.live + 1 >= 8 and self.chance(.8) and e[0] == 'op' and len(e) == 5:
            # At full pressure, mostly forms that write over one of their arguments.
            k = OPS[e[1]].args
            tied = OPS[e[1]].tied or 0
            if k[tied] == t and (n not in self.unset or self.faulty):
                e[3 + tied] = ['v', n]
        return self.assign(n, e) or self.set()

    def assign(self, n, e):
        """n = e, or None where it often stops GCC: x = x, and inside a condition y = x after x was set there, which GCC cannot build if
        x and y held the same value before (MSK-066), or x = convert<vSMag>(y). A few of these stay in: many do build."""
        p = e
        while p[0] == 'op' and OPS[p[1]].group == 'as':
            p = p[3]
        if p == ['v', n] or self.nest and not self.faulty and (p[0] == 'v' and p[1] in self.copies or p[:2] == ['op', 'i2s']) and self.chance(.8):
            return None
        if not self.faulty and self.split and n in self.unset and self.chance(.95):
            return None  # an empty variable first set in a C++ branch or loop can crash GCC too (MSK-069; found.py, set_in_loop)
        plain = self.value.get(p[1], p[1]) if p[0] == 'v' else str(p[1:]) if p[0] == 'c' else None
        if plain is not None and not self.faulty and (plain == self.value.get(n, n) or self.split and self.chance(.95)):
            return None  # x gets the value it has, perhaps only when the loop goes round: the hidden x = x of MSK-070
        self.given(n, plain)
        self.unset.pop(n, None)
        (self.copies.add if self.nest else self.copies.discard)(n)
        return ['set', n, e]

    def given(self, n, plain=None):
        """n has a new value: plain, or one that no other variable is known to have."""
        self.values += 1
        self.value[n] = plain if plain is not None else f'new {self.values}'

    def again(self):
        """x = x before a C++ branch or loop and in it, which stops GCC (MSK-070)."""
        n = pick(self.r, [n for n, _ in self.vars if n not in self.maybe] or [None])
        if n is None:
            return [self.set()]
        copy = ['set', n, ['v', n]]
        inner = ['when', self.chance(.5), [copy], []] if self.chance(.6) else ['for', self.name('i'), int(self.r.integers(1, 4)), self.chance(.5), [copy]]
        return [copy, inner]

    def store(self):
        t = self.type()
        mode = pick(self.r, lang.STORES[t]) if not self.simple else lang.STORES[t][0]
        if self.chance(.15) and not self.simple:
            return ['st', mode, self.index(0, 32), self.expr(t, self.room(), 2)]
        i = self.index(self.out, 56) if self.out < 50 else int(self.r.integers(32, 56))
        self.out = min(self.out + 1, 55) if isinstance(i, int) else self.out
        return ['st', mode, i, self.expr(t, self.room(), 2)]

    def grow(self):
        """vFloat t = a * b; t = t + c; and t is stored. The product goes into the sum and is also the old value of the assignment that takes the
        sum: a new variable has no assignment of its own in between. LLVM's merging pass once crashed on that."""
        n, room = self.name('t'), self.room()
        c = self.expr('F', room - 1, 1)
        return [['decl', n, 'F', self.expr('F', room, 1, False, 'fmul')],
                ['set', n, ['op', pick(self.r, ('fadd', 'fsub')), None, *((['v', n], c) if self.chance(.7) else (c, ['v', n]))]],
                ['st', 'F32', int(self.r.integers(32, 56)), ['v', n]]]

    def changed(self, n, t, room):
        """A value made from variable n by one operation that may write over its register. x + c and x * c do if c fits in 16 bits: SFPADDI, SFPMULI."""
        if t == 'F' and room > 1 and self.chance(.6):
            c = np.float32(pick(self.r, (.75, -1.5, 2.5, 3, -.375, 12, -7))).view(np.uint32)
            return ['op', pick(self.r, ('fadd', 'fmul', 'fsub')), None, ['v', n], ['c', 'F', int(c)]]
        ops = [o for o in self.table[t] if OPS[o].args[0] == t and not OPS[o].temps and OPS[o].group != 'as' and o not in ('fsetman', 'fcopyman')
               and (len(OPS[o].args) == 1 or room > 1 or OPS[o].args == t * 2)]
        op = OPS[o := pick(self.r, ops)]
        rest = [self.leaf(k, 1, True) if room > 1 else ['v', n] for k in op.args[1:]]
        return ['op', o, op.imm(self.r) if op.imm else None, ['v', n], *rest]

    def fixed(self):
        """x changed for another use, and then x itself in an instruction that wants it in a fixed register or writes over it: a lookup, SFPCONFIG
        or SFPSWAP. The changed value goes into y, is dead by then, and y is read after. A compiler that puts x into the fixed register too early changes it there: LLVM
        c7fa02af7 did, in 1 of 6,000 programs before this was drawn on purpose. transposed() does the same for SFPTRANSP."""
        room = self.room()
        mine = [(n, t) for n, t in self.vars if n not in self.unset and n not in self.maybe and t in 'FIU']
        pairs = [(a, b) for a, t in mine for b, u in mine if a != b and t == u and self.value.get(a, a) != self.value.get(b, b)]
        floats = [v for v in mine if v[1] == 'F']
        kind = weighted(self.r, {'lut8': 2 if floats and room >= 4 else 0, 'six': 15 if floats and room >= 6 and self.profile not in OLD else 0,
                                 'prgm': 1 if mine and room >= 2 and not self.nest and self.profile not in PUSH else 0,  # the simulator wants all lanes on for SFPCONFIG
                                 'swap': 1 if pairs and room >= 2 else 0, 'none': 1e-9})
        if kind == 'none':
            return [self.set()]
        a, b = pick(self.r, pairs) if kind == 'swap' else (None, None)
        x, t = (a, dict(mine)[a]) if a else pick(self.r, mine if kind == 'prgm' else floats)
        e = self.changed(x, t, room)
        if self.chance(.85):
            more = [o for o in self.table[OPS[e[1]].ret] if OPS[o].args == OPS[e[1]].ret and not OPS[o].temps and OPS[o].group != 'as']
            if more:
                e = ['op', o := pick(self.r, more), OPS[o].imm(self.r) if OPS[o].imm else None, e]
        to = lang.type_of(e, dict(self.vars))
        others = [n for n, u in self.vars if u == to and n not in (x, b) and n not in self.unset]
        y = self.name('t')
        out = [others and self.chance(.3) and self.assign(pick(self.r, others), e) or ['decl', y, to, e]]
        after = [['st', lang.STORES[to][0], int(self.r.integers(32, 56)), ['v', y]]] if out[0][0] == 'decl' else []
        if kind == 'swap':
            self.given(a)
            self.given(b)
            return out + [['swap', a, b]] + after
        if kind == 'prgm':
            k = int(self.r.integers(0, 3))
            out.append(['prgm', k, ['v', x] if t == 'I' else ['op', f'as{t}I', None, ['v', x]]])
            # Used at once: GCC reads the register where the value is used, also after a later write to it (FND-042; found.py, config_kept).
            z = ['op', 'inot', None, ['pr', k]]
            z = z if t == 'I' else ['op', f'asI{t}', None, z]
            return out + [['st', lang.STORES[t][0], int(self.r.integers(32, 56)), z]] + after
        else:
            name = 'lut8' if kind == 'lut8' else 'lut6' if self.profile != 'card' else pick(self.r, ('lut32', 'lut6'))
            z = ['op', name, OPS[name].imm(self.r), ['v', x]]
        return out + [self.chance(.7) and self.assign(x, z) or ['st', lang.STORES[t][0], int(self.r.integers(32, 56)), z]] + after

    def transposed(self, first):
        """The same for SFPTRANSP, which wants all 8 registers. So x is changed while the last of them is still free."""
        n, t = pick(self.r, self.vars[:7])
        first.insert(7, ['st', lang.STORES[t][0], int(self.r.integers(32, 56)), self.changed(n, t, 1)])
        for v, _ in self.vars:
            self.given(v)
        return first + [['transp', [v for v, _ in self.vars]]]

    def reload(self):
        """A store as F32 of a value that may be a denormal, and a load of the same place (FND-041)."""
        i, t = int(self.r.integers(0, 32)), pick(self.r, 'FU')
        value = ['op', 'asUF', None, self.load('U')]
        return [['st', 'F32', i, value], ['st', 'U32', int(self.r.integers(32, 56)), ['ld', 'U', 'U32', i] if t == 'U' else ['op', 'asFU', None, ['ld', 'F', 'F32', i]]]]

    def scoped(self, make):
        """A nested body. Names declared in it end with it."""
        n = len(self.vars)
        body = make()
        del self.vars[n:]
        return body

    def part(self, size, narrow=False):
        def make():
            body = []
            if narrow and self.chance(.15):
                body.append(self.narrow(1))
            body += self.body(size)
            if narrow and self.chance(.1):
                body.append(self.narrow(1))
                body.append(self.set())
            return body
        return self.scoped(make)

    def branch(self, size):
        parts = [[self.cond(2 if self.chance(.4) else 0, self.room()), None]]
        self.nest += 1
        more = int(self.r.integers(0, 6 if self.faulty else 3)) if self.chance(.35) and self.stack < (3 if self.faulty else 5) else 0
        self.stack += 1 + more
        parts[0][1] = self.part(size, True)
        for _ in range(more):
            c = self.cond(1 if self.chance(.3) else 0, self.room())
            parts.append([c, self.part(max(size // 2, 1), True)])
        last = self.part(size, False) if self.chance(.55) else None
        self.nest -= 1
        self.stack -= 1 + more
        return ['if', parts, last]

    def block(self, size):
        self.nest += 1
        self.stack += 1

        def make():
            out = []
            for i in range(int(self.r.integers(1, 4))):
                out += [self.narrow(1 if self.chance(.3) else 0, i == 0), *self.body(max(size // 2, 1))]
            return out
        body = self.scoped(make)
        self.nest -= 1
        self.stack -= 1
        return ['block', body]

    def loop(self, size):
        times = int(self.r.integers(2, 5)) if self.chance(.85) else int(self.r.integers(0, 2))
        # No v_and directly in a loop inside a condition: GCC builds it only if it unrolls the loop (MSK-060), and then it can lose old
        # lanes (MSK-048).
        c = self.name('i')
        self.counters.append((c, times))
        self.loops += 1
        body = self.part(size)
        drop = self.faulty and self.nest and self.chance(.4)
        if drop:
            body.insert(0, self.narrow(0))
        self.loops -= 1
        self.counters.pop()
        return ['for', c, times, not drop and self.chance(.5), body]

    def local(self):
        n, t = self.name('t'), self.type()
        e = self.expr(t, self.room(), 2)
        self.vars.append((n, t))
        return ['decl', n, t, e]

    def filled(self, size):
        """A value that is declared empty and then set by the parts of a condition: defined where they cover all lanes."""
        n, t = self.name('t'), self.type()
        c = self.cond(0, self.room())
        self.vars.append((n, t))
        self.maybe.add(n)
        room = self.room() + 1
        full = self.chance(.85)
        q = ['if', [[c, [['set', n, self.expr(t, room, 1, True)]]]], [['set', n, self.expr(t, room, 1, True)]] if full else None]
        if full:
            self.maybe.discard(n)
        return [['decl', n, t, None], q]

    def body(self, size):
        out = []
        conditions = self.profile in CONDITIONS
        for _ in range(size):
            self.size += 1
            deep = self.nest < self.depth and self.stack < 7 and self.size < 40
            table = {'set': 6, 'store': .6 if self.nest else 1, 'local': .8 if self.room() > 1 else 0,
                     'if': (4 if self.nest < 2 else 3 if self.nest < self.depth - 1 else 1.5) if conditions and deep else 0,
                     'block': .5 if conditions and deep else 0, 'filled': .4 if conditions and deep and self.room() > 1 else 0,
                     'loop': (.7 if conditions else 1) if self.loops < 2 and self.size < 30 else 0,
                     'when': (.8 if self.faulty and self.nest else .25) if self.size < 30 else 0,
                     'pair': 0 if self.simple else .7, 'fixed': 0 if self.ints else 1}
            if self.profile in IR:
                table['grow'] = .6
            if self.profile == 'oloop':
                table['loop'], table['when'] = 4 * table['loop'], 6 * table['when']
            if self.profile in PUSH:
                table['pushed'] = 3
            if self.profile in ('raw', 'replay', 'chosen', 'branched'):
                table['by_hand'], table['counted'] = 5 if self.room() > 1 else 0, 1
            if self.profile == 'call':
                table['callee'] = 0 if self.nest else 3  # a call in a condition is an error: ADR-013, spec/interfaces.md section 12
            if self.faulty:
                table['again'] = table['reload'] = .4
            k = weighted(self.r, table)
            small = int(self.r.integers(1, 4))
            if k in ('set', 'store', 'local'):
                out.append(getattr(self, k)())
            elif k == 'if':
                out.append(self.branch(small))
                if self.faulty and tests_again(out[-1]) and self.chance(.8):
                    out.append(['when', tests_again(out[-1])[0], self.part(small), [], True])
            elif k == 'block':
                out.append(self.block(small))
            elif k == 'filled':
                out += self.filled(small)
            elif k == 'again':
                out += self.again()
            elif k in ('pushed', 'by_hand', 'counted', 'callee'):
                out += getattr(self, k)()
            elif k == 'grow':
                out += self.grow()
            elif k == 'fixed':
                out += self.fixed()
            elif k == 'reload':
                out += self.reload()
            elif k == 'loop':
                self.split += 1
                out.append(self.loop(small))
                self.split -= 1
            elif k == 'when':
                self.split += 1
                before, truth = dict(self.unset), self.chance(.6)
                first = self.part(small)
                after, self.unset = self.unset, dict(before)  # what the first part sets is not set in the other
                other = self.part(1) if self.chance(.4) else []
                self.unset = {k: v for k, v in before.items() if k in after or k in self.unset}
                out.append(['when', truth, first, other] + ([True] if self.faulty and self.chance(.6) else []))
                self.split -= 1
            else:
                out += self.pair()
        return out

    def push(self, what):
        return ['push', what, pick(self.r, lang.WAYS)]

    def pushed(self):
        """Lanes switched off by a pushed instruction, code in the lanes that are left, and mostly all lanes on again. No variable is declared
        in between, because most of its lanes would have no value. If the lanes stay off, the code that follows runs in few of them: also the
        next round of a C++ loop, and the other parts of a condition. A program turns all on before it stores its results."""
        out = [self.push('first' if self.chance(.5) else 'rest')]
        for _ in range(int(self.r.integers(1, 4))):
            deep = self.nest < self.depth and self.stack < 7 and self.size < 40
            out.append(self.branch(1) if deep and self.chance(.25) else self.store() if self.chance(.15) else self.set())
        return out + ([self.push('all')] if self.chance(.8) else [])

    def other(self, word, free, can):
        """The same kind of word with another number, source or target."""
        r, (k, d, reads, i) = self.r, word
        ways = ['number'] * (i is not None) + ['source'] * bool(reads) + ['target'] * (d is not None and k not in lang.TIED)
        way = pick(r, ways)
        if way == 'number':
            i = int(r.integers(-31, 32)) if k == 'shift' else int(r.integers(32, 56)) if k == 'store' else int(r.integers(0, 32)) if k == 'load' else int(r.integers(0, 1 << 16))
        elif way == 'target':
            d = pick(r, free)
        else:
            reads = [*reads[:-1], pick(r, can)]
        return [k, d, reads, i]

    def words(self, n, regs, full, busy, flow=True, choose=True):
        """n instructions that write registers of regs. full: the registers that have a value in every lane that is on. busy: those that no word may write."""
        r, out = self.r, []
        free, choose, tested = [x for x in regs if x not in busy], choose and self.profile == 'chosen', []

        def add(word):
            if choose and self.chance(.12) and (two := self.other(word, free, sorted(full) or [9])) != word:
                if not tested or self.chance(.6):
                    tested.append([self.name('c'), self.chance(.5)])
                out.append(['choose', *pick(r, tested), [word, two]])
                if two[1] != word[1]:
                    return  # which of the two registers has a value now is not known
            else:
                out.append(word)
            full.update({word[1]} - {None})
        for _ in range(n):
            can = sorted(full)
            if flow and self.chance(.12):
                # What a branch or a loop of no rounds leaves unset has no value behind it.
                body = self.words(int(r.integers(1, 4)), regs, set(full), busy, False)
                out.append(['when', self.chance(.5), body] if self.chance(.5) else ['for', self.name('i'), int(r.integers(0, 4)), self.chance(.5), body])
                continue
            k = weighted(r, {'const': .7 if can else 5, 'load': .7, 'store': .6 if can else 0, **dict.fromkeys(lang.WORDS, 1 if can else 0)})
            source = lambda: pick(r, can) if self.chance(.85) else pick(r, (9, 10))
            if k == 'store':
                add(['store', None, [pick(r, can)], int(r.integers(32, 56))])
                continue
            d, i, reads = pick(r, free), None, []
            if k in ('const', 'loadi', 'loadis', 'loadib'):
                k = pick(r, ('loadi', 'loadis', 'loadib')) if k == 'const' else k
                i = int(pick(r, (0x3f80, 0xbf80, 0x4000, 0x3f00))) if k == 'loadib' and self.chance(.7) else int(r.integers(0, 64)) if self.chance(.6) else int(r.integers(0, 1 << 16))
            elif k == 'load':
                i = int(r.integers(0, 32))
            elif k in lang.TIED:
                d = pick(r, [x for x in can if x in free] or [None])
                if d is None:
                    continue
                reads = [d, source()]
            else:
                reads = [source() for _ in range({'mad': 3, 'mul': 2, 'sum': 2}.get(k, 1))]
                i = int(r.integers(-31, 32)) if k == 'shift' else None
            add([k, d, reads, i])
        return out

    def singly(self, words, tape):
        """Each word recorded alone, and then played."""
        out = []
        for w in words:
            if w[0] in (*lang.NESTED, 'cc', 'all'):
                out.append(w)
                continue
            size, ways = lang.count([w]), [pick(self.r, ('lltt', 'word', 'buffer')) for _ in range(2)]
            slot = int(self.r.integers(0, 33 - size))
            tape[:] = [t for t in tape if t[0] + t[2] <= slot or slot + size <= t[0]] + [[slot, [w], size]]
            out += [['record', slot, False, ways[0], [w]], ['play', slot, ways[1], [w]]]
        return out

    def taped(self, words, regs, full, busy, tape):
        """The words, and behind them a recording that they or later parts play. tape: [slot, words, instructions] of what the buffer has."""
        r, words, way = self.r, list(words), lambda: pick(self.r, ('lltt', 'word', 'buffer'))
        for _ in range(int(r.integers(1, 4))):
            if self.chance(.35):
                has = set(full)
                take = [w for w in self.words(int(r.integers(2, 5)), regs, has, busy, False, False) if w[0] in lang.IN_MOP][:2]
                if take:
                    words.append(['mop', int(r.integers(1, 4)), int(r.integers(1, 4)), way(), take])
                    full |= lang.written(take)
                continue
            if not tape or self.chance(.25):
                has = set(full)
                take = self.words(int(r.integers(1, 6)), regs, has, busy, False, False)
                size = lang.count(take) if take else 0
                if not 0 < size <= 32:
                    continue
                slot, runs = int(r.integers(0, 33 - size)), self.chance(.5)
                tape[:] = [t for t in tape if t[0] + t[2] <= slot or slot + size <= t[0]] + [[slot, take, size]]
                words.append(['record', slot, runs, way(), take])
                if runs:
                    full |= has
            else:
                slot, take, _ = pick(r, tape)
                has = set(full)
                for w in take:
                    if any(x < 8 and x not in has for x in w[2]):
                        break
                    has |= {w[1]} - {None}
                else:
                    if not lang.written(take) & busy:
                        play = ['play', slot, way(), take]
                        words.append(['for', self.name('i'), int(r.integers(1, 4)), self.chance(.5), [play]] if self.chance(.3) else play)
                        full |= has
        return words

    def branched(self, words):
        """Profile branched: each word in an if/else. The word that the program means always runs; in the other arm stands SFPNOP, or now and then another word for the same register."""
        if self.profile != 'branched':
            return words
        out, tested = [], []
        for w in words:
            if w[0] in lang.NESTED:
                out.append([*w[:-1], self.branched(w[-1])])
            elif w[0] in ('cc', 'all'):
                out.append(w)  # the lanes may not depend on it
            else:
                two = ['loadi', w[1], [], int(self.r.integers(0, 1 << 15))] if w[1] is not None and self.chance(.15) else ['nop', None, [], None]
                if not tested or self.chance(.8):
                    tested.append([self.name('c'), self.chance(.5)])
                name, truth = pick(self.r, tested)
                out.append(['either', name, truth, [w, two] if truth else [two, w]])
        return out

    def wrapped(self, words, kind):
        """Some neighbours among the words as assembly text or in a function."""
        r = self.r
        good = [i for i, w in enumerate(words) if w[0] not in (*lang.NESTED, 'cc', 'all')]
        if not good:
            return words
        a = b = pick(r, good)
        while b + 1 in good and self.chance(.7):
            b += 1
        return words[:a] + [[kind, words[a:b + 1]]] + words[b + 1:]

    def silent(self, room, x=None):
        """Statements that do not end what a sfpwritelreg promises (lang.quiet): each is one of its forms. x: the variable to store, if there is one."""
        r, out = self.r, []
        mine = [n for n, _ in self.vars if n not in self.maybe and n not in self.unset]
        kinds = dict(self.vars)
        pairs = [(a, b) for a in mine for b in mine if a != b and kinds[a] == kinds[b] and kinds[a] in 'FI']
        ints = [n for n in mine if kinds[n] == 'I']

        def store():
            if room > 0 and self.chance(.25):
                return ['st', lang.STORES[t := pick(r, 'FI')][0], int(r.integers(32, 56)), self.const(t)]
            n = x if x and self.chance(.6) else pick(r, mine)
            return ['st', lang.STORES[kinds[n]][0], int(r.integers(32, 56)), ['v', n]]
        for _ in range(int(r.integers(1, 4))):
            kind = weighted(r, {'store': 3 if mine else 0, 'compare': 3 if pairs and room > 0 else 0, 'step': 1.5, 'config': 1.5 if room > 0 and not self.nest else 0})
            if kind == 'store':
                out.append(store())
            elif kind == 'compare':
                a, b = pick(r, pairs)
                other = self.const(kinds[a]) if self.chance(.35) else ['v', b]
                out.append(['if', [[['cmp', pick(r, list(lang.RELATIONS)), kinds[a], ['v', a], other], [store()]]], [store()] if self.chance(.4) else None])
            elif kind == 'step':
                out += [['step', 1], *([store()] if mine else []), ['count', 'set', self.row]]
            else:
                out.append(['prgm', int(r.integers(0, 3)), ['v', pick(r, ints)] if ints and self.chance(.4) else ['c', 'I', int(pick(r, (0x40490fdb, 0x3f800000, 5, int(r.integers(0, 1 << 31)))))]])
        return out

    def by_hand(self):
        """A run of the program's own instructions, with its values in some registers and its other variables alive across. Around it stand a value whose last use is
        directly in front and one that is first made directly behind: no compiler may move these into the run."""
        r, out = self.r, []
        few = min(self.room(), 6)
        regs = [int(x) for x in r.permutation(8)[:few if self.chance(.35) else int(r.integers(2, few + 1))]]
        mine = [n for n, _ in self.vars if n not in self.maybe and n not in self.unset]
        own, fresh = len(self.vars), None
        if self.chance(.5) and mine:
            t = self.name('t')
            kind = dict(self.vars)[x := pick(r, mine)]
            same = [o for o in self.table[kind] if OPS[o].args == kind * 2 and not OPS[o].temps and OPS[o].group != 'as' and o not in ('fsetman', 'fcopyman')]
            if same:
                out += [['decl', t, kind, self.load(kind)], ['set', x, ['op', o := pick(r, same), OPS[o].imm(r) if OPS[o].imm else None, ['v', x], ['v', t]]]]
                self.given(x)
                fresh = x
        parts, full, busy, tape = [], set(), set(), []
        for k in range(1 if self.chance(.55) and self.profile != 'replay' else int(r.integers(2, 4))):
            between, front, given, behind = [], [], [], []
            if k and full and self.profile in ('raw', 'chosen', 'branched') and self.chance(.4):
                # Only operations without a vector as their result. What sfpwritelreg put into a register is still there: words read it, or in_use() does.
                kinds = {**dict(self.vars), **lang.types_of([['run', parts, []]])}
                if not lang.held(parts, kinds):
                    parts[-1][4].append(pick(r, sorted(full)))
                still = lang.held(parts, kinds)
                between = self.silent(self.room() - len(regs), fresh)
                front = [x for x in sorted(full) if self.chance(.15 if x in still else .8)]
                full = still | set(front)
                busy = busy & full | {x for x in sorted(still) if self.chance(.7)}
            elif k and self.chance(.5):
                # Operations of the program end the run. in_use() in front of the next part keeps what stands in a register.
                room = self.room() - len(regs)
                between = [['st', 'I32', int(r.integers(32, 56)), self.expr('I', room, 2)]] if room > 0 or any(t == 'I' and n in mine for n, t in self.vars) else [['count', 'inc', 0]]
                front = [x for x in sorted(full) if self.chance(.8)]
                full, busy = set(front), busy & set(front)
            for x in regs:
                if x in front or x in busy:
                    continue
                if mine and self.chance(.35 if k == 0 else .15):
                    given.append([x, pick(r, mine)])
                elif k and full and self.chance(.25):
                    given.append([x, pick(r, sorted(full))])
                else:
                    continue
                full.add(x)
            for x, v in given:
                if self.chance(.3):
                    busy.add(x)  # only read, as the value of _trunc_body_ is
            busy = set(sorted(busy)[:len(regs) - 1])
            words = self.words(int(r.integers(1, 7)), regs, full, busy)
            if self.profile == 'replay':
                words = self.singly(words, tape) if self.chance(.3) else self.taped(words, regs, full, busy, tape)
                words = self.wrapped(words, 'text') if self.chance(.4) else words
            if self.nest == 0 and full and self.chance(.35):
                # Lanes off in the middle of the run, and all on again. A register that these words set for the first time has no value in the others.
                words += [['cc', None, [pick(r, sorted(full))], int(pick(r, (0, 2, 4, 6)))], *self.words(int(r.integers(1, 4)), regs, set(full), busy, False), ['all', None, [], None]]
            parts.append([between, front, given, self.branched(words), behind])
        if not full:
            return [self.set()]
        takes = []
        for x in [int(x) for x in r.permutation(sorted(full))][:int(r.integers(1, 4))]:
            takes.append([self.name('t'), pick(r, 'FIU'), x])
        while missing := lang.loose(parts, takes):
            k, x = missing[0]
            parts[k][1 if self.chance(.1) else 4].append(x)  # in front it holds the register back to the start of the function
        out.append(['run', parts, takes])
        if self.chance(.5) and self.room() > len(takes) + 1:
            t, kind = self.name('t'), self.type()
            out += [['decl', t, kind, self.expr(kind, self.room() - len(takes), 1)], ['st', lang.STORES[kind][0], int(r.integers(32, 56)), ['v', t]]]
        for t, kind, _ in takes:
            # Stored in any case: a read that nobody uses reserves nothing, and a compiler may find out that a variable is not used.
            out.append(['st', lang.STORES[kind][0], int(r.integers(32, 56)), ['v', t]])
            to = [n for n, u in self.vars[:own] if u == kind and n not in self.unset]
            out += [q for q in [self.assign(pick(r, to), ['v', t]) if to and self.chance(.4) else None] if q]
        return out  # with an operation behind the run: two must not become one

    def kernel_run(self):
        """A run with the sizes of RUNS. No variable from before is used behind it, but in one of 20, because `_sfpu_binary_remainder_` has two that are."""
        r = self.r
        regs = [int(x) for x in r.permutation(8)[:weighted(r, RUNS['registers'])]]
        mine = [n for n, _ in self.vars if n not in self.maybe and n not in self.unset]
        given = [[x, pick(r, mine)] for x in regs[:weighted(r, RUNS['given'])]] if mine else []
        full = {x for x, _ in given}
        first = [['load', x, [], int(r.integers(0, 32))] for x in regs if x not in full and (not full or self.chance(.5))]
        full |= {q[1] for q in first}
        words = first + self.words(int(r.integers(1, 7)), regs, full, set())
        if self.profile == 'replay':
            words = self.singly(words, []) if self.chance(.3) else self.taped(words, regs, full, set(), [])
            for kind in ('text', 'call'):
                words = self.wrapped(words, kind) if self.chance(.5) else words
        if self.chance(.3):
            words += [['cc', None, [pick(r, sorted(full))], int(pick(r, (0, 2, 4, 6)))], *self.words(int(r.integers(1, 4)), regs, set(full), set(), False), ['all', None, [], None]]
        takes = [[self.name('t'), pick(r, 'FIU'), int(x)] for x in r.permutation(sorted(full))[:weighted(r, RUNS['read'])]]
        if not takes:
            words.append(['store', None, [pick(r, sorted(full))], int(r.integers(32, 56))])
        parts = [[[], [], given, self.branched(words), []]]
        while missing := lang.loose(parts, takes):
            parts[missing[0][0]][4].append(missing[0][1])
        self.vars = [self.vars[int(i)] for i in r.permutation(len(self.vars))[:2]] if self.chance(.05) and not any(w[0] == 'call' for w in words) else []
        self.vars += [(t, kind) for t, kind, _ in takes]
        return [['run', parts, takes]]

    def kernel(self):
        out = []
        for _ in range(weighted(self.r, {1: 6, 2: 3, 3: 1})):
            self.vars, self.maybe, self.unset, self.copies, self.value = [], set(), {}, set(), {}
            for _ in range(self.live):
                n, t = self.name(), self.type()
                out.append(['decl', n, t, self.load(t)])
                self.vars.append((n, t))
            out += self.body(int(self.r.integers(0, 3))) + self.kernel_run()
            # A result that nobody stored would reserve nothing.
            out += [['st', lang.STORES[t][0], int(self.r.integers(32, 56)), ['v', n]] for n, t in self.vars]
            out += [['st', lang.STORES[t][0], int(self.r.integers(32, 56)), self.expr(t, self.room(), 2)] for _, t in self.vars[:1]]
        if self.chance(.5):
            out = [['for', self.name('i'), int(self.r.integers(2, 5)), self.chance(.5), out + [['step', 1]]]]
        return out

    def callee(self):
        """A call while the variables live. The function knows none of them. In one program all functions are scalar, or all use vectors."""
        if self.scalar:
            return [['callee', []]]
        outer, self.vars, counters, self.counters = self.vars, [], self.counters, []
        body = [['st', lang.STORES[t][0], int(self.r.integers(32, 56)), self.expr(t, 8, 2)] for t in [self.type() for _ in range(int(self.r.integers(1, 3)))]]
        self.vars, self.counters = outer, counters
        return [['callee', body]]

    def counted(self):
        """Statements with Dst's counter somewhere else, moved there and back by hand or by dst_reg."""
        outer, n = self.row, int(self.r.integers(1, 4))
        if outer + n > 5:
            return [self.set()]
        way = pick(self.r, ('inc', 'set', 'step'))
        self.row += n
        body = self.scoped(lambda: self.body(int(self.r.integers(1, 3))))  # printed without braces: every name is used once
        self.row = outer
        return [['count', way, outer + n if way == 'set' else n] if way != 'step' else ['step', n], *body, ['count', 'set', outer]]

    def cregs(self):
        """Calls that write L11 to L14, now and then in a C++ if."""
        out = []
        for _ in range(int(self.r.integers(1, 4))):
            n = weighted(self.r, {11: 5, 12: 1, 13: 1, 14: 1})
            q = ['creg', n, pick(self.r, (0x40000000, 0x3f000000, 0, 0x3f800000, 0xc0490fdb, int(self.r.integers(0, 1 << 32))))]
            if self.chance(.2):
                out.append(['when', self.chance(.5), [q], []])
            else:
                out.append(q)
                self.regs |= {n - 12} - {-1}
        return out

    def pair(self):
        by = {}
        for n, t in self.vars:
            if n not in self.unset:
                by.setdefault(t, []).append(n)
        two = [t for t, v in by.items() if len(v) > 1]
        if not two:
            return [self.set()]
        t = pick(self.r, two)
        a, b = (by[t][int(i)] for i in self.r.choice(len(by[t]), 2, replace=False))
        if t in 'FS' and self.chance(.6):
            self.given(a)
            self.given(b)
            return [['minmax', a, b, pick(self.r, [0, 15, 0, 15, 3, 5, 10, 12] if self.profile != 'card' else list(range(16)))]]
        if self.value.get(a, a) == self.value.get(b, b):
            return [self.set()]  # the same as x = x
        self.given(a)
        self.given(b)
        return [['swap', a, b]]

    def regrouped(self, kinds):
        """An instruction that wants its operands in registers next to each other or in fixed ones: SFPTRANSP of all eight in any order, SFPSWAP, or a lookup."""
        names = [n for n in kinds if n not in self.maybe]
        if len(names) == 8 and len(set(kinds.values())) == 1 and set(kinds.values()) <= set('FIU') and self.chance(.6):
            return ['transp', [names[int(i)] for i in self.r.permutation(8)]]
        same = [(a, b) for a in names for b in names if a != b and kinds[a] == kinds[b] and kinds[a] in 'FS']
        if same and self.chance(.6):
            return ['minmax', *pick(self.r, same), pick(self.r, [0, 15, 3, 5, 10, 12])]
        x = pick(self.r, [n for n in names if kinds[n] == 'F'] or [''])
        name = pick(self.r, ('lut8', 'lut6')) if len(names) < 4 else 'lut8'
        return ['set', x, ['op', name, OPS[name].imm(self.r), ['v', x]]] if x else ['st', 'I32', int(self.r.integers(32, 56)), ['c', 'I', 1]]

    def finish(self, place, last):
        """The last stores, or in one of three programs with raw code some of the variables in registers, held over statements in front of raw stores or to the end of the function."""
        r = self.r
        if self.profile not in ('raw', 'chosen', 'branched') or not self.chance(.35):
            return last
        n = int(r.integers(1, min(4, self.live) + 1))
        some = [int(k) for k in r.permutation(self.live)[:n]]
        regs = [int(x) for x in r.permutation(8)]
        rest = [q for k, q in enumerate(last) if k not in some]
        return rest + [['out', [[self.vars[k][0], regs[k], place + k] for k in some], self.silent(8 - self.live), self.chance(.5)]]

    def top(self, body):
        """Things that only make sense with all lanes on, put between the statements of the program."""
        r, kinds = self.r, {n: t for n, t in self.vars}
        extra = []
        if self.chance(.12) and self.profile not in OLD and len(self.vars) == 8 and self.live == 8 and not self.maybe and len(set(kinds.values())) == 1 and set(kinds.values()) <= set('FIU'):
            extra.append(['transp', [n for n, _ in self.vars]])
        ints = [n for n, t in self.vars if t == 'I' and n not in self.maybe]
        if ints and self.chance(.15):
            n = pick(r, ints)
            # Stored at once: if nothing reads the result, GCC writes an instruction its own assembler refuses (PAS-dce_4; found.py,
            # unused_shuffle).
            extra.append(['st', 'I32', int(r.integers(32, 56)), ['op', pick(r, ('ror1', 'shr1')), None, ['v', n]]])
        if self.profile == 'lreg':
            for _ in range(int(r.integers(1, 5))):
                extra.append(self.regrouped(kinds))
        if self.profile == 'half':
            for _ in range(int(r.integers(1, 5)) if kinds and 'I' in kinds.values() else 0):
                n, old = pick(r, ints or ['']), pick(r, ints or [''])
                op = pick(r, ('lo14', 'hi15', 'hi8', 'lo10'))
                if n:
                    extra.append(['set', n, ['op', op, int(r.integers(0, 64)) & ~4 if op in ('lo14', 'hi15') else int(r.integers(0, 1 << 16)), ['v', old]]])
        for q in extra:
            body.insert(int(r.integers(0, len(body) + 1)), q)
        return body

    def program(self):
        if self.profile == 'kernel' or self.profile == 'replay' and self.chance(.35) or self.profile == 'branched' and self.small:
            return self.kernel()
        self.scalar = self.profile == 'call' and self.chance(.5)
        if self.profile not in BY_HAND:
            return self.stretch()
        out = self.cregs() + self.stretch()
        if self.chance(.4):
            # The registers change again. No variable from before is read after a call.
            self.live = min(self.live, 3)
            self.vars, self.maybe, self.unset, self.copies, self.value = [], set(), {}, set(), {}
            out += self.cregs() + self.stretch(40)
        return out + [['creg', 11, 0xbf800000]]

    def stretch(self, place=56):
        r = self.r
        one = self.type() if self.live == 8 and self.chance(.8 if self.profile == 'lreg' else .4) and not self.ints else None
        first = []
        for _ in range(self.live):
            n, t = self.name(), one if one in ('F', 'I', 'U') else self.type()
            if self.profile == 'lreg':
                self.vars.append((n, t))
                continue
            if self.nest == 0 and self.profile in CONDITIONS and self.chance(.3 if self.faulty else .06) and self.vars:
                first.append(['decl', n, t, None])
                self.maybe.add(n)
                self.unset[n] = self.nest
            else:
                first.append(['decl', n, t, self.load(t) if self.chance(.93) else self.const(t)])
                if first[-1][3][0] == 'c':
                    self.given(n, str(first[-1][3][1:]))
            self.vars.append((n, t))
        if self.profile == 'lreg':
            regs, rows = r.permutation(8), r.permutation(32)
            # SFPTRANSP can want values elsewhere only if there is a register to move them through. So some programs take a few values from fixed registers and load
            # the others, and mostly the few go to registers that held none of them.
            few = int(r.integers(2, 5)) if self.live == 8 and one in ('F', 'I', 'U') and self.chance(.4) else 0
            copy = self.live == 8 and not few and self.chance(.6)
            first = [['in', [[n, t, int(regs[k]), int(rows[k])] for k, (n, t) in enumerate(self.vars[:few or (7 if copy else 8)])]]]
            if copy:
                (n, t), same = self.vars[7], [v for v, k in self.vars[:7] if k == self.vars[7][1]]
                first.append(['decl', n, t, ['v', pick(r, same)] if same else self.load(t)])
            if few:
                first += [['decl', n, t, self.load(t)] for n, t in self.vars[few:]]
                to = r.permutation(8) if self.chance(.3) else np.concatenate([r.permutation(regs[few:]), regs[:few]])  # the register for each variable
                first.append(['transp', [self.vars[int(i)][0] for i in np.argsort(to)]])
            elif one in ('F', 'I', 'U') and self.chance(.9):
                # Changing places takes one free register. Eight different values have none, so they come in the order in which SFPTRANSP wants them.
                first.append(['transp', [self.vars[int(i)][0] for i in (r.permutation(8) if copy else np.argsort(regs))]])
            # Nothing can be worked out with eight values alive. So some of them end behind the groups.
            for _ in range(int(r.integers(1, 7)) if self.live == 8 else 0):
                n, t = self.vars.pop(int(r.integers(0, len(self.vars))))
                first.append(['st', lang.STORES[t][0], int(r.integers(32, 56)), ['v', n]])
        elif one in ('F', 'I', 'U') and self.profile not in OLD and not self.maybe and self.chance(.5):
            first = self.transposed(first)
        size = int(r.integers(2, 6)) if self.profile in CONDITIONS else int(r.integers(4, 14))
        short = self.profile == 'lreg' and self.chance(.25)  # only groups between the fixed registers
        body = [] if short else self.body(size)
        if self.profile in CONDITIONS and not short and not any(q[0] in ('if', 'block') for q in body):
            body.append(self.branch(2))
        if self.profile in PUSH and not any(map(has_push, body)):
            body += self.pushed()
        body = self.top(body) if not self.simple and self.profile not in PUSH else body
        if self.profile == 'call' and not any(q[0] == 'callee' for q in statements(body)):
            body += self.callee()
        if self.profile in ('raw', 'replay', 'chosen', 'branched') and not any(q[0] == 'run' for q in statements(body)) and self.room() > 1:
            body += self.by_hand()
        if not self.simple and place == 56 and self.chance(.12) and not any(q[0] == 'count' for q in statements(body)):
            # The shape of most kernels: a loop that moves on through Dst.
            times = int(r.integers(2, 5))
            body = [['for', self.name('i'), times, self.chance(.5), body + [['step', 1]]]]
        last = self.finish(place, [['st', lang.STORES[t][0] if t != 'F' or self.chance(.5) else 'F32', place + k, ['v', n]] for k, (n, t) in
                enumerate(self.vars[:self.live])])
        if self.profile == 'lreg':
            regs, order = r.permutation(8), r.permutation(len(last))
            last = [['out', [[self.vars[int(k)][0], int(regs[k]), place + int(k)] for k in order]]]
            if self.chance(.3):
                last[0] += [self.silent(8 - self.live), self.chance(.5)]
        return first + body + ([self.push('all')] if self.profile in PUSH else []) + last


def shifted(body, by):
    """The last stores after a loop that moved Dst's base: back to where they were."""
    for q in body:
        if q[0] == 'st' and isinstance(q[2], int) and q[2] >= 56:
            q[2] -= by
        if q[0] == 'out':
            for p in q[1]:
                p[2] -= by


def has_push(q):
    return q[0] == 'push' or any(has_push(p) for b in lang.bodies(q) for p in b)


def tests_again(q):
    """The shared values that C++ ifs inside statement q test."""
    return [q[1]] * (q[0] == 'when' and len(q) > 4) + [t for b in lang.bodies(q) for p in b for t in tests_again(p)]


def statements(body):
    for q in body:
        yield q
        for b in lang.bodies(q):
            yield from statements(b)


def moved(body):
    return sum(q[2] * sum(p[1] for p in q[4] if p[0] == 'step') for q in body if q[0] == 'for' and not any(p[0] == 'count' for p in q[4]))


UNTOUCHED = np.concatenate([np.zeros(1024, np.uint32), np.arange(1024, dtype=np.uint32) | 0xA5A50000]).astype(np.uint32).reshape(64, 32)  # dst_reg[32..63] in front of the program


def make(name):
    """The program with this name: (statements, input, Run of its meaning)."""
    profile, live, depth, seed = name.split('_')
    live, depth, seed = int(live[1:]), int(depth[1:]), int(seed, 16)
    if (profile in OLD) != bool(lang.OLD):
        raise SystemExit(f'gen.py: {name} needs lang.OLD to be {profile in OLD}, for its headers')
    best = None
    for attempt in range(200):
        r = np.random.default_rng([PROFILES.index(profile), live, depth, seed, attempt])
        x = inputs(r, kinds(r, profile))
        maker = Maker(r, profile, live, depth)
        maker.small = seed % 2 == 0  # by the name and not by a draw: draws that are no program are repeated, and the small runs nearly always are one
        body = maker.program()
        shifted(body, moved(body))
        try:
            got = lang.run(body, x, ir=profile in IR)
            if profile in ('raw', 'chosen', 'branched') and got.held and not lang.ends(body):
                # Registers that a sfpwritelreg wrote and that are held to the end of the function are looked at there. Without that nobody would see one that is lost
                # behind the last word that reads it.
                free = [i for i in range(63, 31, -1) if (got.dst[i] == UNTOUCHED[i]).all()]
                body = body + [['kept', [[r, i - got.base] for r, i in zip(sorted(got.held), free)]]]
                got = lang.run(body, x)
        except Bad:
            continue
        if got.reused and profile != 'fault':
            continue
        wrote = (got.dst != UNTOUCHED)[32:].any(1)
        if wrote.any() and got.ok[32:][wrote].mean() > .5:
            # A condition that is the same in all lanes tests no mask. Take the first program in which most conditions divide the lanes, or
            # the best of a few.
            share = got.split / max(got.asked, 1) if got.asked else 1
            if best is None or share > best[0]:
                best = share, body, x, got
            if share >= .75 or attempt >= 12:
                return best[1:]
    raise SystemExit(f'gen.py: {name} gives no program')


def write(folder, name, body, x, got, note='', llvm_ir=None, compiler=''):
    with open(f'{folder}/{name}.cc', 'w') as f:
        f.write(lang.cpp(body, f'{name}{note}, written by checks/v3/gen/gen.py'))
    np.asarray(x, '<u4').tofile(f'{folder}/{name}.in')
    with open(f'{folder}/{name}.undef', 'w') as f:
        f.writelines(f'{v} {lang.s.u(np.sum((~ok).astype(np.int64) << np.arange(32))):08x}\n' for v, ok in enumerate(got.ok) if not ok.all())
    if llvm_ir:
        with open(f'{folder}/{name}.ll', 'w') as f:
            f.write(ir.module(body, name, llvm_ir, compiler))
    with open(f'{folder}/{name}.json', 'w') as f:
        json.dump({'program': body, 'expect': [[int(w) for w in v] for v in got.dst]}, f)


def names(profile, n, seed, live, depth):
    """Endless: the names a batch draws, the same for the same arguments."""
    k = 0
    while n is None or k < n:
        h = hashlib.sha256(f'{profile} {seed} {k}'.encode()).digest()
        low, high = live
        yield f'{profile}_l{low + h[8] % (high - low + 1)}_d{depth}_{h[:6].hex()}'
        k += 1


def span(text):
    a = [int(x) for x in text.split('-')]
    return a[0], a[-1]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folder')
    ap.add_argument('--profile', choices=PROFILES, default='cond')
    ap.add_argument('--n', type=int, default=100)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--live', type=span, default=(1, 8))
    ap.add_argument('--depth', type=int, default=6)
    ap.add_argument('--name', nargs='+')
    a = ap.parse_args()
    os.makedirs(a.folder, exist_ok=True)
    for name in a.name or names(a.profile, a.n, a.seed, a.live, a.depth):
        write(a.folder, name, *make(name), llvm_ir=name.split('_')[0] if name.startswith('ir') else None)


if __name__ == '__main__':
    main()
