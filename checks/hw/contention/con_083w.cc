// HAZ-083 with the other two threads at work. RDCFG, then WRCFG of the register to another word.
#include "pairs.h"
struct P {
    static constexpr int LENGTH = 3;
    INLINE void before(int i) { cfg_set(0x10000 + i); gpr(G1, 0x40000000 + i); }
    INLINE void first() { TTI_RDCFG(G1, CFG); }
    INLINE void second() {
        TTI_WRCFG(G1, 0, CFG2); TTI_NOP;
    }
    INLINE void check(Count &c, int i) { note(c, cfg2_now(), 0x10000 + i, 0x40000000 + i); }
};
ALL_MODES(P)
