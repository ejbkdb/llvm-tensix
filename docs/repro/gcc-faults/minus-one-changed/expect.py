"""What the programs mean. The inputs are cut to 1.0 to 1.99 in steps of 1/128, so every result is exact."""
import numpy as np


def small(w):
    return ((w & 0x7f0000) | 0x3f800000).astype(np.uint32).view(np.float32)


def bits(f):
    return np.broadcast_to(np.asarray(f, np.float32), 32).copy().view(np.uint32)


EXPECT = {'minus_one': lambda x: {32: bits(small(x[0]) - 1)},
          'store_minus_one': lambda x: {32: bits(-1)},
          'select_minus_one': lambda x: {32: bits(np.where(small(x[0]) < 1.5, -1, 3))},
          'product_minus_one': lambda x: {32: bits(small(x[0]) * small(x[1]) - 1)},
          'negated_one': lambda x: {32: bits(-1)},
          'zero_minus_one': lambda x: {32: bits(-1)},
          'read_register': lambda x: {32: bits(small(x[0]) * 2)},
          'less': lambda x: {32: bits(np.where(small(x[0]) < small(x[1]), 5, 3))}}
