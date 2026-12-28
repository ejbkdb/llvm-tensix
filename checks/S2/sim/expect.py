"""What the rules in spec/masks.md say each program computes, worked out without a compiler. Input x: 32 vectors of 32 lanes."""
import numpy as np


def i(v):
    return v.view(np.int32)


def order(v):
    """MSK-021: -NaN < -infinity < ... < -0.0 < +0.0 < ... < +infinity < +NaN."""
    return np.where(i(v) < 0, i(v ^ 0x7fffffff), i(v)).astype(np.int64)


def neg(v):
    return i(v.astype(np.uint32)) < 0


def bits(*conds):
    return {32: sum(c.astype(np.uint32) << k for k, c in enumerate(conds))}


def float_order(x):
    a, b, z = order(x[0]), order(x[1]), np.int64(0)
    return bits(a > b, a <= b, a < b, a >= b, a == b, a != b, a < z, a >= z, a > z, a <= z, a == z, a >= b)


def int_order(x):
    a, b, z, seven = x[0], x[1], np.zeros(32, np.uint32), np.full(32, 7, np.uint32)
    lt, gt = neg(a - b), neg(b - a)
    return bits(gt, ~gt, lt, ~lt, a == b, a != b, neg(a), ~neg(a), neg(z - a), ~neg(z - a), lt, neg(seven - a))


def call_in_if(x):
    # callee starts under the caller's mask, so its load of b replaces a only where a < 0. It then leaves all lanes on, and the
    # caller's store, meant for a < 0 only, writes that register in every lane.
    return {32: np.where(i(x[0]) < 0, x[4], x[0])}


def and_or(x):
    # The compc inverts against the last push, all lanes on, so the lanes with a < 0 come back: on = not (a >= 0 and not (b < 0 or a == 5)).
    a, b = i(x[0]), i(x[1])
    low = neg(x[0] - np.uint32(9))
    gcc1 = ~((a >= 0) & ~((b < 0) | (a == 5)))
    gcc2 = ~((a >= 0) & (b < 0) & low)
    return {32: gcc1.astype(np.uint32), 33: gcc2.astype(np.uint32), 34: ((a >= 0) & ((b < 0) | (a == 5))).astype(np.uint32)}


def else_after_and(x):
    a, b = i(x[0]), i(x[1])
    s = np.where(((a < 0) | (b < 0)) & (a != -7), 1, np.where(~(neg(x[0] - np.uint32(5)) & neg(x[1] - np.uint32(5))), 2, 0))
    return {32: np.where((a < 0) & (b < 0), 1, 2), 33: s}


def chain8(x):
    a = x[0] & 15
    return {32: np.where(a <= 8, a, 50)}


def nest9(x):
    def one(a):
        r = 0
        for k in range(9):
            if a >> k & 1:
                return r + 256 + 16 * k
            r += 1
        return r + 16 * 9
    return {32: np.array([one(int(a) & 1023) for a in x[0]])}



def run_time(x):
    """PAS-synth_split: a shift by a number that comes from memory (3), one more in the second round of the loop."""
    return {32: x[0] << 3, 33: x[1] << 4, 34: (x[0] << 3) ^ (x[1] << 3), 35: x[2] + 3}


EXPECT = {f.__name__: f for f in (float_order, int_order, call_in_if, and_or, else_after_and, chain8, nest9, run_time)}
