"""What the programs mean. SFPCONFIG copies lanes 0 to 7 to all four rows (SFPCONFIG.md:39-47)."""
import numpy as np


def rows(v):
    return np.tile(v[:8], 4)


def each(x):    # iteration i reads what iteration i - 1 has written
    k = [rows(x[0])] + [rows(x[8 + i]) for i in range(4)]
    return {32 + i: x[1 + i] ^ k[i] for i in range(4)} | {48 + i: k[i + 1] for i in range(4)}


def first(x):   # every iteration uses the value from before the loop
    return {32 + i: x[1 + i] ^ rows(x[0]) for i in range(4)} | {48 + i: rows(x[8 + i]) for i in range(4)}


EXPECT = {n: each for n in ('in_loop', 'in_loop_replay', 'saved', 'saved_replay', 'saved_unrolled')} | {
    n: first for n in ('before_loop', 'before_loop_replay')}
