"""What each vector operation of the chip computes, on 32 lanes held as uint32 arrays. Blackhole only.

Written from Tenstorrent's instruction documents (/ref/isa-docs, TensixTile/TensixCoprocessor/SFP*.md and VectorUnitMAD.md); each
function names its page. The tables of SFPARECIP are read from its page and not repeated here. Used by model.py, which runs
compiled programs, and by checks/v3/gen/lang.py, which runs a program as its source means it. Leaves out: random rounding, which
no repeatable check can use, and SFPLOADMACRO.
"""
import functools, os, re
import numpy as np

DOCS = os.environ.get('ISA_DOCS', '/ref/isa-docs') + '/TensixTile/TensixCoprocessor'
U, I = np.uint32, np.int32
SIGN, ONE, MINUS_ONE, INF, NAN = 0x80000000, 0x3f800000, 0xbf800000, 0x7f800000, 0x7fc00000


def u(x):
    return np.asarray(x).astype(np.int64).astype(U)


def i64(x):
    return x.astype(np.int64)


def full(x):
    return np.full(32, x & 0xffffffff, U)


def clz(x):
    """Leading zeros of a 32-bit value held in int64. 32 for zero."""
    return 32 - np.frexp(x.astype(np.float64))[1].astype(np.int64)


def mad(a, b, c):
    """a * b + c in one rounding of a product that was cut to 27 bits (VectorUnitMAD.md)."""
    a, b, c = i64(a), i64(b), i64(c)
    ea, eb, ec = a >> 23 & 255, b >> 23 & 255, c >> 23 & 255
    ma, mb, mc = a & 0x7fffffff, b & 0x7fffffff, c & 0x7fffffff
    az, bz, cz = ea == 0, eb == 0, ec == 0
    ai, bi, ci = ma == INF, mb == INF, mc == INF
    msign, csign = (a ^ b) >> 31 & 1, c >> 31 & 1
    raw = ea + eb - 127
    mz = az | bz | (raw < 0)
    me = np.where(mz, 0, np.minimum(raw, 255))
    mulnan = (ma > INF) | (mb > INF) | (az & bi) | (ai & bz)
    mulinf = ai | bi | (me == 255)
    nan = mulnan | (mc > INF) | ((ai | bi) & ci & (msign != csign))
    inf = ((mulinf & ~mulnan) | ci) & ~nan
    infsign = np.where(ci, csign, msign)
    zero = mz & cz
    top = np.maximum(me, ec)
    ms, cs = top - me, top - ec
    ms = np.where(mz | (ms >= 32), 31, ms)
    cs = np.where(cs >= 32, 31, cs)
    fa, fb, fc = (np.where(z, 0, 0x800000 | (x & 0x7fffff)) for z, x in ((az, a), (bz, b), (cz, c)))
    prod = fa * fb
    cut = (prod >> 21) << 1 | ((prod & 0x1fffff) != 0)
    pad = fc << 3
    am, ac = cut >> ms, pad >> cs
    am |= ((cut & ((1 << ms) - 1)) != 0) & (am != 0)
    ac |= ((pad & ((1 << cs) - 1)) != 0) & (ac != 0)
    s = np.where(msign, -am, am) + np.where(csign, -ac, ac)
    neg, mag = s < 0, np.abs(s)
    sl = np.where(mag == 0, 0, clz(mag) - 3)
    sub = top + 2 == sl
    norm = mag << np.where(sub, sl - 1, sl) & 0x1fffffff
    r = (norm >> 5) + ((norm >> 4 & 1) & ((norm & 0x2f) != 0))
    e = top + 2 - sl + np.where(sub, r >> 23, r >> 24) % 2
    az_ = mag == 0
    over = (e >= 255) & ~az_ & ~zero
    fe = np.where((e < 0) | az_ | zero, 0, np.minimum(e, 255))
    man = np.where((fe == 0) | inf | over, 0, r & 0x7fffff)
    man = np.where(nan, 0x400000, man)
    sign = np.where(nan, 0, np.where(inf, infsign, np.where(az_, msign & csign, neg)))
    return u(sign << 31 | np.where(nan | inf, 255, fe) << 23 | man)


def add(a, b):
    return mad(full(ONE), a, b)


def mul(a, b):
    return mad(a, b, full(0))


