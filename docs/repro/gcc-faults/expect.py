import numpy as np
def f(x):
    s=x[3].astype(np.int64); h=x[4].astype(np.int64)
    s=np.where(s>=2**31,s-2**32,s); h=np.where(h>=2**31,h-2**32,h)
    return {32: np.where((s<0)&((h<0)|(s==-9)),100,7).astype(np.uint32)}
EXPECT={'and_or_fault':f,'and_or_plain':f}
