"""What the programs mean. FND-062: GCC 7.76.0 drops the minus in negated, from_seven and added, and compared, which needs the difference of two constants. It is right in subtracted and in small."""
import numpy as np


def word(v):
    return np.broadcast_to(np.asarray(v, np.int64), 32).astype(np.uint32)


EXPECT = {'negated': lambda x: {32: word(-0x8000)},
          'from_seven': lambda x: {32: word(7 - 0x801)},
          'added': lambda x: {32: word(x[0].astype(np.int64) - 0x7fff)},
          'subtracted': lambda x: {32: word(x[0].astype(np.int64) - 0x7fff)},
          'compared': lambda x: {32: word(1), 33: word(1)},
          'small': lambda x: {32: word(-0x7ff)}}