def order(x):
    """Sign and magnitude, or a float, to a number that orders the same: -NaN < -inf < -0 < +0 < inf < NaN (SFPGT.md)."""
    return np.where(x & SIGN, x ^ 0x7fffffff, x).astype(U).view(I)


def smaller(c, d):
    return order(c) < order(d)


def swaps(vc, vd, vd_gets_min):
    """Which lanes SFPSWAP exchanges, in its minimum and maximum modes (SFPSWAP.md)."""
    s = smaller(vc, vd) | ((vc == vd) & (vc >> 31 == 1))
    return s == vd_gets_min


def shift(x, amount, arithmetic):
    """Left for amounts of 0 and up, right below 0. Only the low five bits of the distance count (SFPSHFT.md)."""
    n = amount.view(I).astype(np.int64)
    left, right = (n & 31).astype(U), (-n & 31).astype(U)
    r = (x.view(I) >> right.view(I)).view(U) if arithmetic else x >> right
    return np.where(n >= 0, x << left, r)


def abs_(x, is_float):  # SFPABS.md
    if is_float:
        return np.where(x > 0xff800000, x, x & 0x7fffffff).astype(U)
    return np.where(x & SIGN, 0 - x, x).astype(U)


def lz(x, ignore_sign=False):  # SFPLZ.md
    return u(clz(i64(x & 0x7fffffff if ignore_sign else x)))


def exexp(x, biased):  # SFPEXEXP.md
    return (x >> 23 & 255) - U(0 if biased else 127)


def exman(x, hidden):  # SFPEXMAN.md
    return (x & 0x7fffff) + U(0x800000 if hidden else 0)


def setexp(x, e):  # SFPSETEXP.md
    return x & 0x807fffff | (e & 255) << 23


def setman(x, m):  # SFPSETMAN.md
    return x & 0xff800000 | m & 0x7fffff


def setsgn(x, s):
    """The sign is the lowest bit of s (SFPSETSGN.md)."""
    return x & 0x7fffffff | (s & 1) << 31


def divp2(x, imm, is_add):  # SFPDIVP2.md
    if not is_add:
        return setexp(x, full(imm))
    e = x >> 23 & 255
    return np.where(e == 255, x, setexp(x, e + U(imm & 255))).astype(U)


def cast(x, mod):  # SFPCAST.md
    neg = x >> 31 == 1
    if mod == 2:
        return np.where(neg, 0 - x, x).astype(U)
    if mod == 3:
        return np.where(neg, SIGN | (0 - x), x).astype(U)
    if mod != 0:
        raise NotImplementedError('SFPCAST with random rounding')
    m = i64(x & 0x7fffffff)
    n = np.where(m == 0, 157, clz(m))
    norm = m << (n & 31) & 0xffffffff
    return u((neg.astype(np.int64) << 31) + ((157 - n) << 23) + (norm >> 8) + ((norm >> 7 & 1) & ((norm & 0x17f) != 0)))


def stochrnd(x, mod, rnd, scale=None):
    """rnd: 0 to nearest, ties away from zero; 2 towards zero (SFPSTOCHRND.md, the Wormhole and Blackhole branch)."""
    bits = {0: 0x400000, 2: 0x7fffff}[rnd]
    c = i64(x)
    e, man, sign = c >> 23 & 255, c & 0x7fffff, c & SIGN
    if mod in (0, 1):
        cut = 13 if mod == 0 else 16
        low = c & ((1 << cut) - 1)
        r = c - low + np.where(low >= bits >> (23 - cut), 1 << cut, 0)
        return u(np.where(e == 0, 0, np.where(e == 255, c & 0xff800000, r)))
    if mod in (4, 5):
        n = i64(scale) & 31
        m = (c & 0x7fffffff) << 23 >> n
        m = np.where(c != 0, (m >> 23) + ((m & 0x7fffff) >= bits), m)
        return u(np.minimum(m, 255)) if mod == 4 else u(np.where(m == 0, 0, sign) + np.minimum(m, 127))
    top, signed = {2: (255, 0), 3: (127, 1), 6: (65535, 0), 7: (32767, 1)}[mod]
    x_ = e - 127
    m = 0x800000 | man
    s = np.clip(x_, -31, 16)
    m = np.where(s >= 0, m << np.maximum(s, 0), m >> np.maximum(-s, 0))
    m = np.minimum((m >> 23) + ((m & 0x7fffff) >= bits), top)
    m = np.where(x_ >= 16, top, np.where(x_ < -1, 0, m))
    return u(np.where(signed & (m != 0), sign, 0) + m)


