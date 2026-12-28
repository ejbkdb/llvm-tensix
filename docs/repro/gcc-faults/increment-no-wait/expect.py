"""What the program means: a * b * b + a, and each lane gets the one to its left, inside its row of eight (SFPSHFT2.md, SUBVEC_SHFLROR1). a and b are small whole numbers, so
the products and sums are exact."""
import numpy as np


def f(x):
    a, b = (x[i].astype('<u4').view('<f4') for i in (0, 1))
    return {32: np.roll((a * b * b + a).reshape(4, 8), 1, 1).reshape(32).astype('<f4').view('<u4')}


EXPECT = {'increment': f}
