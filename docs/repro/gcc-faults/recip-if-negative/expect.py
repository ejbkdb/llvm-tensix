"""What the programs mean: |1/x|, as the chip approximates it, where x is negative, and x elsewhere. The approximation is the one in SFPARECIP.md, table and all.
The program ends with a store as F32, which turns a denormal into a zero with the same sign (SFPSTORE.md, note on MOD0_FMT_FP32), so an x that is one comes out as 0."""
import numpy as np
LUT = np.array([
    127, 125, 123, 121, 119, 117, 116, 114, 112, 110, 109, 107, 105, 104, 102, 100, 99, 97, 96, 94, 93, 91, 90, 88,
    87, 85, 84, 83, 81, 80, 79, 77, 76, 75, 74, 72, 71, 70, 69, 68, 66, 65, 64, 63, 62, 61, 60, 59,
    58, 57, 56, 55, 54, 53, 52, 51, 50, 49, 48, 47, 46, 45, 44, 43, 42, 41, 40, 40, 39, 38, 37, 36,
    35, 35, 34, 33, 32, 31, 31, 30, 29, 28, 28, 27, 26, 25, 25, 24, 23, 23, 22, 21, 21, 20, 19, 19,
    18, 17, 17, 16, 15, 15, 14, 14, 13, 12, 12, 11, 11, 10, 9, 9, 8, 8, 7, 7, 6, 5, 5, 4,
    4, 3, 3, 2, 2, 1, 1, 0,
], np.uint32)


def recip_if_negative(x):
    x = x.astype(np.uint32)
    m = x & 0x7fffffff
    r = ((253 - (m >> 23)) << 23) | LUT[m >> 16 & 127] << 16
    r = np.where(m < 0x00800000, 0x7f800000, np.where(m < 0x7e800000, r, 0))
    out = np.where(x >> 31, r, x)
    return np.where(out & 0x7f800000, out, out & 0x80000000).astype(np.uint32)


EXPECT = {'program': lambda x: {20: recip_if_negative(x[1])},
          'alone': lambda x: {20: recip_if_negative(x[1])}}
