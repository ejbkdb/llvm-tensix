"""What the programs in this folder mean, worked out without a compiler. GCC gets each of them wrong. Input x: 32 vectors of 32 lanes."""
import numpy as np


def neg(v):
    return v.view(np.int32) < 0


def first_set_nested(x):
    a, b, c = map(neg, x[:3])
    return {32: np.where(a, np.where(b, 7, 0), 9), 33: np.where(a & c, 9, np.where(a & b, 7, 0)), 34: np.where(a, np.where(b, 7, 0), 9)}


def loop_v_and(x):
    a, b, c = map(neg, x[:3])
    kept = np.where(a & b, x[1], x[2])
    return {32: kept, 33: kept, 34: np.where(a, np.where(c, x[1], x[0]), 0)}


EXPECT = {f.__name__: f for f in (first_set_nested, loop_v_and)}
