import numpy as np
EXPECT = {'exp_loop': lambda x: {48 + k: np.zeros(32, np.int32) for k in range(8)}}
