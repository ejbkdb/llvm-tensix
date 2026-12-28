"""What the program means: `old` is the value from before the change. SFPCONFIG copies lanes 0 to 7 to all four rows (SFPCONFIG.md:39-47)."""
import numpy as np


def rows(v):
    return np.tile(v[:8], 4)


EXPECT = {'save_and_change': lambda x: {32: rows(x[0]), 33: rows(x[1])}}
