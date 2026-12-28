"""The programs of the generator: how they are held, printed as SFPI C++, and what they mean.

A program is plain lists, so that the shrinker can cut it and a file can hold it.
  expression  ['v', name]  ['c', type, word]  ['rt', type, word], the same but known only at run time  ['pr', k], config register vConstIntPrgm k
              ['ld', type, mode, index]  ['op', name, immediate or null, argument...]
  condition   ['cmp', relation, type, a, b]  ['and', c, d]  ['or', c, d]  ['not', c]  ['is', test, a]  ['any', a]
  statement   ['decl', name, type, expression or null]  ['set', name, expression]  ['st', mode, index, expression]
              ['if', [[condition, body]...], else body or null]  ['block', body]  ['narrow', condition]
              ['for', counter, times, hidden, body]  ['when', truth, body, else body]  ['step', n]
              ['swap', a, b]  ['minmax', a, b, lanes]  ['transp', eight names]  ['prgm', k, expression]
              ['push', lanes, way], an instruction that the program hands to the coprocessor itself: see PUSHED and WAYS
              ['creg', n, word], a call of a function that writes config register Ln (11 to 14) with instructions of its own. No vector variable
              lives across a call, so none declared before it may be read after it
              ['callee', statements], a call of a function that is not inlined and has these statements, none for a scalar one. They use no variable of the program,
              which live across the call
              ['in', [[name, type, register, row]...]], raw loads into L0 to L7, and then variables that take their values from there (sfpreadlreg)
              ['out', [[name, register, row]...]], each variable put into a register (sfpwritelreg) and stored from there by a raw instruction
              ['out', list, statements, ends], first all variables put into registers, then these statements, all quiet(), then the raw stores. ends: the function ends
              in front of the stores, and the function that called it has them. Only as the last statement of the program
              ['kept', [[register, row]...]], only as the last statement: the function ends, and the function that called it stores what the registers hold. Each is one
              that a sfpwritelreg wrote and that nothing has ended the promise for (Run.held)
              ['run', parts, [[name, type, register]...]], instructions that the program writes itself, with its values in L0 to L7, and at the end variables that
              take their values from there. A part is [statements, reserved in front, given, words, reserved behind]. The statements are the program's own code before
              the part. Reserved: register numbers, for l_reg[n].in_use(). Given: [register, name of a variable or a register to copy]. See WORDS and Run.hand
              ['count', way, n], Dst's counter moved by hand: way 'inc' adds n rows of dst_reg (it can only add), way 'set' makes it n
  for gen.OLD   ['num', type, word], a plain number on the right of a comparison: `a < 0.5f`, not `a < vFloat(0.5f)`
Types: F vFloat, I vInt, U vUInt, S vSMag. An index is a number, or [counter, offset].
'for' and 'when' are ordinary scalar control flow. A hidden count or truth is one the compiler cannot know. Its asm is volatile, or two equal ones become one and a branch goes away.
A 'when' with a fifth item, True, tests a value that others test too (MSK-068). Without it each has a value of its own.

run() is the meaning of a program, taken from SFPI's headers, the instruction documents and spec/masks.md, never from what a compiler
made of it. It gives the words in dst_reg[0..63] and which of them are defined. A lane is undefined when it depends on a value never
set in that lane. A condition on such a value makes the whole lane undefined until its v_endif.
Operations of group card use instruction modes that the simulator stops at; only the profile card makes them.
Leaves out: random rounding and 16-bit loads, whose results are not repeatable or depend on how Dst is laid out.
"""
import os, re, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + '/../../masks')
import sfpu as s



def in_dst(x):
    """The upper 16 bits of a 32-bit value as Dst holds them: sign, 7 bits of mantissa, exponent."""
    h = x >> 16
    return h & 0x8000 | (h & 0x7f) << 8 | h >> 7 & 0xff


def half_row(i):
    """The row of dst_reg whose upper half a 16-bit load of place i reads. Dst.md, Adj32: 8 rows of 16 bits hold the upper halves of 8 rows of 32, the next
    8 their lower halves. A place has 2 rows for each of odd and even columns, so 4 places are upper halves, and 4 are lower. The lower ones read as 0 here,
    because no 16-bit store has made them valid. No program uses them."""
    if i & 4:
        raise Bad('a 16-bit load of lower halves')
    return i & 3 | i >> 1 & ~3


CPP = {'F': 'vFloat', 'I': 'vInt', 'U': 'vUInt', 'S': 'vSMag'}
SGN = np.uint32(s.SIGN)


class Bad(Exception):
    """Not a valid program: it leaves Dst, reads a name out of scope, or never ends."""


class Op:
    def __init__(self, sig, cpp, fn, builtins, imm=None, temps=0, tied=None, ir=None, group='main'):
        self.args, self.ret = sig[:-1], sig[-1]
        self.cpp, self.fn, self.builtins, self.imm, self.temps, self.tied, self.ir, self.group = \
            cpp, fn, builtins.split(), imm, temps, tied, ir, group


def imm_shift(r):
    return int(r.integers(0, 32)) if r.random() < .8 else int(r.choice([0, 1, 16, 31]))


def lut_words(n, bits):
    return lambda r: [int(x) for x in r.integers(0, 1 << bits, n)]


def lut8(k, x):
    w = np.stack([s.full(k[2 * i] << 8 | k[2 * i + 1]) for i in range(3)] + [x])
    return s.lut(w, 4)


def lut16(k, x):
    w = np.stack([s.full(k[2 * i] << 16 | k[2 * i + 1]) for i in range(3)] + [x] + [x] * 4)
    return s.lutfp32(w, 14)


def lut32(k, x):
    return s.lutfp32(np.stack([s.full(w) for w in k[:3]] + [x] + [s.full(w) for w in k[3:]] + [x]), 4)


def lut6(k, x):
    w = [s.full(k[2 * i + 1] << 16 | k[2 * i]) for i in range(6)]  # in a pair of slopes or intercepts the first is the low half
    return s.lutfp32(np.stack(w[:3] + [x] + w[3:] + [x]), 6)


def smag_to_int(x):
    return np.where(x >> 31 == 1, 0 - (x & 0x7fffffff), x).astype(np.uint32)


def ones(c):
    return np.where(c, 0xffffffff, 0).astype(np.uint32)


