"""What the programs mean. FND-060: GCC 7.67.0 is wrong in nested_le and elseif_le, and right in elseif_else, which has a v_else.
Both values are cut to -3 to 4: the smallest integer counts as greater than 0, because the chip looks at the sign of 0 - x (spec/masks.md)."""
import numpy as np


def small(w):
    return (w & 7).astype(np.int32) - 3


def nested(x):
    a, b = small(x[0]), small(x[1])
    return np.where((b < 0) & (a <= 0), 1, 3).astype(np.uint32)


def arms(x, other):
    a, b = small(x[0]), small(x[1])
    return np.where(b < 0, 2, np.where(a <= 0, 1, other)).astype(np.uint32)


EXPECT = {'nested_le': lambda x: {32: nested(x)},
          'elseif_le': lambda x: {32: arms(x, 3)},
          'elseif_else': lambda x: {32: arms(x, 7)}}
