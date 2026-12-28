"""What the programs mean. SFPCONFIG copies lanes 0 to 7 to all four rows (SFPCONFIG.md:39-47)."""
import numpy as np


def rows(v):
    return np.tile(v[:8], 4)


def each(x):    # iteration i reads what iteration i - 1 has written
    k = [rows(x[0])] + [rows(x[8 + i]) for i in range(4)]
    return {32 + i: x[1 + i] ^ k[i] for i in range(4)} | {48 + i: k[i + 1] for i in range(4)}


EXPECT = {'unrolled': each}