NEAR, ZERO = 'RoundMode::Nearest', 'RoundMode::Zero'
# name: signature (arguments, result), C++, meaning (immediate first if there is one), builtins, and
#   imm: how to draw the immediate; temps: registers beyond the arguments and the result; tied: the argument the instruction overwrites
OPS = {
    'fadd': Op('FFF', '({0} + {1})', s.add, 'sfpadd', ir='fadd'),
    'fsub': Op('FFF', '({0} - {1})', lambda a, b: s.add(a, b ^ SGN), 'sfpadd sfpmov', ir='fsub'),
    'fmul': Op('FFF', '({0} * {1})', s.mul, 'sfpmul', ir='fmul'),
    'fneg': Op('FF', '(-{0})', lambda a: a ^ SGN, 'sfpmov', ir='fneg'),
    'fabs': Op('FF', 'abs({0})', lambda a: s.abs_(a, True), 'sfpabs'),
    'fmin': Op('FFF', 'min({0}, {1})', lambda a, b: np.where(s.swaps(b, a, True), b, a).astype(np.uint32), 'sfpswap sfpselect2', temps=1),
    'fmax': Op('FFF', 'max({0}, {1})', lambda a, b: np.where(s.swaps(b, a, True), a, b).astype(np.uint32), 'sfpswap sfpselect2', temps=1),
    'fsetsgn': Op('FF', 'setsgn({0}, {i})', lambda i, a: s.setsgn(a, s.full(i)), 'sfpsetsgn_i', imm=lambda r: int(r.integers(0, 2))),
    'fcopysgn': Op('FFF', 'copysgn({0}, {1})', lambda a, b: s.setsgn(a, b >> 31), 'sfpsetsgn_v', tied=1),
    'fsetexp': Op('FF', 'setexp({0}, {i})', lambda i, a: s.setexp(a, s.full(i)), 'sfpsetexp_i', imm=lambda r: int(r.integers(0, 256))),
    'fsetexpv': Op('FIF', 'setexp({0}, {1})', s.setexp, 'sfpsetexp_v', tied=1),
    'fcopyexp': Op('FFF', 'copyexp({0}, {1})', lambda a, b: s.setexp(a, b >> 23), 'sfpsetexp_v', tied=1),
    'faddexp': Op('FF', 'addexp({0}, {i})', lambda i, a: s.divp2(a, i, True), 'sfpdivp2', imm=lambda r: int(r.integers(-20, 21))),
    'fsetman': Op('FUF', 'setman({0}, {1})', s.setman, 'sfpsetman_v', tied=1),
    'fcopyman': Op('FFF', 'copyman({0}, {1})', s.setman, 'sfpsetman_v', tied=1),
    'fexp': Op('FI', 'exexp({0})', lambda a: s.exexp(a, False), 'sfpexexp'),
    'fexpb': Op('FI', 'exexp({0}, ExponentMode::Biased)', lambda a: s.exexp(a, True), 'sfpexexp'),
    'fman': Op('FU', 'as<vUInt>(exman({0}))', lambda a: s.exman(a, False), 'sfpexman'),
    'fmanh': Op('FU', 'as<vUInt>(exman({0}, MantissaMode::WithUnitBit))', lambda a: s.exman(a, True), 'sfpexman'),
    'fsgn': Op('FU', 'exsgn({0})', lambda a: a >> 31, 'sfpshft_i'),
    'recip': Op('FF', 'approx_recip({0})', lambda a: s.arecip(a, a, 0), 'sfparecip', group='rare'),
    'exp': Op('FF', 'approx_exp({0})', lambda a: s.arecip(a, a, 2), 'sfparecip', group='card'),
    'to16a': Op('FF', f'as<vFloat>(convert<vFloat16a>({{0}}, {NEAR}))', lambda a: s.stochrnd(a, 0, 0), 'sfpstochrnd', group='card'),
    'to16az': Op('FF', f'as<vFloat>(convert<vFloat16a>({{0}}, {ZERO}))', lambda a: s.stochrnd(a, 0, 2), 'sfpstochrnd', group='card'),
    'to16b': Op('FF', f'as<vFloat>(convert<vFloat16b>({{0}}, {NEAR}))', lambda a: s.stochrnd(a, 1, 0), 'sfpstochrnd'),
    'tou8': Op('FU', f'as<vUInt>(convert<vUInt8>({{0}}, {NEAR}))', lambda a: s.stochrnd(a, 2, 0), 'sfpstochrnd'),
    'tos8': Op('FS', f'as<vSMag>(convert<vSMag8>({{0}}, {NEAR}))', lambda a: s.stochrnd(a, 3, 0), 'sfpstochrnd'),
    'tou16': Op('FU', f'as<vUInt>(convert<vUInt16>({{0}}, {NEAR}))', lambda a: s.stochrnd(a, 6, 0), 'sfpstochrnd'),
    'tos16': Op('FS', f'as<vSMag>(convert<vSMag16>({{0}}, {NEAR}))', lambda a: s.stochrnd(a, 7, 0), 'sfpstochrnd'),
    'tos16z': Op('FS', f'as<vSMag>(convert<vSMag16>({{0}}, {ZERO}))', lambda a: s.stochrnd(a, 7, 2), 'sfpstochrnd'),
    'lut8': Op('FF', 'lut({0}, vLut8si(uint8_t({i0}), uint8_t({i1})), vLut8si(uint8_t({i2}), uint8_t({i3})), vLut8si(uint8_t({i4}), uint8_t({i5})))', lut8, 'sfplut', imm=lut_words(6, 8),
               temps=4, group='rare', ir='lut'),
    'lut16': Op('FF', 'lut({0}, vLut16si(uint16_t({i0}), uint16_t({i1})), vLut16si(uint16_t({i2}), uint16_t({i3})), vLut16si(uint16_t({i4}), uint16_t({i5})))', lut16, 'sfplutfp32_3r',
                imm=lut_words(6, 16), temps=4, group='card'),
    'lut32': Op('FF', 'lut({0}, ' + ', '.join(f'vLut32si(as<vFloat>(vUInt({{i{k}}}u)), as<vFloat>(vUInt({{i{k + 3}}}u)))' for k in range(3)) + ')', lut32, 'sfplutfp32_6r',
                imm=lambda r: [int(w) for w in r.normal(0, 2, 6).astype(np.float32).view(np.uint32)], temps=6, group='card', ir='lut'),
    'lut6': Op('FF', 'lut<LutMode::Fp16x6_HWM3>({0}, ' + ', '.join(f'vLut16{t}(uint16_t({{i{k}}}), uint16_t({{i{k + 1}}}))' for j in (0, 2, 4) for t, k in (('ss', j), ('ii', j + 6))) + ')',
               lut6, 'sfplutfp32_6r', imm=lut_words(12, 16), temps=6, group='rare', ir='lut'),
    'iadd': Op('III', '({0} + {1})', lambda a, b: a + b, 'sfpiadd_v', tied=1, ir='add'),
    'isub': Op('III', '({0} - {1})', lambda a, b: a - b, 'sfpiadd_v', tied=1, ir='sub'),
    'ineg': Op('II', '(-{0})', lambda a: 0 - a, 'sfpiadd_v', ir='neg'),
    'iand': Op('III', '({0} & {1})', lambda a, b: a & b, 'sfpand', ir='and'),
    'ior': Op('III', '({0} | {1})', lambda a, b: a | b, 'sfpor', ir='or'),
    'ixor': Op('III', '({0} ^ {1})', lambda a, b: a ^ b, 'sfpxor', tied=1, ir='xor'),
    'inot': Op('II', '(~{0})', lambda a: ~a, 'sfpnot', ir='not'),
    'ishl': Op('II', '({0} << {i}u)', lambda i, a: a << np.uint32(i), 'sfpshft_i', imm=imm_shift, ir='shl'),
    'ishr': Op('II', '({0} >> {i}u)', lambda i, a: (a.view(np.int32) >> i).view(np.uint32), 'sfpshft_i', imm=imm_shift, ir='ashr'),
    'ishft': Op('III', 'shft({0}, {1})', lambda a, b: s.shift(a, b, True), 'sfpshft_v', tied=0),
    'iabs': Op('IU', 'as<vUInt>(abs({0}))', lambda a: s.abs_(a, False), 'sfpabs', ir='abs'),
    'ilz': Op('IU', 'as<vUInt>(lz({0}))', s.lz, 'sfplz', ir='ctlz'),
    'i2s': Op('IS', 'convert<vSMag>({0})', lambda a: s.cast(a, 3), 'sfpcast'),
    'i2f': Op('IF', f'convert<vFloat>({{0}}, {NEAR})', lambda a: s.cast(s.cast(a, 3), 0), 'sfpcast'),
    'i2fir': Op('IF', f'convert<vFloat>({{0}}, {NEAR})', lambda a: s.cast(s.cast(a, 3), 0), 'sfpcast', ir='sitofp', group='ir'),
    'desc8': Op('II', f'int32_to_int8({{0}}, {{i}}u, {NEAR})', lambda i, a: s.stochrnd(a, 5, 0, s.full(i)), 'sfpstochrnd_descale_i',
                imm=lambda r: int(r.integers(0, 32)), group='card'),
    'desc8v': Op('IUI', f'int32_to_int8({{0}}, {{1}}, {NEAR})', lambda a, b: s.stochrnd(a, 5, 0, b), 'sfpstochrnd_descale_v', group='card'),
    'uadd': Op('UUU', '({0} + {1})', lambda a, b: a + b, 'sfpiadd_v', tied=1, ir='add'),
    'usub': Op('UUU', '({0} - {1})', lambda a, b: a - b, 'sfpiadd_v', tied=1, ir='sub'),
    'uand': Op('UUU', '({0} & {1})', lambda a, b: a & b, 'sfpand', ir='and'),
    'uor': Op('UUU', '({0} | {1})', lambda a, b: a | b, 'sfpor', ir='or'),
    'uxor': Op('UUU', '({0} ^ {1})', lambda a, b: a ^ b, 'sfpxor', tied=1, ir='xor'),
    'unot': Op('UU', '(~{0})', lambda a: ~a, 'sfpnot', ir='not'),
    'ushl': Op('UU', '({0} << {i}u)', lambda i, a: a << np.uint32(i), 'sfpshft_i', imm=imm_shift, ir='shl'),
    'ushr': Op('UU', '({0} >> {i}u)', lambda i, a: a >> np.uint32(i), 'sfpshft_i', imm=imm_shift, ir='lshr'),
    'ushft': Op('UIU', 'shft({0}, {1})', lambda a, b: s.shift(a, b, False), 'sfpshft_v', tied=0),
    'ulz': Op('UU', 'as<vUInt>(lz({0}))', s.lz, 'sfplz', ir='ctlz'),
    'umullo': Op('UUU', 'as<vUInt>(fractional_mul({0}, {1}))', lambda a, b: s.mul24(a, b, False), 'sfpmul24'),
    'umulhi': Op('UUU', 'as<vUInt>(fractional_mul({0}, {1}, FractionalHalf::High))', lambda a, b: s.mul24(a, b, True), 'sfpmul24'),
    'mlt': Op('FFU', 'mask({0} < {1})', lambda a, b: ones(s.smaller(a, b)), 'sfpgt', tied=0, group='card'),
    'mge': Op('FFU', 'mask({0} >= {1})', lambda a, b: ones(~s.smaller(a, b)), 'sfple', tied=0, group='card'),
    'meq': Op('FFU', 'mask({0} == {1})', lambda a, b: ones(a == b), 'sfple sfpand', temps=1, group='card'),
    'mne': Op('FFU', 'mask({0} != {1})', lambda a, b: ones(a != b), 'sfpgt sfpor', temps=1, group='card'),
    's2i': Op('SI', 'convert<vInt>({0})', smag_to_int, 'sfpsetsgn_i sfpiadd_v sfpxcmp', temps=1),
    's2f': Op('SF', f'convert<vFloat>({{0}}, {NEAR})', lambda a: s.cast(a, 0), 'sfpcast'),
    'smin': Op('SSS', 'min({0}, {1})', lambda a, b: np.where(s.swaps(b, a, True), b, a).astype(np.uint32), 'sfpswap sfpselect2', temps=1),
    'smax': Op('SSS', 'max({0}, {1})', lambda a, b: np.where(s.swaps(b, a, True), a, b).astype(np.uint32), 'sfpswap sfpselect2', temps=1),
    'ssetsgn': Op('SS', 'setsgn({0}, {i})', lambda i, a: s.setsgn(a, s.full(i)), 'sfpsetsgn_i', imm=lambda r: int(r.integers(0, 2))),
}
for a_ in CPP:
    for b_ in CPP:
        if a_ != b_:
            OPS[f'as{a_}{b_}'] = Op(a_ + b_, f'as<{CPP[b_]}>({{0}})', lambda a: a, '', ir='bitcast', group='as')
# Lanes shift by one place inside each row of eight. Only used with all lanes on.
OPS['ror1'] = Op('II', 'vInt(subvec_shflror1({0}))', lambda a: np.roll(a.reshape(4, 8), 1, 1).reshape(32), 'sfpshft2_subvec_shfl1', group='cross')
OPS['shr1'] = Op('II', 'vInt(subvec_shflshr1({0}))', lambda a: np.where(np.arange(32) % 8, np.roll(a, 1), 0).astype(np.uint32),
                 'sfpshft2_subvec_shfl1', group='cross')
LOAD = 'vInt(__builtin_rvtt_sfpload{}_lv(ckernel::instrn_buffer, vInt({{0}}).get(), {{i}}, 0, 0, {}))'
# One half of a register is written and the other kept, in the lanes that are on. So the old value counts with all lanes on too. For the first two i is a place in
# dst_reg, and x the 32 bits of half_row(i): they read 16 bits of Dst, where the upper half lies with the exponent below the mantissa (instruction document of SFPLOAD).
OPS |= {'lo14': Op('II', LOAD.format('', '14, 7'), lambda i, a, x: a & 0xffff0000 | in_dst(x), 'sfpload_lv', group='half'),
        'hi15': Op('II', LOAD.format('', '15, 7'), lambda i, a, x: a & 0xffff | in_dst(x) << 16, 'sfpload_lv', group='half'),
        'hi8': Op('II', LOAD.format('i', '8'), lambda i, a: a & 0xffff | s.full(i << 16), 'sfploadi_lv', group='half'),
        'lo10': Op('II', LOAD.format('i', '10'), lambda i, a: a & 0xffff0000 | s.full(i), 'sfploadi_lv', group='half')}
CROSS = {'ror1': lambda d: np.roll(d.reshape(4, 8), 1, 1).reshape(32), 'shr1': lambda d: np.where(np.arange(32) % 8, np.roll(d, 1), True)}

RELATIONS = {'lt': '<', 'ge': '>=', 'eq': '==', 'ne': '!=', 'gt': '>', 'le': '<='}
TESTS = {'nan': 'is_nan', 'inf': 'is_inf', 'finite': 'is_finite', 'zero': 'is_zero', 'pos': 'is_pos', 'neg': 'is_neg',
         'normal': 'is_normal', 'subnormal': 'is_subnormal'}
LOADS = {'F': ('Default', 'F32'), 'I': ('I32', 'SM32'), 'U': ('U32',), 'S': ('SM32', 'I32')}
STORES = {'F': ('Default', 'F32'), 'I': ('I32', 'SM32'), 'U': ('U32', 'LO16', 'HI16'), 'S': ('SM32', 'I32')}


OLD = None  # '7.67.0' or '7.76.0': the program is built with these headers, for the profiles gen.OLD. old.compilers() sets it


