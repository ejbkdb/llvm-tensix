"""What the programs mean: a * a + a, and each lane gets the one to its left, inside its row of eight (SFPSHFT2.md, SUBVEC_SHFLROR1). a is a small whole number, so the
sum is exact."""
import numpy as np


def f(x):
    a = x[0].astype('<u4').view('<f4')
    return {32: np.roll((a * a + a).reshape(4, 8), 1, 1).reshape(32).astype('<f4').view('<u4')}


EXPECT = {n: f for n in ('inlined', 'called', 'counted', 'named')}
