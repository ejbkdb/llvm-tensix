"""x is 0, so the condition holds in every lane, and both are 1."""
import numpy as np
one = np.ones(32, np.uint32)
EXPECT = {'lost_copy': lambda x: {32: one, 33: one}}