def compare(rel, t, a, b):
    if OLD == '7.67.0':
        # Every comparison subtracts and tests the result: floats by a + b * -1, whose sum of zeros is +0 and whose NaN is positive, integers with overflow.
        d = a - b  # for floats a is the sum already, and b is 0: see Run.cond
        less, zero = d >> 31 == 1, d == 0
        return {'lt': less, 'ge': ~less, 'eq': zero, 'ne': ~zero, 'gt': ~less & ~zero, 'le': less | zero}[rel]
    return compared_new(rel, t, a, b)


def compared_new(rel, t, a, b):
    """Integers: the sign of the wrapped difference, as sfpi::nearby says SFPI's comparisons do. Floats and sign-magnitude: the order
    -NaN < -inf < -0 < +0 < inf < NaN, so that equal means equal bits."""
    if rel in ('eq', 'ne'):
        return (a == b) == (rel == 'eq')
    if rel in ('gt', 'le'):
        a, b, rel = b, a, 'lt' if rel == 'gt' else 'ge'
    if t in 'FS':
        r = s.smaller(a, b)
    else:
        r = (a - b) >> 31 == 1
    return r == (rel == 'lt')


def test(name, a):
    e, m = a >> 23 & 255, a & 0x7fffff
    return {'nan': (e == 255) & (m != 0), 'inf': (e == 255) & (m == 0), 'finite': e != 255, 'zero': a << np.uint32(1) == 0,
            'pos': a >> 31 == 0, 'neg': a >> 31 == 1, 'normal': (e != 255) & (e != 0), 'subnormal': (e == 0) & (m != 0)}[name]


def fence(c, negate=False):
    """Walks a condition as GCC does (MSK-030 to MSK-033). Returns whether the node is complemented, and whether a complemented part
    stands on the right of an AND or OR, which GCC 7.94.0 cannot compile (MSK-063)."""
    k = c[0]
    if k == 'not':
        return fence(c[1], not negate)
    if k in ('and', 'or'):
        flips = (k == 'or') != negate
        (left, a), (right, b) = (fence(x, negate != flips) for x in c[1:])
        return flips or left, a or b or right
    return k == 'is' and c[1] in ('nan', 'inf', 'normal', 'subnormal') and negate, False  # these four are an AND of two compares


def flips(c, negate=False):
    """With the old headers: whether a `<=` is in the condition, after `!` has been worked in. It ends in an SFPCOMPC. In a v_and GCC then turns lanes on that were off (MSK-034)."""
    if c[0] == 'not':
        return flips(c[1], not negate)
    return flips(c[1], negate) or flips(c[2], negate) if c[0] in ('and', 'or') else c[0] == 'cmp' and c[1] == ('gt' if negate else 'le')


def operations(e):
    """The operations and loads in an expression that become an instruction of their own. The signs and products that merge do not count."""
    if e[0] == 'ld':
        return 1
    return 0 if e[0] != 'op' else (OPS[e[1]].group != 'as' and e[1] not in ('fneg', 'fmul')) + sum(map(operations, e[3:]))


def operands(c):
    """The expressions of a condition."""
    return [x for d in c[1:] for x in operands(d)] if c[0] in ('and', 'or', 'not') else c[3:] if c[0] == 'cmp' else [c[-1]]


def branches(e):
    """Whether reading this expression runs a v_if of its own, which cannot stand inside a condition: vInt from sign-magnitude."""
    if e[0] == 'ld':
        return e[1] == 'I' and e[2] == 'SM32'
    return e[0] == 'op' and (e[1] == 's2i' or any(map(branches, e[3:])))


# Printing

def lit(t, w):
    if t == 'F':
        f = float(np.array([w], np.uint32).view(np.float32)[0])
        if f != f or f in (float('inf'), float('-inf')) or not w >> 23 & 255 and w & 0x7fffffff:
            return f'as<vFloat>(vUInt({w:#x}u))'
        return f'vFloat({f.hex()}f)' if w & 0x7fffffff else f'vFloat({"-" if w >> 31 else ""}0.0f)'
    if t == 'I':
        return f'vInt({w - (1 << 32) if w >> 31 and w != s.SIGN else w})' if w != s.SIGN else 'vInt(0x80000000u)'
    if t == 'U':
        return f'vUInt({w:#x}u)'
    return f'vSMag({w:#x}u)'


def at(i):
    return f'dst_reg[{i}]' if isinstance(i, int) else f'dst_reg[{i[0]} + {i[1]}]'


def layout(m):
    return '' if m == 'Default' else f'.mode<DataLayout::{m}>()'


def cpp_expr(e):
    k = e[0]
    if k == 'v':
        return e[1]
    if k == 'c':
        return lit(e[1], e[2])
    if k == 'num':
        f = np.array([e[2]], np.uint32).view(np.float32 if e[1] == 'F' else np.int32)[0]
        return f'{float(f).hex()}f' if e[1] == 'F' else f'{e[2]}u' if e[1] == 'U' else str(f) if e[2] != s.SIGN else '(-2147483647 - 1)'
    if k == 'pr':
        return f'vInt(vConstIntPrgm{e[1]})'
    if k == 'rt':
        return f'vInt(hidden({e[2]:#x}))' if e[1] == 'I' else f'as<vFloat>(vInt(hidden({e[2]:#x})))'
    if k == 'ld':
        return f'{CPP[e[1]]}({at(e[3])}{layout(e[2])})'
    i = e[2]
    if OLD and e[1] in ('lut8', 'lut6'):
        w = [f'vUInt({i[2 * k] << 8 | i[2 * k + 1]:#x}u)' for k in range(3)] if e[1] == 'lut8' else [f'vUInt({i[2 * k + 1] << 16 | i[2 * k]:#x}u)' for k in range(6)]
        return f'{"lut" if e[1] == "lut8" else "lut2"}({cpp_expr(e[3])}, {", ".join(w)})'
    if e[1] in ('lo14', 'hi15'):
        i = 2 * i  # the address
    names = {f'i{n}': v for n, v in enumerate(i)} if isinstance(i, list) else {'i': i}
    return OPS[e[1]].cpp.format(*map(cpp_expr, e[3:]), **names)


def cpp_cond(c):
    k = c[0]
    if k == 'cmp':
        return f'{cpp_expr(c[3])} {RELATIONS[c[1]]} {cpp_expr(c[4])}'
    if k in ('and', 'or'):
        return f'({cpp_cond(c[1])}) {"&&" if k == "and" else "||"} ({cpp_cond(c[2])})'
    if k == 'not':
        return f'!vBool({cpp_cond(c[1])})'
    return f'{TESTS[c[1]]}({cpp_expr(c[2])})' if k == 'is' else f'vBool({cpp_expr(c[1])})' if c[1][0] != 'pr' else \
        f'vBool(vInt{{vConstIntPrgm{c[1][1]}}})'  # with vInt(name), in any number of brackets, `(vBool(...)) && (...)` can be a cast to a function type for both compilers


# Instructions that a program hands to the coprocessor itself: the word, and the lanes that it leaves on of those that were. L15 has twice the
# number of the lane, so SFPSETCC L15 == 0 keeps lane 0, and L15 != 0 the others. SFPENCC 3, 10 turns on, also inside a condition, every lane that ROW_MASK does not
# hold off, and no program here writes that (SFPCONFIG 15). If the generator ever pushes that write, Run.on has to become flags and ROW_MASK apart.
PUSHED = {'first': (0x7b000f06, np.arange(32) == 0), 'rest': (0x7b000f02, np.arange(32) != 0), 'all': (0x8a00300a, np.ones(32, bool))}
WAYS = ('store', 'word', 'ttinsn')  # a store of a constant, a store of a word that is only known at run time, sfpi's builtin


# The instructions that a program writes itself in a 'run': [name, register that it writes or null, registers that it reads, number]. A number is a constant, a row of
# dst_reg, a shift or a test. Of these only SFPIADD reads a register that the chip does not wait for (its VD, HAZ-008), so an SFPNOP stands in front of it, and one stands
# behind a sum or product that ends a part. L9 is 0 and L10 is 1.0.
def signed(i):
    return i - 0x10000 if i >> 15 else i


WORDS = {'loadi': ('TTI_SFPLOADI({d}, 2, {i});', lambda i: s.full(i)),
         'loadis': ('TTI_SFPLOADI({d}, 4, {i});', lambda i: s.full(signed(i) & 0xffffffff)),
         'loadib': ('TTI_SFPLOADI({d}, 0, {i});', lambda i: s.full(i << 16)),
         'mov': ('TTI_SFPMOV(0, {a}, {d}, 0);', lambda i, a: a.copy()),
         'not': ('TTI_SFPNOT(0, {a}, {d}, 0);', lambda i, a: ~a),
         'and': ('TTI_SFPAND(0, {b}, {d}, 0);', lambda i, a, b: a & b),          # these three and add and sub read register d too: a is d
         'or': ('TTI_SFPOR(0, {b}, {d}, 0);', lambda i, a, b: a | b),
         'xor': ('TTI_SFPXOR(0, {b}, {d}, 0);', lambda i, a, b: a ^ b),
         'add': ('TTI_SFPNOP; TTI_SFPIADD(0, {b}, {d}, 4);', lambda i, a, b: a + b),
         'sub': ('TTI_SFPNOP; TTI_SFPIADD(0, {b}, {d}, 6);', lambda i, a, b: b - a),
         'shift': ('TTI_SFPSHFT({i} & 0xfff, {a}, {d}, 5);', lambda i, a: s.shift(a, s.full(i & 0xffffffff), False)),
         'mad': ('TTI_SFPMAD({a}, {b}, {c}, {d}, 0);', lambda i, a, b, c: s.mad(a, b, c)),
         'mul': ('TTI_SFPMUL({a}, {b}, 9, {d}, 0);', lambda i, a, b: s.mad(a, b, s.full(0))),
         'sum': ('TTI_SFPADD(10, {a}, {b}, {d}, 0);', lambda i, a, b: s.mad(s.full(s.ONE), a, b))}
TIED = ('and', 'or', 'xor', 'add', 'sub')
LATE = ('mad', 'mul', 'sum')
CC = {0: lambda x: x >> 31 == 1, 2: lambda x: x != 0, 4: lambda x: x >> 31 == 0, 6: lambda x: x == 0}  # SFPSETCC's modes


# Words that hold others, which are always their last item: ['for', counter, times, hidden, words], ['when', truth, words], ['record', slot, runs, way, words] and
# ['play', slot, way, words]. A recording takes the next words into the replay buffer, from this slot on, and runs them too if `runs`. Playing repeats what the buffer has, which
# must be these words. way: 'lltt', sfpi's functions; 'word', TTI_REPLAY; 'buffer', TT_REPLAY, which stores the word
# into the instruction buffer. ['mop', outer, inner, way, words]: a MOP, whose template is programmed directly in front, runs its one or two words inner times in each of
# outer rounds. way as above, with ckernel_template::run() for 'lltt'.
# ['choose', name, truth, [word, word]] is one word that a condition chooses at run time: TTI_X(c ? A : B). Words of one part with the same name test the same variable.
# ['text', words]: the same words as one piece of assembly text. ['call', words]: a function that is not inlined runs them. No variable lives across that.
# ['either', name, truth, [word, word]] is the same choice as an if/else in the source, for both compilers. The word that does not run is often ['nop', null, [], null].
NESTED = ('for', 'when', 'record', 'play', 'choose', 'mop', 'text', 'call', 'either')
IN_MOP = ('mov', 'not', 'and', 'or', 'xor', 'load', 'loadi', 'store', 'shift')  # words that need no wait behind them


