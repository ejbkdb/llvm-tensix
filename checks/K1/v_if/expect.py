"""What v_if.cc means: b becomes c ^ a where a is negative and stays elsewhere."""
import numpy as np


def v_if(x):
    a, b, c = x[:3]
    r = np.where(a >> 31 == 1, c ^ a, b)
    return {32: r, 33: b, 34: r ^ b}


EXPECT = {'v_if': v_if}
