"""SFPSHFT2 modes 1 and 2 as GCC's builtins wire them: the parts are a, b, c, and d moved. SFPSHFT2.md moves L0, so d belongs in L0 and a to c in L1 to L3.
  checks/v3/run.py checks/hw/copy4 --expect checks/hw/copy4/expect.py --card [--cc <clang++>]       ttsim has neither mode"""
import numpy as np


def parts(x, last):
    return {32: x[0], 33: x[1], 34: x[2], 35: last}


EXPECT = {'chained': lambda x: parts(x, np.append(x[3][8:], np.zeros(8, np.uint32))),
          'rotated': lambda x: parts(x, np.roll(x[3].reshape(4, 8), 1, 1).reshape(32))}