def chosen(a, b, name):
    """The text of two words of one kind as a single one, with a condition at each argument in which they differ."""
    front, a = a.rsplit('TTI_', 1)
    b = b.rsplit('TTI_', 1)[1]
    (kind, x), (other, y) = (t[:-2].split('(', 1) for t in (a, b))
    x, y = x.split(', '), y.split(', ')
    if kind != other or len(x) != len(y):
        raise Bad('chooses between two kinds of words')
    return f'{front}TTI_{kind}(' + ', '.join(p if p == q else f'({name} ? {p} : {q})' for p, q in zip(x, y)) + ');'


def count(words):
    """How many instructions the source has for these words."""
    out = []
    cpp_words(words, '', out, [0])
    return sum(l.count('TTI_') for l in out)


MACRO = {'word': 'TTI', 'buffer': 'TT'}
# An instruction as assembly text, from the arguments of its macro
TEXT = {'SFPLOAD': 'sfpload L{0}, {3}, {1}, {2}', 'SFPLOADI': 'sfploadi L{0}, {2}, {1}', 'SFPSTORE': 'sfpstore L{0}, {3}, {1}, {2}', 'SFPMOV': 'sfpmov L{2}, L{1}, {3}',
        'SFPNOT': 'sfpnot L{2}, L{1}', 'SFPAND': 'sfpand L{2}, L{0}, L{1}, {3}', 'SFPOR': 'sfpor L{2}, L{0}, L{1}, {3}', 'SFPXOR': 'sfpxor L{2}, L{1}', 'SFPSHFT': 'sfpshft L{2}, L{1}, {0}, {3}',
        'SFPIADD': 'sfpiadd L{2}, L{1}, {0}, {3}', 'SFPMAD': 'sfpmad L{3}, L{0}, L{1}, L{2}, {4}', 'SFPMUL': 'sfpmul L{3}, L{0}, L{1}, {4}', 'SFPADD': 'sfpadd L{3}, L{1}, L{2}, {4}',
        'SFPSETCC': 'sfpsetcc L{1}, {0}, {3}', 'SFPENCC': 'sfpencc {0}, {3}', 'SFPNOP': 'sfpnop'}


def as_text(lines):
    """Lines of TTI_ macros as assembly text."""
    return [TEXT[name].format(*args.replace(' & 0xfff', '').split(', ')) for line in lines for name, args in re.findall(r'TTI_(\w+)(?:\((.*?)\))?;', line)]


def cpp_words(words, pad, out, n):
    tested = set()
    for w in words:
        k = w[0]
        if k == 'record':
            size = count(w[4])
            out.append(f'{pad}lltt::record<lltt::{"Exec" if w[2] else "NoExec"}>({w[1]}, {size});' if w[3] == 'lltt' else f'{pad}{MACRO[w[3]]}_REPLAY({w[1]}, {size}, {int(w[2])}, 1);')
            cpp_words(w[4], pad, out, n)
        elif k == 'play':
            size = count(w[3])
            out.append(f'{pad}lltt::replay({w[1]}, {size});' if w[2] == 'lltt' else f'{pad}{MACRO[w[2]]}_REPLAY({w[1]}, {size}, 0, 0);')
        elif k == 'for':
            times = str(w[2])
            if w[3]:
                n[0] += 1
                times = f'n{n[0]}'
                out.append(f'{pad}int {times} = {w[2]}; asm volatile("" : "+r"({times}));')
            out.append(f'{pad}for (int {w[1]} = 0; {w[1]} < {times}; {w[1]}++) {{')
            cpp_words(w[4], pad + '  ', out, n)
            out.append(pad + '}')
        elif k == 'when':
            n[0] += 1
            out.append(f'{pad}int n{n[0]} = {int(w[1])}; asm volatile("" : "+r"(n{n[0]}));')
            out.append(f'{pad}if (n{n[0]}) {{')
            cpp_words(w[2], pad + '  ', out, n)
            out.append(pad + '}')
        elif k == 'text':
            text = []
            cpp_words(w[1], '', text, n)
            out.append(pad + 'asm volatile("' + '\\n\\t'.join(as_text(text)) + '");')
        elif k == 'call':
            text = []
            cpp_words(w[1], '  ', text, n)
            n[0] += 1
            n += [f'__attribute__((noinline)) static void raw{n[0]}() {{', *text, '}']  # cpp() puts them in front of the program
            out.append(f'{pad}raw{n[0]}();')
        elif k == 'mop':
            text = []
            cpp_words(w[4], '', text, n)
            ops = ', '.join(re.sub('^TTI_', 'TT_OP_', x)[:-1] for x in text)
            out += [f'{pad}{{', f'{pad}  ckernel::ckernel_template mop({w[1]}, {w[2]}, {ops});', f'{pad}  mop.program();',
                    f'{pad}  ' + ('mop.run();' if w[3] == 'lltt' else f'{MACRO[w[3]]}_MOP(1, 0, 0);'), pad + '}']
        elif k == 'either':
            both = [[], []]
            for one, t in zip(w[3], both):
                cpp_words([one], '', t, n)
            if w[1] not in tested:
                out.append(f'{pad}int {w[1]} = {int(w[2])}; asm volatile("" : "+r"({w[1]}));')
                tested.add(w[1])
            out.append(f'{pad}if ({w[1]}) {{ {" ".join(both[0])} }} else {{ {" ".join(both[1])} }}')
        elif k == 'choose':
            both = [[], []]
            for one, t in zip(w[3], both):
                cpp_words([one, ['all', None, [], None]], '', t, n)  # with a word behind it, so that no SFPNOP is added
            if w[1] not in tested:
                out.append(f'{pad}int {w[1]} = {int(w[2])}; asm volatile("" : "+r"({w[1]}));')
                tested.add(w[1])
            # GCC builds a choice only if one of its passes happens to copy the word. It gets the same program with a branch.
            out += ['#ifdef __clang__', pad + chosen(both[0][0], both[1][0], w[1]), '#else', f'{pad}if ({w[1]}) {{ {both[0][0]} }} else {{ {both[1][0]} }}', '#endif']
        else:
            text = {'load': 'TTI_SFPLOAD({d}, 4, 7, {row});', 'store': 'TTI_SFPSTORE({a}, 4, 7, {row});', 'cc': 'TTI_SFPSETCC(0, {a}, 0, {i});',
                    'all': 'TTI_SFPENCC(0, 0, 0, 0);', 'nop': 'TTI_SFPNOP;'}.get(k) or WORDS[k][0]
            out.append(pad + text.format(d=w[1], i=w[3], row=2 * (w[3] or 0), **dict(zip('abc', w[2]))))
    if words and (words[-1][3][0] if words[-1][0] == 'choose' else words[-1])[0] in LATE:
        out.append(pad + 'TTI_SFPNOP;')


def written(words):
    """The registers of L0 to L7 that these words write."""
    return set().union(*((set() if w[0] == 'record' and not w[2] else written(w[-1])) if w[0] in NESTED else {w[1]} - {None} for w in words))


def used(words):
    """The registers of L0 to L7 that these words read."""
    return set().union(*((set() if w[0] == 'record' and not w[2] else used(w[-1])) if w[0] in NESTED else {r for r in w[2] if r < 8} for w in words))


def loose(parts, takes):
    """[(part, register)]: raw code that writes a register of L0 to L7 without a reservation. One is a sfpwritelreg in front of it in the same run, or a sfpreadlreg in
    the run. That holds the register over all words behind it up to the end of the run, and over those in front of it back to the last sfpwritelreg. Behind operations of the program a sfpreadlreg reaches back to the last raw
    code, whatever that writes, if no sfpwritelreg stands between, and there over its whole run. takes:
    only those whose variable is used."""
    events, run = [], 0  # (what, register, part, run)
    for k, (between, front, given, words, behind) in enumerate(parts):
        run += bool(between)
        events += [(what, r, k, run) for r in front for what in ('read', 'give')]
        for r, v in given:
            events += [('read', v, k, run)] * (not isinstance(v, str)) + [('give', r, k, run)]
        events += [('raw', r, k, run) for r in sorted(written(words))] + [('raw', None, k, run)] * bool(words)
        events += [(what, r, k, run) for r in behind for what in ('read', 'give')]
    events += [('read', r, len(parts) - 1, run) for *_, r in takes]
    out, given = [], set()  # given: also those that were read
    for i, (what, n, part, run) in enumerate(events):
        if what in ('give', 'read'):
            given.add((run, n))
        elif what == 'raw' and n is not None and (run, n) not in given:
            j = next((j for j in range(i, len(events)) if events[j][1] == n and events[j][0] != 'raw'), None)
            if j is None or events[j][0] == 'give' or any(e[0] == 'raw' and e[3] > run for e in events[i:j]):
                out.append((part, n))
    return out


def quiet(q, types):
    """Has no operation in this statement a vector as its result? Then what sfpwritelreg put into a register stays there (interfaces.md, section 8, point 1): plain stores,
    comparisons, what changes the mask, Dst's counter, and a write of L12 to L14, each with variables or constants."""
    k = q[0]
    if k == 'st':
        return q[3][0] in ('v', 'c') and (types[q[3][1]] if q[3][0] == 'v' else q[3][1], q[1]) not in (('I', 'SM32'), ('S', 'I32'))  # these two are converted first
    if k == 'if':
        def plain(c):
            return all(map(plain, c[1:])) if c[0] in ('and', 'or') else c[0] == 'cmp' and {c[3][0], c[4][0]} <= {'v', 'c', 'num'}
        return all(plain(c) for c, _ in q[1]) and all(quiet(p, types) for b in bodies(q) for p in b)
    if k == 'when':
        return all(quiet(p, types) for b in bodies(q) for p in b)
    return k in ('step', 'count') or k == 'prgm' and q[2][0] in ('c', 'v')


def held(parts, types):
    """The registers that a sfpwritelreg behind the last operation with a vector as its result wrote, and no word since."""
    out = set()
    for between, front, given, words, behind in parts:
        out = out if all(quiet(q, types) for q in between) else set()
        out = (out | {*front} | {r for r, _ in given}) - written(words) | {*behind}
    return out


def ends(body):
    """Does the program look at registers behind the end of its function?"""
    return bool(body) and (body[-1][0] == 'kept' or body[-1][0] == 'out' and len(body[-1]) > 2 and body[-1][3])


def stored(name, body):
    """Is the variable stored as it is? Then no compiler can drop what made it."""
    return any(q[0] == 'st' and q[3] == ['v', name] for q in body)


