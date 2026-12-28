"""What each hand-written program means, worked out without any compiler for the card. Input x: 32 vectors of 32 lanes."""
import numpy as np


def i(v):
    return v.view(np.int32)


def small(v):
    return ((v & 255).astype(np.int32) ^ 128) - 128


def f(v):
    return np.asarray(v, np.float32).view(np.uint32)


def u(v):
    return np.asarray(v).astype(np.int64).astype(np.uint32)


def out(*v):
    return {32 + k: w for k, w in enumerate(v)}


def nested6(x):
    b = [(x[0] >> k & 1) == 1 for k in range(6)]
    r = np.zeros(32, int)
    on = b[0]
    r += on * 1
    on = on & b[1]
    r += on * 2
    on = on & b[2]
    r += on * 4
    r += (on & ~b[3]) * 128
    on = on & b[3]
    r += on * 8
    on = on & b[4]
    r += on * 16
    r += np.where(on, np.where(b[5], 32, 64), 0)
    return out(u(r))


def nested3(x):
    a, b, c = i(x[0]) < 0, i(x[1]) < 0, i(x[2]) < 0
    return out(u(np.where(a, np.where(b, np.where(c, 3, 4) + 10, 1) + 100, -1)))


def and_or(x):
    a, b, c = i(x[0]) < 0, i(x[1]) < 0, i(x[2]) < 0
    return out(u(a & b), u(np.where(a | (b & ~c), 1, 2)), u(~(a | b)))


def if_in_loop(x):
    last = np.full(32, -1, np.int64)
    for k in range(8):
        last = np.where(i(x[k]) < 0, last, i(x[k]))
    return out(u((i(x[:8]) < 0).sum(0)), u(last))


def live8(x):
    a, b, c, d, e, g, h, j = (x[k].copy() for k in range(8))
    a = a + b; b = b ^ c; c = c + d; d = d ^ e; e = e + g; g = g ^ h; h = h + j; j = j ^ a
    return out(a, b, c, d, e, g, h, j)


def elseif(x):
    a = (x[0] & 7).astype(int)
    return out(u(np.where(a == 0, 1, np.where(a == 1, 2, np.where(a < 4, 100 + a, -a)))))


def compares(x):
    a, b, g = (x[0] & 3).astype(int), (x[1] & 3).astype(int), small(x[2])
    return out(u((a == b) * 1 + (a != b) * 2 + (a < b) * 4 + (a >= b) * 8 + (a > 1) * 16 + (a <= 1) * 32 + (g == 0) * 64 +
                 (g > 0) * 128 + (g <= 3) * 256))


def float_fields(x):
    a = f(small(x[0]) + 1000)
    return out((a >> 23 & 255) - 127, a & 0x807fffff | 127 << 23, a | 1 << 31, f(np.abs(small(x[1]))), a & 0x7fffff)


def transpose(x):
    return out(*(w for q in (x[:4], x[4:8]) for w in q.reshape(4, 4, 8).transpose(1, 0, 2).reshape(4, 32)))


def half_load(x):
    """A half load reads the upper 16 bits of a cell as Dst holds them: the sign, 7 bits of mantissa, 8 bits of exponent."""
    def upper(v):
        return v >> 31 << 15 | (v >> 16 & 0x7f) << 8 | v >> 23 & 0xff
    low, high = np.uint32(0xffff), np.uint32(0xffff0000)
    return out(x[0] & high | upper(x[1]), x[0] & low | upper(x[1]) << 16, x[0], upper(x[1]) << 16 | upper(x[0]))


def negate(v):
    return v ^ np.uint32(1 << 31)


EXPECT = {
    'copy_int': lambda x: out(*x[:8]),
    'add_mul': lambda x: out(f(small(x[0]) + small(x[1])), f(small(x[0]).astype(np.float32) * small(x[1]).astype(np.float32) + np.float32(0)),  # SFPMUL is a * b + 0
                             f(small(x[0]) - small(x[1])), negate(f(small(x[0])))),
    # In floats, not integers: a negative number times zero, minus zero, is -0 (VectorUnitMAD.md: a zero is -0 if the product
    # and c are both negative).
    'mad': lambda x: out(*(f(v) for v in (lambda a, b, c: (a * b + c, a * b - c, c - a * b))(*(np.float32(small(v)) for v in x[:3])))),
    'const_float': lambda x: out(f(small(x[0]) * 0.5 + 3.25), f(small(x[0]) + 1048577), f(np.full(32, -0.3333333432674408)),
                                 negate(f(small(x[0])))),
    'int_arith': lambda x: out(x[0] + x[1], x[0] - x[1], x[0] + np.uint32(1000), x[0] - np.uint32(5), x[0] + np.uint32(123456789)),
    'bits': lambda x: out(x[0] & x[1], x[0] | x[1], x[0] ^ x[1], ~x[0], x[0] & 0xff00ff00 | x[1] & 0x00ff00ff),
    'shifts': lambda x: out(x[0] << 7, x[0] >> 9, x[0] << (x[1] & 31), x[0] >> (x[1] & 31), u(i(x[0]) >> 4)),
    'if_only': lambda x: out(np.where(i(x[0]) < 0, x[0] + np.uint32(1), x[1])),
    'if_else': lambda x: out(np.where(i(x[0]) >= 0, x[0] + np.uint32(7), x[0] - np.uint32(7)), x[0]),
    'elseif': elseif,
    'nested3': nested3,
    'and_or': and_or,
    'nested6': nested6,
    'loop_in_if': lambda x: out(np.where(i(x[0]) < 0, x[1:6].sum(0, dtype=np.uint32), x[0])),
    'if_in_loop': if_in_loop,
    'live8': live8,
    'min_max': lambda x: out(f(small(x[0]) * small(x[1]) + np.minimum(small(x[1]), 0)), f(np.maximum(small(x[0]), small(x[1]))), x[3], x[2]),
    'float_fields': float_fields,
    'compares': compares,
    'transpose': transpose,
    'half_load': half_load,
}
