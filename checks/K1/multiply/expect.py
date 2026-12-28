"""What multiply.cc means. Input: whole numbers from multiply.in, so that every product is exact."""
import numpy as np

EXPECT = {'multiply': lambda x: {
    # SFPMUL is a * b + 0, so that a product is never -0.
    32: (x[0].view(np.float32) * x[1].view(np.float32) + np.float32(0)).view(np.uint32)}}