def cpp_body(body, pad, out, n):
    for q in body:
        k = q[0]
        if k == 'decl':
            out.append(f'{pad}{CPP[q[2]]} {q[1]}' + (f' = {cpp_expr(q[3])};' if q[3] else ';'))
        elif k == 'set':
            out.append(f'{pad}{q[1]} = {cpp_expr(q[2])};')
        elif k == 'st':
            out.append(f'{pad}{at(q[2])}{layout(q[1])} = {cpp_expr(q[3])};')
        elif k == 'if':
            for i, (c, b) in enumerate(q[1]):
                out.append(f'{pad}{"v_elseif" if i else "v_if"} ({cpp_cond(c)}) {{')
                cpp_body(b, pad + '  ', out, n)
                out.append(pad + '}')
            if q[2] is not None:
                out.append(pad + 'v_else {')
                cpp_body(q[2], pad + '  ', out, n)
                out.append(pad + '}')
            out.append(pad + 'v_endif;')
        elif k == 'block':
            out.append(pad + 'v_block {')
            cpp_body(q[1], pad + '  ', out, n)
            out.append(pad + '} v_endblock;')
        elif k == 'narrow':
            out.append(f'{pad}v_and ({cpp_cond(q[1])});')
        elif k == 'for':
            times = str(q[2])
            if q[3]:
                n[0] += 1
                times = f'n{n[0]}'
                out.append(f'{pad}int {times} = {q[2]}; asm volatile("" : "+r"({times}));')
            out.append(f'{pad}for (int {q[1]} = 0; {q[1]} < {times}; {q[1]}++) {{')
            cpp_body(q[4], pad + '  ', out, n)
            out.append(pad + '}')
        elif k == 'when':
            if len(q) > 4:
                out.append(f'{pad}if (again{int(q[1])}) {{')
            else:
                n[0] += 1
                out.append(f'{pad}int n{n[0]} = {int(q[1])}; asm volatile("" : "+r"(n{n[0]}));')
                out.append(f'{pad}if (n{n[0]}) {{')
            cpp_body(q[2], pad + '  ', out, n)
            out.append(pad + '} else {')
            cpp_body(q[3], pad + '  ', out, n)
            out.append(pad + '}')
        elif k == 'step':
            out.append(f'{pad}dst_reg += {q[1]};')
        elif k == 'swap':
            out.append(f'{pad}swap({q[1]}, {q[2]});')
        elif k == 'minmax':
            out.append(f'{pad}{{ auto mm = min_max({q[1]}, {q[2]}, {q[3]:#x}u); {q[1]} = mm.first; {q[2]} = mm.second; }}')
        elif k == 'transp':
            out.append(f'{pad}subvec_transp({", ".join(q[1])});')
        elif k == 'push':
            w = f'{PUSHED[q[1]][0]:#x}u'
            out.append(pad + {'store': f'__instrn_buffer[0] = {w};',
                              'word': f'{{ unsigned w = {w}; asm("" : "+r"(w)); __instrn_buffer[0] = w; }}',
                              'ttinsn': f'__builtin_rvtt_ttinsn(__instrn_buffer, {w}, 0, 0, 0);'}[q[2]])
        elif k == 'in':
            out += [f'{pad}TTI_SFPLOAD({r}, 4, 7, {2 * i});' for _, _, r, i in q[1]]
            out += [f'{pad}{CPP[t]} {v} = __builtin_rvtt_sfpreadlreg({r});' for v, t, r, _ in q[1]]
        elif k == 'out':
            if len(q) == 2:
                out += [f'{pad}__builtin_rvtt_sfpwritelreg({v}.get(), {r}); TTI_SFPSTORE({r}, 4, 7, {2 * i});' for v, r, i in q[1]]
                continue
            out += [f'{pad}__builtin_rvtt_sfpwritelreg({v}.get(), {r});' for v, r, _ in q[1]]
            cpp_body(q[2], pad, out, n)
            out += [pad + ENDS] * bool(q[3]) + [f'{pad}TTI_SFPSTORE({r}, 4, 7, {2 * i});' for _, r, i in q[1]]
        elif k == 'kept':
            out += [pad + ENDS] + [f'{pad}TTI_SFPSTORE({r}, 4, 7, {2 * i});' for r, i in q[1]]
        elif k == 'run':
            for between, front, given, words, behind in q[1]:
                if between:
                    out.append(pad + '{')
                    cpp_body(between, pad + '  ', out, n)
                    out.append(pad + '}')
                out += [f'{pad}l_reg[LRegs::LReg{r}].in_use();' for r in front]
                out += [f'{pad}__builtin_rvtt_sfpwritelreg({v}.get(), {r});' if isinstance(v, str) else
                        f'{pad}__builtin_rvtt_sfpwritelreg(__builtin_rvtt_sfpreadlreg({v}), {r});' for r, v in given]
                cpp_words(words, pad, out, n)
                out += [f'{pad}l_reg[LRegs::LReg{r}].in_use();' for r in behind]
            out += [f'{pad}{CPP[t]} {v} = __builtin_rvtt_sfpreadlreg({r});' for v, t, r in q[2]]
        elif k == 'count':
            out.append(pad + (f'TTI_INCRWC(0, {2 * q[2]}, 0, 0);' if q[1] == 'inc' else f'TTI_SETRWC(0, 0, {2 * q[2]}, 0, 0, 4);'))
        elif k == 'callee':
            text = []
            cpp_body(q[1], '  ', text, n)
            n[0] += 1
            n += [f'__attribute__((noinline)) static void callee{n[0]}() {{', '  asm volatile("nop");', *text, '}']
            out.append(f'{pad}callee{n[0]}();')
        elif k == 'creg':
            out.append(f'{pad}set_l{q[1]}_{q[2]:08x}();')
        elif k == 'prgm':
            out.append(f'{pad}vConstIntPrgm{q[1]} = ' + (f'int({q[2][2]:#x})' if q[2][0] == 'c' else cpp_expr(q[2])) + ';')
        else:
            raise Bad(k)


ENDS = '// the function ends here'


def cpp(body, title=''):
    out = [f'// {x}' for x in title.splitlines()] + ['using namespace sfpi;', 'void program() {']
    functions = [0]
    cpp_body(body, '  ', out, functions)
    k = out.index('void program() {')
    out[k:k] = functions[1:]
    start = out.index('void program() {') + 1
    out[start:start] = [f'  int again{k} = {k}; asm volatile("" : "+r"(again{k}));' for k in (0, 1) if any(f'if (again{k})' in x for x in out)]
    if any('hidden(' in x for x in out):
        out.insert(out.index('using namespace sfpi;') + 1, 'static inline int hidden(int x) { asm("" : "+r"(x)); return x; }')
    for n, w in sorted({(int(n), int(w, 16)) for x in out for n, w in re.findall(r'\bset_l(\d+)_(\w{8})\(\);', x)}):
        out.insert(out.index('void program() {'), f'__attribute__((noinline)) static void set_l{n}_{w:08x}() {{ TTI_SFPLOADI(0, 8, {w >> 16:#x}); TTI_SFPLOADI(0, 10, {w & 0xffff:#x}); TTI_SFPCONFIG(0, {n}, 0); }}')
    if any('ckernel_template' in x for x in out):
        out.insert(out.index('using namespace sfpi;'), '#include "ckernel_template.h"')
    if '  ' + ENDS in out:
        k, start = out.index('  ' + ENDS), out.index('void program() {')
        out = [*out[:start], '__attribute__((noinline)) static void first() {', *out[start + 1:k], '}', out[start], '  first();', *out[k + 1:]]
    return '\n'.join(out + ['}', ''])


# Meaning

MINMAX = {m: np.repeat([m >> i & 1 for i in range(4)], 8) == 0 for m in range(16)}


def factors(form):
    """An instruction of Run.fits() as a * b + c, with the signs of its mode bits applied."""
    k, x, y = form[:3]
    if k == 'mul':
        return x ^ np.uint32(form[3] << 31), y, s.full(0)
    if k == 'add':
        return s.full(s.ONE), x ^ np.uint32(form[3] << 31), y ^ np.uint32(form[4] << 31)
    return x ^ np.uint32(form[4] << 31), y, form[3] ^ np.uint32(form[5] << 31)


def value(form):
    """What an instruction of Run.fits() gives."""
    return form[1] if form[0] == 'is' else form[1] ^ SGN if form[0] == 'neg' else s.mad(*factors(form))


class Ran:
    """The float instructions that a program executed, from the mask model's run of the object (model.Vector: sums, signs)."""

    def __init__(self, vec):
        self.signs = [np.array(x) for x in zip(*vec.signs)]
        self.sums = [np.array(x) for x in zip(*vec.sums)]
        if self.sums:
            a, b, c, on = self.sums
            self.sums = [*self.key(a, b), c, on]

    @staticmethod
    def key(a, b):
        """The same for all products that are the same calculation: a * b, b * a, -a * -b."""
        return np.minimum(a & ~SGN, b & ~SGN), np.maximum(a & ~SGN, b & ~SGN), (a ^ b) & SGN

    def lanes(self, form, lanes):
        """In how many of these lanes this very calculation ran, at best in one instruction. 0 if it did not, or if an instruction that is
        like it has another operand in one of the lanes. An instruction may run in fewer lanes: y in `x && y` does."""
        if form[0] == 'is':
            return 0
        if form[0] == 'neg':
            tries = [(self.signs, (form[1],))]
        else:
            a, b, c = factors(form)
            tries = [(self.sums, (*self.key(a, b), c))]
            if form[0] == 'add':  # 1 * b + c is 1 * c + b
                tries.append((self.sums, (*self.key(a, c), b)))
        best = 0
        for ran, want in tries:
            if ran:
                both = ran[-1] & lanes
                good = ~both
                good = good | np.logical_and.reduce([x == w for x, w in zip(ran, want)])
                best = max(best, int(np.where(good.all(1), both.sum(1), 0).max()))
        return best


