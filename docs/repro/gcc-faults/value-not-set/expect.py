"""What the program means: the second value. 0.0 in every lane."""
import numpy as np
EXPECT = {"branch_not_taken": lambda x: {32: np.zeros(32, np.uint32)}}
