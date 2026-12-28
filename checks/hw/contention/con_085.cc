// HAZ-085 with the other two threads at work. SETDMAREG, then RDCFG of the same register. The old value is what SETDMAREG wrote.
#include "pairs.h"
struct P {
    static constexpr int LENGTH = 3;
    INLINE void before(int i) { cfg_set(0x10000 + i); gpr(G1, 0x40000000 + i); }
    INLINE void first() { TTI_SETDMAREG(0, 0x2222, 0, LO_16(G1)); TTI_SETDMAREG(0, 0x1111, 0, HI_16(G1)); }
    INLINE void second() {
        TTI_RDCFG(G1, CFG);
    }
    INLINE void check(Count &c, int i) { note(c, ckernel::regfile[G1], 0x10000 + i, 0x11112222); }
};
ALL_MODES(P)