class Run:
    """ops replaces the meaning of operations, to check printed LLVM IR with the host's own arithmetic.
    ran (class Ran) gives the meaning after the merges that a compiler made, where they change bits (spec/merging.md). None: nothing merges.
    ir: the program is LLVM IR, which says less than SFPI does, so more lanes are undefined. See open()."""

    def __init__(self, words, ops=None, ran=None, ir=False, pick=(), reuse=-1, compares=False):
        self.ir, self.ran = ir, ran
        self.reuse, self.distances = reuse, set()  # see reused
        self.rules = set()  # merge rules that changed a bit of the operation they ended in
        self.applied = set()  # all merge rules that were applied
        self.unclear = []   # how many forms with different results ran, for each operation with more than one
        self.pick = pick    # which of them to take, for the first of these operations. The others take the first
        self.made = {}      # id of an array -> (the instructions that may have made it, the mask it was made under, the array)
        self.partial = {}   # id of an array -> (the lanes that were written, the array), if it kept old values in the others
        self.absent = {}    # id of an array -> (lanes that no instruction has computed, because the operation went into a later one, the array)
        self.const = {}     # id of an array -> the array: values that the compiler can compute itself
        self.empty = {}     # name -> its array as long as nothing has set the variable
        self.only = {}      # id of an array -> (the constant, the lanes it was set in, the array): a variable without a value whose first assignment is a constant
        self.normal = {}    # id of an array -> the array: values that are never denormal, because the instruction that made them flushes
        self.stored = None  # [place, operations since, value, lanes written] of the last store as F32 of a value that may be a denormal
        self.reused = False  # GCC may use that value again for a load of the same place, and is wrong if it is a denormal (FND-041).
        # distances: how many operations stood between. A load with at most `reuse` between gets GCC's value, the one before the store
        self.epoch = 0   # goes up when the mask changes
        self.dst = np.concatenate([words.reshape(1024), np.arange(1024, dtype=np.uint32) | 0xA5A50000]).astype(np.uint32).reshape(64, 32)
        self.ok = np.ones((64, 32), bool)
        self.on = np.ones(32, bool)
        self.lost = np.zeros(32, bool)  # lanes whose place in the mask is not defined
        self.vars, self.counters, self.base, self.prgm = {}, {}, 0, {}
        self.ops = ops or {}
        self.steps = 0
        self.held = {}  # L0 to L7 that a sfpwritelreg wrote, and that nothing has changed since: neither raw code nor an operation with a vector as its result
        self.raw_ran = False  # raw code ran, and no operation of the program since
        self.counted = 0  # operations in the statement before
        self.read = set()  # words of the input that were read
        self.buffer = {}    # the replay buffer: slot -> (the words of the recording, which of its instructions)
        self.used = set()  # constructs that ran in at least one lane
        self.compares = compares  # whether to count the next: it works out operands twice, so the counts for FND-041 are wrong then
        self.apart = 0  # comparisons that the old headers and those of 7.94.0 decide differently in some lane
        self.asked = self.split = 0  # conditions met with lanes on, and those that divided these lanes

    def index(self, i):
        k = self.base + (i if isinstance(i, int) else self.counters[i[0]] + i[1])
        if not 0 <= k < 64:
            raise Bad('outside dst_reg[0..63]')
        return k

    def get(self, name):
        if name not in self.vars:
            raise Bad(f'{name} is not in scope')
        return self.vars[name]

    def expr(self, e):
        k = e[0]
        if k == 'v':
            return self.get(e[1])
        if k == 'pr':
            return tuple(a.copy() for a in self.prgm.get(e[1], (s.full(0), np.zeros(32, bool))))
        if k in ('c', 'rt', 'num'):
            x = s.full(e[2])
            if k != 'rt':
                self.const[id(x)] = x
            return x, np.ones(32, bool)
        if k == 'ld':
            i = self.index(e[3])
            x = self.dst[i]
            # GCC looks at most two instructions back (PAS-schedule). What is counted here are operations, and some become no instruction.
            if self.stored and self.stored[0] == i and e[2] != 'Default':
                self.reused |= self.stored[1] <= 4
                self.distances.add(self.stored[1])
                x = np.where(self.on & self.stored[3], self.stored[2], x) if self.stored[1] <= self.reuse else x
            if e[1] == 'I' and e[2] == 'SM32':
                x = smag_to_int(x)
            elif e[1] == 'S' and e[2] == 'I32':
                x = s.cast(x, 3)
            return x.copy(), self.ok[i].copy()
        args = [self.expr(a) for a in e[3:]]
        if e[1] in ('lo14', 'hi15'):
            i = half_row(self.index(e[2]))
            self.reused |= bool(self.stored) and self.stored[0] == i
            args.append((self.dst[i], self.ok[i]))
        fn = self.ops.get(e[1], OPS[e[1]].fn)
        x = fn(*([e[2]] if e[2] is not None else []), *[a for a, _ in args])
        d = np.logical_and.reduce([d for _, d in args])
        if self.ran is not None and e[1] in ('fadd', 'fsub', 'fmul', 'fneg'):
            x = self.merged(e[1], x, d, *[a for a, _ in args])
        elif args and all(id(a) in self.const for a, _ in args):
            self.const[id(x)] = x
        if e[1] in ('fadd', 'fsub', 'i2f', 'i2fir', 's2f') or e[1] == 'fmul' and not any((a & ~SGN == s.ONE).all() for a, _ in args):
            self.normal[id(x)] = x  # x * 1.0 becomes x (MRG-006)
        if e[1] == 'i2fir':
            d = d & (args[0][0] != SGN)  # sitofp gives -2^31, SFPI's two instructions give -0.0. Neither is wrong
        if self.ir and e[1] in ('fadd', 'fsub', 'fmul'):
            d = d & ~self.open(e[1], x, *[a for a, _ in args])
        return x, CROSS[e[1]](d) if e[1] in CROSS else d

    @staticmethod
    def open(op, x, a, b):
        """Lanes in which LLVM IR leaves the bits of a float result open, by LLVM's language reference:
        - The result is NaN: its sign and payload are not specified. LLVM uses this when it turns x + -x into x - x.
        - One operand is a denormal and the other makes the operation an identity (x * 1, x + 0). LLVM may drop the operation, and then the
          denormal is not flushed as the chip does."""
        def denormal(v):
            return (v & 0x7f800000 == 0) & (v & 0x7fffff != 0)

        def neutral(v):
            return v & 0x7fffffff == (s.ONE if op == 'fmul' else 0)
        return (x & 0x7fffffff > 0x7f800000) | denormal(a) & neutral(b) | denormal(b) & neutral(a)

    def merged(self, name, x, d, a, b=None):
        """The result of this operation as the compiler built it. chains() gives what the merge rules allow. Which of these it is, or that nothing
        merged, is read from the instructions that ran. d: the lanes in which the operands are defined.
        If none of them ran, the result was merged into a later instruction, or nobody needed it. Then it counts as absent, with its plain value.
        An operation that uses the result may build on any of the forms, also if one was seen to run: 0 - 0 may have run elsewhere. What it
        builds has to have run itself, and its operands must have been there: see present(). So a merge that breaks only MRG-101 or MRG-103 to MRG-105, about when to merge, is not found here. It
        is found by comparing with GCC's own result, which strict mode does."""
        if name == 'fsub':  # SFPI makes it a sum with a sign change
            b = self.merged('fneg', b ^ SGN, d, b)
            name, x = 'fadd', s.add(a, b)
        forms = self.once(self.chains({'fneg': ('neg', a), 'fmul': ('mul', a, b, 0), 'fadd': ('add', a, b, 0, 0)}[name], {}, ()))
        lanes = self.on & d & ~self.lost
        seen = [self.ran.lanes(f, lanes) if self.present(f, lanes) else 0 for _, f in forms]
        # The forms with different results that are possible, first the one that ran in most lanes. The true one may have run in fewer: in `x && -a >= a`
        # the lanes without x are off for -a, and another form may have run in all of them somewhere else. An instruction that was not needed leaves no
        # trace, and the same calculation may have run elsewhere (x + 0 for x * 1), so that form stays possible. It comes last: two x * 1.0 that did
        # run, in a loop of four rounds, make 256 readings, and the right one should be the first. If nothing ran and one was needed, the plain meaning
        # counts, the last form, which excuses no difference.
        best = []
        for n, (r2, f) in sorted(zip(seen, forms), key=lambda k: -k[0]):
            if (n > 0 or f[0] == 'is' and self.present(f, lanes)) and \
                    not any(((value(f) == value(g)) | ~lanes).all() for _, g in best):
                best.append((r2, f))
        rules, form = (best or forms[-1:])[0]
        if len(best) > 1:
            rules, form = best[self.pick[len(self.unclear)] if len(self.unclear) < len(self.pick) else 0]
            self.unclear.append(len(best))
        y = value(form)
        if max(seen) or form[0] == 'is':
            self.applied.update(rules)
            if ((y != x) & lanes).any():
                self.rules.update(rules)
        y = y.copy()
        if all(id(v) in self.const for v in (a, b) if v is not None):
            self.const[id(y)] = y
        elif form[0] != 'is' and not max(seen):
            self.absent[id(y)] = lanes, y
        forms = self.once((rules + r2, f2) for rules, f in forms for r2, f2 in ([((), f)] if f[0] != 'is' else self.maker(f[1])))
        # An operand that was merged away in all these lanes is in no register, so nothing can be built on such a form. The form that took the
        # operand in is in the list too.
        forms = [(rules, f) for rules, f in forms if not any((self.gone(v) | ~lanes).all() for v in f[1:] if isinstance(v, np.ndarray))]
        if forms:
            self.made[id(y)] = forms, self.epoch, y
        return y

    @staticmethod
    def once(forms):
        """Each instruction once, with the first rules that gave it. Different orders of the same rules give the same one, and in a loop their
        number doubles in each round."""
        out = {}
        for rules, f in forms:
            out.setdefault(tuple(id(v) if isinstance(v, np.ndarray) else v for v in f), (rules, f))
        return list(out.values())

    def gone(self, v):
        return self.absent[id(v)][0] if id(v) in self.absent else np.zeros(32, bool)

    def present(self, form, lanes):
        """Whether the program had the operands of this instruction: a value that was merged away is in no register."""
        return not any((self.gone(v) & lanes).any() for v in form[1:] if isinstance(v, np.ndarray))

    def maker(self, v):
        """[(rules, instruction)]: what made v, if the mask has not changed since (MRG-102). A pushed instruction can change it unseen. Then a merge is
        right only if v was written in all lanes that are on now, because in others the old value counts."""
        if id(v) in self.partial and (self.on & ~self.partial[id(v)][0]).any():
            return []
        forms, epoch, _ = self.made.get(id(v), ([], 0, 0))
        return forms if epoch == self.epoch else []

    def always(self, v, one):
        """Whether the compiler knows that v is this constant. A variable that was declared without a value and has one assignment is it too, if that
        assignment reaches every lane that is on. In the lanes that are off the variable has no value, and the result does not count there."""
        if id(v) in self.only:
            x, lanes, _ = self.only[id(v)]
            return not (self.on & ~lanes).any() and (x == one).all()
        return (v == one).all()

    def chains(self, form, usable, rules):
        """All (rules applied, instruction) that the pass can end with, by MRG-106: the first rule that fits is applied, in the order of
        the IDs, and then the pass looks again at the new instruction, until none fits. What is not known here is whether a value may be part
        of a pattern (MRG-101, -103 to -105, -108). usable holds the answer for each value, the same one for the whole chain, and both
        answers are tried."""
        for rule, v, new in self.fits(form):
            if usable.get(v) is not False:
                yield from self.chains(new, {**usable, v: True}, (*rules, *rule))
                if v in usable:
                    return
                usable = {**usable, v: False}
        yield rules, form

    def fits(self, form):
        """The rules of spec/merging.md that fit an instruction, in the order they are tried: (IDs, which value has to be usable, the new
        instruction). An instruction is ('neg', x), ('mul', x, y, m), ('add', x, y, m, n) or ('mad', x, y, z, m, n), with m and n the mode bits
        that negate the product, or x of a sum, and z, or y of a sum. ('is', x) is no instruction: x takes its place.
        Left out: rules that tt-metal's options switch off (MRG-004, -009, -010), and rules that change no bit and that no other rule can
        follow (MRG-001, -002, -005, -008, -011 to -014)."""
        def made(v, *kinds):
            return [(rules, (id(v), i), how) for i, (rules, how) in enumerate(self.maker(v)) if how[0] in kinds]
        k = form[0]
        if k == 'neg':
            for rules, v, how in made(form[1], 'neg'):
                yield (*rules, 'MRG-003'), v, ('is', how[1])
            for rules, v, how in made(form[1], 'mul', 'add', 'mad'):
                yield (*rules, {'mul': 'MRG-019', 'add': 'MRG-020', 'mad': 'MRG-023'}[how[0]]), v, \
                    (*how[:-1], how[-1] ^ 1) if how[0] == 'mul' else (*how[:-2], how[-2] ^ 1, how[-1] ^ 1)
        elif k == 'mul':
            _, x, y, m = form
            for rule, one in (('MRG-006', s.ONE), ('MRG-007', s.ONE | SGN)):
                for v, other in ((y, x), (x, y)):
                    if m == 0 and self.always(v, one) and not (rule == 'MRG-007' and self.always(other, one)):
                        yield (rule,), id(v), ('is', other) if rule == 'MRG-006' else ('neg', other)
            for rules, v, how in made(x, 'neg'):
                yield (*rules, 'MRG-015'), v, ('mul', how[1], y, m ^ 1)
            for rules, v, how in made(y, 'neg'):
                yield (*rules, 'MRG-015'), v, ('mul', x, how[1], m ^ 1)
        elif k == 'add':
            _, x, y, m, n = form
            both = (x, m, y, n), (y, n, x, m)
            for v, mine, other, its in both:
                for rules, v, how in made(v, 'neg'):
                    yield (*rules, 'MRG-016'), v, ('add', how[1], other, mine ^ 1, its)
            for v, mine, other, its in both:
                for rules, v, how in made(v, 'mul'):
                    yield (*rules, 'MRG-017'), v, ('mad', *how[1:3], other, how[3] ^ mine, its)
            for v, mine, other, its in both:
                for r1, _, how in made(v, 'neg'):
                    for r2, v, inner in made(how[1], 'mul'):
                        yield (*r1, *r2, 'MRG-018'), v, ('mad', *inner[1:3], other, inner[3] ^ mine ^ 1, its)
        elif k == 'mad':
            _, x, y, z, m, n = form
            for rules, v, how in made(x, 'neg'):
                yield (*rules, 'MRG-021'), v, ('mad', how[1], y, z, m ^ 1, n)
            for rules, v, how in made(y, 'neg'):
                yield (*rules, 'MRG-021'), v, ('mad', x, how[1], z, m ^ 1, n)
            for rules, v, how in made(z, 'neg'):
                yield (*rules, 'MRG-022'), v, ('mad', x, y, how[1], m, n ^ 1)

    def cond(self, c):
        k = c[0]
        if k in ('and', 'or'):
            (a, da), (b, db) = self.cond(c[1]), self.cond(c[2])
            return a & b if k == 'and' else a | b, da & db
        if k == 'not':
            a, d = self.cond(c[1])
            return ~a, d
        if k == 'cmp' and OLD == '7.67.0' and c[2] == 'F':
            if c[4][0] == 'num' and not c[4][2] & 0x7fffffff:
                a, ok = self.expr(c[3])  # with 0.0 itself it tests the value: a NaN keeps its sign, and -0 is not equal to 0.0
                self.apart += self.compares and bool(((compare(c[1], 'F', a, s.full(0)) != compared_new(c[1], 'F', a, s.full(0))) & ok & self.on).any())
                return compare(c[1], 'F', a, s.full(0)), ok
            # A sum like any other, so the merge rules hold for it.
            if self.compares:
                (a, da), (b, db) = self.expr(c[3]), self.expr(c[4])
                self.apart += bool(((compare(c[1], 'F', s.add(a, b ^ SGN), s.full(0)) != compared_new(c[1], 'F', a, b)) & da & db & self.on).any())
            d, ok = self.expr(['op', 'fsub', None, c[3], c[4]])
            return compare(c[1], 'F', d, s.full(0)), ok
        if k == 'cmp':
            (a, da), (b, db) = self.expr(c[3]), self.expr(c[4])
            self.apart += bool(OLD) and self.compares and bool(((compare(c[1], c[2], a, b) != compared_new(c[1], c[2], a, b)) & da & db & self.on).any())
            return compare(c[1], c[2], a, b), da & db
        a, d = self.expr(c[-1])
        return test(c[1], a) if k == 'is' else a != 0, d

    def ask(self, c):
        """The condition in the lanes that are on. An undefined one loses its lane."""
        x, d = self.cond(c)
        if self.on.any():
            self.asked += 1
            self.split += bool(x[self.on].any() and not x[self.on].all())
        self.lost = self.lost | self.on & ~d
        self.epoch += 1
        self.stored = None  # GCC does not look across a change of the mask, another store or a step in Dst
        return x

    def assign(self, name, x, d):
        old, was = self.get(name)
        new = np.where(self.on, x, old)
        if id(x) in self.made:
            self.made[id(new)] = *self.made[id(x)][:2], new
        if not self.on.all():
            self.partial[id(new)] = self.on, new
        gone = np.where(self.on, self.gone(x), self.gone(old))
        if gone.any():
            self.absent[id(new)] = gone, new
        if id(x) in self.normal and (self.on.all() or id(old) in self.normal):
            self.normal[id(new)] = new
        if id(x) in self.const and self.on.all():
            self.const[id(new)] = new
        elif id(x) in self.const and old is self.empty.get(name):
            self.only[id(new)] = x, self.on, new
        self.vars[name] = new, np.where(self.on, d, was) & ~self.lost

    def scope(self, body):
        names = set(self.vars)
        self.body(body)
        self.vars = {n: v for n, v in self.vars.items() if n in names}

    def body(self, body):
        for at, q in enumerate(body):
            self.steps += 1
            if self.steps > 4000:
                raise Bad('too long')
            k = q[0]
            self.raw_ran &= k in ('callee', 'run', 'count', 'step', 'for', 'when', 'block', 'push')
            if self.on.any():
                self.used.add(k)
            if k not in ('run', 'kept', 'for', 'when', 'block', 'push') and not quiet([k, [[c, []] for c, _ in q[1]], None] if k == 'if' else q, self.types):
                self.held = {}
            if self.stored and k in ('decl', 'set', 'st', 'swap', 'minmax'):
                self.stored[1] += self.counted  # of the statement before: C++ leaves the order within one statement open
            self.counted = sum(operations(e) for e in q[1:] if isinstance(e, list)) if k in ('decl', 'set', 'st') else 0
            if k == 'decl':
                # Lanes that are off get no value, also when it is copied from another variable.
                x, d = self.expr(q[3]) if q[3] else (s.full(0), np.zeros(32, bool))
                self.vars[q[1]] = x, d & self.on & ~self.lost
                if not q[3]:
                    self.empty[q[1]] = x
            elif k == 'set':
                self.assign(q[1], *self.expr(q[2]))
            elif k == 'st':
                i = self.index(q[2])
                x, d = self.expr(q[3])
                before = x
                safe = id(x) in self.normal or q[3][0] == 'c' and (x[0] & 0x7f800000 != 0 or x[0] & ~SGN == 0)
                x = (self.ops.get('flush', s.flush)(x) if q[1] in ('Default', 'F32') else s.raw(x << np.uint32(16) | x >> 16) if q[1] == 'LO16' else s.raw(x) if q[1] == 'HI16' else
                     s.cast(x, 3) if q[1] == 'SM32' and self.type(q[3]) == 'I' else
                     smag_to_int(x) if q[1] == 'I32' and self.type(q[3]) == 'S' else x)
                self.dst[i] = np.where(self.on, x, self.dst[i])
                self.ok[i] = np.where(self.on, d, self.ok[i]) & ~self.lost
                self.stored = [i, 0, before, self.on] if q[1] == 'F32' and not safe else None
            elif k == 'if':
                outer, lost, left = self.on, self.lost, self.on
                for i, (c, b) in enumerate(q[1]):
                    self.epoch += i > 0  # v_elseif is an SFPCOMPC. SFPPUSHC, which starts the first condition, stops no merge (MRG-102)
                    self.on = left
                    self.on = left & self.ask(c)
                    self.scope(b)
                    left = left & ~self.on  # lanes that v_and dropped inside go on to the next part
                self.epoch += 1
                if q[2] is not None:
                    self.on = left
                    self.scope(q[2])
                self.on, self.lost = outer, lost
                self.epoch += 1
            elif k == 'block':
                outer, lost = self.on, self.lost
                self.scope(q[1])
                self.on, self.lost = outer, lost
                self.epoch += 1
            elif k == 'narrow':
                self.on = self.on & self.ask(q[1])
            elif k == 'for':
                for i in range(q[2]):
                    self.counters[q[1]] = i
                    self.scope(q[4])
            elif k == 'when':
                self.scope(q[2] if q[1] else q[3])
            elif k == 'step':
                self.base += q[1]
                self.stored = None
            elif k == 'count':
                self.base = q[2] + (self.base if q[1] == 'inc' else 0)
                self.stored = None
            elif k == 'callee':
                outer, self.vars = self.vars, {}
                self.body(q[1])
                self.vars = outer
            elif k == 'kept':
                if not self.on.all() or self.lost.any() or len({i for _, i in q[1]}) < len(q[1]):
                    raise Bad('the function ends with lanes off, or two registers go to one place')
                for r, i in q[1]:
                    if r not in self.held:
                        raise Bad(f'L{r} is not held to the end of the function')
                    (self.dst[self.index(i)], self.ok[self.index(i)]) = self.held[r]
            elif k == 'run':
                self.hand(q[1], q[2], [t for t in q[2] if stored(t[0], body[at + 1:])])
            elif k == 'push':
                # SFPSETCC works in the lanes that are on. SFPENCC sets every lane, so that no lane's place in the mask is open any more.
                self.on = PUSHED[q[1]][1] & self.on if q[1] != 'all' else np.ones(32, bool)
                self.lost = self.lost if q[1] != 'all' else np.zeros(32, bool)
                # A compiler does not see that lanes change, so it may merge across it (MRG-102): self.epoch stays. See maker().
            elif k == 'creg':
                # The value of a constant like -1.0 does not depend on it, although L11 has -1.0 at the start and GCC takes it from there (FND-058).
                if not self.on.all() or self.lost.any():
                    raise Bad('a call with lanes off')
                self.vars.clear()
                self.epoch += 1
                if q[1] > 11:
                    self.prgm[q[1] - 12] = s.full(q[2]), np.ones(32, bool)
            elif k in ('in', 'out'):
                # The raw loads and stores are SFPLOAD and SFPSTORE with mode 4, all 32 bits as they are.
                if k == 'out' and (not self.on.all() or self.lost.any()) or len({p[-2] for p in q[1]}) < len(q[1]):
                    raise Bad('a fixed register with lanes off, or twice')
                now = dict(self.vars)
                if len(q) > 2:
                    if not all(quiet(p, self.types) for p in q[2]):
                        raise Bad('an operation that ends what a sfpwritelreg promises')
                    self.scope(q[2])
                    self.vars, now = now, self.vars
                self.body([['decl', v, t, ['op', f'asI{t}', None, ['ld', 'I', 'I32', i]] if t != 'I' else ['ld', 'I', 'I32', i]] for v, t, _, i in q[1]] if k == 'in' else
                          [['st', 'I32', i, ['v', v] if self.types[v] == 'I' else ['op', f'as{self.types[v]}I', None, ['v', v]]] for v, _, i in q[1]])
                if len(q) > 2:
                    self.vars = now
            elif k == 'prgm':
                # SFPCONFIG takes the first 8 lanes, of the value and of the mask, for all four rows.
                on, new, old = np.tile(self.on[:8], 4), self.expr(q[2]), self.expr(['pr', q[1]])
                self.prgm[q[1]] = np.where(on, np.tile(new[0][:8], 4), old[0]), np.where(on, np.tile(new[1][:8], 4), old[1]) & ~np.tile(self.lost[:8], 4)
            elif k == 'swap':
                a, b = self.get(q[1]), self.get(q[2])
                self.assign(q[1], *b)
                self.assign(q[2], *a)
            elif k == 'minmax':
                (a, da), (b, db) = self.get(q[1]), self.get(q[2])
                low = np.where(s.swaps(b, a, True), b, a).astype(np.uint32)
                high = np.where(s.swaps(b, a, True), a, b).astype(np.uint32)
                m = MINMAX[q[3]]
                self.assign(q[1], np.where(m, low, high), da & db)
                self.assign(q[2], np.where(m, high, low), da & db)
            elif k == 'transp':
                v = [self.get(n) for n in q[1]]
                for h in (0, 4):
                    for j, part in enumerate(zip(*v[h:h + 4])):
                        t = np.stack(part).reshape(4, 4, 8).transpose(1, 0, 2).reshape(4, 32)
                        for r in range(4):
                            v[h + r] = (t[r], v[h + r][1]) if j == 0 else (v[h + r][0], t[r])
                for n, (x, d) in zip(q[1], v):
                    self.assign(n, x, d)
            else:
                raise Bad(k)

    def words(self, words, regs):
        for w in words:
            self.steps += 1
            if self.steps > 4000:
                raise Bad('too long')
            k, d, reads, i = w if w[0] not in NESTED else (w[0], None, (), None)
            if k in ('for', 'when'):
                for _ in range(w[2] if k == 'for' else w[1]):
                    self.words(w[-1], regs)
                continue
            if k in ('text', 'call'):
                if any(x[0] in NESTED for x in w[1]):
                    raise Bad('assembly text or a function with other things than words')
                if k == 'call':
                    self.vars.clear()
                self.words(w[1], regs)
                continue
            if k == 'mop':
                if not 0 < len(w[4]) <= 2 or any(x[0] not in IN_MOP for x in w[4]):
                    raise Bad('a MOP of other words, or of too many')
                for _ in range(w[1] * w[2]):
                    self.words(w[4], regs)
                continue
            if k == 'nop':
                continue
            if k in ('choose', 'either'):
                self.words([w[3][not w[2]]], regs)
                continue
            if k in ('record', 'play'):
                size = count(w[-1])
                if any(x[0] in (*NESTED, 'cc', 'all') for x in w[-1]) or not 0 < size <= 32 - w[1]:
                    raise Bad('a recording that is not flat, empty or too long')
                now = {w[1] + n: (repr(w[-1]), n) for n in range(size)}
                if k == 'record':
                    self.buffer.update(now)
                elif any(self.buffer.get(n) != x for n, x in now.items()):
                    raise Bad('plays what the replay buffer does not have')
                if k == 'play' or w[2]:
                    self.words(w[-1], regs)
                continue
            args = [(s.full({9: 0, 10: s.ONE}[r]), np.ones(32, bool)) if r > 7 else regs.get(r, (s.full(0), np.zeros(32, bool))) for r in reads]
            if k in TIED and reads[0] != d:
                raise Bad(f'{k} writes over its first operand')
            if k == 'cc':
                x, ok = args[0]
                self.lost = self.lost | self.on & ~ok
                self.on = self.on & CC[i](x)
            elif k == 'all':
                self.on, self.lost = np.ones(32, bool), np.zeros(32, bool)
            elif k == 'store':
                n, (x, ok) = self.index(i), args[0]
                self.dst[n], self.ok[n] = np.where(self.on, x, self.dst[n]), np.where(self.on, ok, self.ok[n]) & ~self.lost
            else:
                x, ok = (self.dst[self.index(i)], self.ok[self.index(i)]) if k == 'load' else \
                    (WORDS[k][1](i, *[a for a, _ in args]), np.logical_and.reduce([np.ones(32, bool), *[a for _, a in args]]))
                old, was = regs.get(d, (s.full(0), np.zeros(32, bool)))
                regs[d] = np.where(self.on, x, old).astype(np.uint32), np.where(self.on, ok, was) & ~self.lost

    def hand(self, parts, takes, used):
        """A 'run'. What a program may rely on (spec: BLT-sfpwritelreg, BLT-sfpreadlreg, and interfaces.md): sfpwritelreg gives Ln for the run behind it, until a word
        changes it, and never the variable. sfpreadlreg, which in_use() contains, finds what is there, and holds it back to the sfpwritelreg or raw code that put it there, also
        over operations of the program. Without that, an operation of the program with a vector as its result ends what is known of Ln, see quiet(). Raw code may write Ln only with a reservation, see loose(). A
        program that does not keep to this is no program. used: those of takes whose variable is stored. A read that nobody uses reserves nothing."""
        if self.raw_ran:
            raise Bad('two runs in one: together they can need more registers than there are')
        self.raw_ran = True
        regs = {}
        if loose(parts, used):
            raise Bad(f'raw code writes L{loose(parts, used)[0][1]} without a reservation')
        for k, (between, front, given, words, behind) in enumerate(parts):
            if between:
                self.scope(between)
                keep = {*front} | (held(parts[:k], self.types) if all(quiet(q, self.types) for q in between) else set())
                regs = {r: v for r, v in regs.items() if r in keep}
            full = self.on.all() and not self.lost.any()
            for r, v in given:
                if not isinstance(v, str) and v not in regs:
                    raise Bad(f'reads L{v}, which nothing has set')
                x, ok = self.get(v) if isinstance(v, str) else regs[v]
                regs[r] = x.copy(), ok.copy()
            flat = [w[0] for w in words]
            if 'cc' in flat and not (full and 'all' in flat[len(flat) - flat[::-1].index('cc'):]):
                raise Bad('raw code changes the lanes inside a condition, or leaves them changed')
            self.words(words, regs)
            self.stored = None
        self.raw_ran = True
        self.held = {r: v for r, v in self.held.items() if r not in set().union(*(written(p[3]) for p in parts))}
        self.held |= {r: (regs[r][0].copy(), regs[r][1] & self.on & ~self.lost) for r in held(parts, self.types) if r in regs}
        for v, _, r in takes:
            x, ok = regs.get(r, (s.full(0), np.zeros(32, bool)))
            self.vars[v] = x.copy(), ok & self.on & ~self.lost

    def type(self, e):
        return type_of(e, self.types)


