// HAZ-083 with the other two threads at work. RDCFG, then ADDDMAREG that reads the register and writes it, as matrix multiply has it.
#include "pairs.h"
struct P {
    static constexpr int LENGTH = 2;
    INLINE void before(int i) { cfg_set(0x10000 + i); gpr(G1, 0x40000000 + i); gpr(G3, 3); }
    INLINE void first() { TTI_RDCFG(G1, CFG); }
    INLINE void second() {
        TTI_ADDDMAREG(0, G1, G1, G3);
    }
    INLINE void check(Count &c, int i) { note(c, ckernel::regfile[G1], 0x10003 + i, 0x40000003 + i); }
};
ALL_MODES(P)
