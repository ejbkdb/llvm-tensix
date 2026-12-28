"""What each card program means by the instruction documents. Input x: 32 vectors of 32 lanes. Keys are dst_reg numbers."""
import numpy as np

FILL = (np.arange(1024, dtype=np.uint32) | 0xA5A50000).reshape(32, 32)  # what V3 puts into dst_reg[32..63] first


def small(v):
    return ((v & 255).astype(np.int32) ^ 128) - 128


def bits(v):
    return np.asarray(v, np.float32).view(np.uint32)


def stack_mask(x):
    on = x[1] >> 31 == 1
    return {32: x[0], 33: np.where(on, x[0], FILL[1]), 34: x[2], 35: np.where(on, x[2], x[3])}


def stack_push(x):
    return {32: x[0], 33: x[1], 34: x[2], 36: x[2], 37: x[1], 38: x[0]}


def stack_dst16(x):
    return {40: x[0], 41: x[2] & 0xffff}


def stack_rows16(x):
    # Dst holds the exponent of a 16-bit float in its low byte (Dst.md, DstEncodeBF16): 1.5 is 0x3fc0 and lies there as 0x407f.
    hi = x[0] >> 16
    return {40: np.full(32, 0x407f, np.uint32), 41: hi & 0x8000 | (hi & 127) << 8 | hi >> 7 & 255, 42: x[0] & 0xffff}


def macro_shift(x):
    return {i: x[i] >> 31 for i in range(8)}


def macro_mad(x):
    return {40 + i: bits(2.0 * small(x[i]) + small(x[8])) for i in range(8)}


def setman_imm(x):
    # As the document has the instruction. For 36 to 38 SFPI was asked for a mantissa of 1, 2 and 0xfff: see FND-035.
    return {32 + k: x[0] & 0xff800000 | i << 11 for k, i in enumerate((1, 2, 0x800, 0xfff, 1, 2, 0xfff, 0))}


EXPECT = {f.__name__: f for f in (stack_mask, stack_push, stack_dst16, stack_rows16, macro_shift, macro_mad, setman_imm)}