def types_of(body, out=None):
    out = {} if out is None else out
    for q in body:
        if q[0] == 'decl':
            out[q[1]] = q[2]
        elif q[0] == 'in':
            out.update({v: t for v, t, *_ in q[1]})
        elif q[0] == 'run':
            out.update({v: t for v, t, _ in q[2]})
        for b in bodies(q):
            types_of(b, out)
    return out


def bodies(q):
    k = q[0]
    return ([b for _, b in q[1]] + ([q[2]] if q[2] is not None else []) if k == 'if' else [q[1]] if k == 'block' else
            [q[4]] if k == 'for' else [q[2], q[3]] if k == 'when' else [p[0] for p in q[1]] if k == 'run' else [q[2]] if k == 'out' and len(q) > 2 else [q[1]] if k == 'callee' else [])


def type_of(e, types):
    return types[e[1]] if e[0] == 'v' else 'I' if e[0] == 'pr' else e[1] if e[0] in ('c', 'rt', 'ld', 'num') else OPS[e[1]].ret


TRIES = 1024


class Undecided(Exception):
    """More readings of the instructions are possible than TRIES, and none of those tried gives the result. Says nothing about the compiler."""


def explain(body, words, got, vec, ir=False, reuse=-1, ok=None):
    """Whether got (64 vectors) is what the program gives with the merges that the compiler made. Returns the IDs of the rules that changed
    a bit, or None. vec: the mask model's run of the compiled program on the same words.
    For each operation the instructions that ran say which of the forms that the rules allow was built. A merge that no rule allows matches
    none of them, and its result then differs. A result that the instructions do not give, such as one that was read before it was ready
    (HAZ-008), differs from vec and is not explained by merging, whatever it looks like.
    About one run in 500 has an operation of which two forms with different results are possible. Then each is tried, TRIES runs at most.
    If that is not enough it raises Undecided: a limit is no answer.
    ok: an array of lanes. Those that the reading found here leaves undefined are cleared in it. Merging can change the sign of a zero that a
    condition tests, and then a lane is never set that the unmerged program sets."""
    ran, todo, more = Ran(vec), [()], False
    for pick in todo:
        r = run(body, words, ran=ran, ir=ir, pick=pick, reuse=reuse)
        if ((vec.dst[:64] != got) & r.ok).any():
            return None
        if not ((r.dst != got) & r.ok).any():
            if ok is not None:
                ok &= r.ok
            return sorted(r.rules or r.applied)  # the change may lie in an operation that a later merge took in
        for k in range(len(pick), len(r.unclear)):
            todo += [(*pick, *[0] * (k - len(pick)), i) for i in range(1, r.unclear[k])]
        more = more or len(todo) > TRIES
        del todo[TRIES:]
    if more:
        raise Undecided(f'more than {TRIES} readings of the instructions are possible, and the first {TRIES} do not explain the result')
    return None


def run(body, words, ops=None, ran=None, ir=False, pick=(), reuse=-1, compares=False):
    """The Run after the program: .dst and .ok are 64 vectors of 32 lanes."""
    r = Run(np.asarray(words, np.uint32), ops, ran, ir, pick, reuse, compares)
    r.types = types_of(body)
    if any(ends([q]) for q in body[:-1]):
        raise Bad('a statement behind the end of the function')
    with np.errstate(all='ignore'):
        r.body(body)
    if not r.on.all():
        raise Bad('ends with lanes off')
    return r
