"""The answers of the programs in this folder, by hand from their source: little-endian words, bytes format 5, count 16, code 2, size 64."""
import numpy as np
EXPECT = {'store': lambda x: {32: np.full(32, 0x40021005, np.uint32)}, 'load': lambda x: {32: np.full(32, 0x40 + 256 * 0x10, np.uint32)}}