def mul24(a, b, upper):  # SFPMUL24.md
    p = i64(a & 0x7fffff) * i64(b & 0x7fffff)
    return u(p >> 23 if upper else p & 0x7fffff)


@functools.lru_cache(None)
def tables():
    t = [np.array([int(v) for v in re.findall(r'\d+', b)], U) for b in
         re.findall(r'LUT\[\d+\] = \{(.*?)\}', open(f'{DOCS}/SFPARECIP.md').read(), re.S)]
    assert [len(x) for x in t] == [128, 896], 'SFPARECIP.md changed'
    return t


def recip(x):
    r = (U(253) - (x >> 23)) << 23 | tables()[0][x >> 16 & 127] << 16
    return np.where(x < 0x800000, INF, np.where(x < 0x7e800000, r, 0)).astype(U)


def exp(x):
    t = tables()[1][np.clip(i64(x >> 16) - 0x3c80, 0, 895)] << 16
    low = x & 0xffff
    return np.select([x < 0x800000, x < 0x3c800000, x < 0x3f320000, x < 0x40000000],
                     [full(ONE), 0x3f810000 | low, 0x3f800000 | t | low, 0x40000000 | t | low], 0x40800000 | low).astype(U)


def arecip(b, x, mod):  # SFPARECIP.md
    sign, m = x & SIGN, x & 0x7fffffff
    if mod == 0:
        return sign | recip(m)
    if mod == 1:
        return np.where(b >> 31 == 1, recip(m), x).astype(U)
    return sign | exp(m)


def lut8(x):  # SFPLUT.md
    return np.where(x == 0xff, 0, (x >> 7) << 31 | (U(127) - (x >> 4 & 7)) << 23 | (x & 15) << 19).astype(U)


def lut16(x):  # SFPLUTFP32.md
    e = x >> 10 & 31
    return (x >> 15) << 31 | np.where(e == 31, 0, e + 112).astype(U) << 23 | (x & 1023) << 13


def lut(l, mod):
    """SFPLUT: l is L0 to L3."""
    b = l[3] & 0x7fffffff
    k = np.where(b < ONE, l[0], np.where(b < 0x40000000, l[1], l[2])).astype(U)
    d = mad(lut8(k >> 8 & 255), b, lut8(k & 255))
    return d & 0x7fffffff | l[3] & SIGN if mod & 4 else d


def lutfp32(l, mod):
    """SFPLUTFP32: l is L0 to L7, of which it reads L0 to L6."""
    b = l[3] & 0x7fffffff
    n = np.where(b < ONE, 0, np.where(b < 0x40000000, 1, 2))
    ka, kc = np.choose(n, l[0:3]).astype(U), np.choose(n, l[4:7]).astype(U)
    if mod & 10 == 10:
        a, c = lut16(ka >> 16), lut16(ka & 0xffff)
    elif mod & 2:
        cut = 0x40800000 if mod & 3 == 3 else 0x40400000
        j = np.select([b < 0x3f000000, b < ONE, b < 0x3fc00000, b < 0x40000000, b < cut], [0, 16, 0, 16, 0], 16).astype(U)
        a, c = lut16(ka >> j & 0xffff), lut16(kc >> j & 0xffff)
    else:
        a, c = ka, kc
    d = mad(a, b, c)
    return d & 0x7fffffff | l[3] & SIGN if mod & 4 else d


def raw(x):
    """32 bits written to Dst as they are, seen by everything that reads Dst as FP32 or INT32: Dst keeps the exponent of a 32-bit value
    below the upper mantissa bits, so the upper half comes back in another order (DstDecodeFP32 in Dst.md)."""
    return x & 0x8000ffff | (x >> 16 & 255) << 23 | (x >> 24 & 127) << 16


def flush(x):
    """A denormal becomes a zero of its sign (SFPSTORE.md, ToFP32)."""
    return np.where(x & 0x7f800000, x, x & SIGN).astype(U)
