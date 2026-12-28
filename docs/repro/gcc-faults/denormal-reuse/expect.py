"""What the chip does: SFPSTORE as F32 turns a denormal into a zero with the same sign (SFPSTORE.md, note on MOD0_FMT_FP32). All else is a copy."""
import numpy as np


def flushed(x):
    v = x[11]
    return {63: np.where(v & 0x7f800000, v, v & 0x80000000).astype(np.uint32)}


def same(x):
    return {63: x[11]}


EXPECT = {'store_f32_load_f32': flushed, 'store_f32_load_u32': flushed, 'store_u32_load_f32': same, 'store_u32_load_u32': same}
