// HAZ-084 with the other two threads at work. SETDMAREG of both halves, then WRCFG, as cunpack_common.h:984-985 has it.
#include "pairs.h"
struct P {
    static constexpr int LENGTH = 4;
    INLINE void before(int i) { gpr(G1, 0x40000000 + i); }
    INLINE void first() { TTI_SETDMAREG(0, 0x2222, 0, LO_16(G1)); TTI_SETDMAREG(0, 0x1111, 0, HI_16(G1)); }
    INLINE void second() {
        TTI_WRCFG(G1, 0, CFG2); TTI_NOP;
    }
    INLINE void check(Count &c, int i) { note(c, cfg2_now(), 0x11112222, 0x40000000 + i); }
};
ALL_MODES(P)
