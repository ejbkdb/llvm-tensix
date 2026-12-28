"""What the source of each program means. GCC 7.94.0 is known to get some of them wrong. Input x: 32 vectors of 32 lanes."""
import numpy as np

FILL = (np.arange(1024, dtype=np.uint32) | 0xA5A50000).reshape(32, 32)  # what V3 puts into dst_reg[32..63] first


def and_or(x):
    s, h = x[3].astype(np.int32), x[4].astype(np.int32)
    return {32: np.where((s < 0) & ((h < 0) | (s == -9)), 100, 7).astype(np.uint32)}


def call_in_if(x):
    a, b = x[0].astype(np.int32), x[4].astype(np.int32)
    return {32: np.where(a < 0, x[0], 7), 33: np.where((a < 0) & (b < 0), x[4], FILL[1])}


def stale_load(x):
    # The instruction written as a number moves the row counter by 2, one vector, so the load reads dst_reg[33], which nobody wrote.
    # The store behind it still goes through the moved counter: put(3) lands in dst_reg[36].
    return {32: x[0], 36: FILL[1]}


def replay_slots(x):
    # The last line plays slots 0 to 3 again: b into dst_reg[32..35]. Both recordings are made without executing (third argument 0), and
    # slots 8 to 11 are never played, so dst_reg[48..51] keep what was there.
    return {32 + k: x[1] for k in range(4)} | {36: x[0], 37: x[1], 38: x[0], 39: x[1]} | {48 + k: FILL[16 + k] for k in range(4)}


EXPECT = {'and_or_fault': and_or, 'and_or_plain': and_or, 'call_in_if': call_in_if, 'stale_load': stale_load,
          'replay_slots': replay_slots}
