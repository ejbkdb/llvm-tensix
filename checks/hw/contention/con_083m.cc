// HAZ-083 with the other two threads at work. The whole address step of llk_unpack_AB_matmul.h:79-84: RDCFG, ADDDMAREG, STALLWAIT, WRCFG back, NOP.
#include "pairs.h"
struct P {
    static constexpr int LENGTH = 5;
    INLINE void before(int i) { cfg_set(0x10000 + i); gpr(G1, 0x40000000 + i); gpr(G3, 3); }
    INLINE void first() { TTI_RDCFG(G1, CFG); }
    INLINE void second() {
        TTI_ADDDMAREG(0, G1, G1, G3); TTI_STALLWAIT(ckernel::p_stall::STALL_CFG, ckernel::p_stall::THCON); TTI_WRCFG(G1, 0, CFG); TTI_NOP;
    }
    INLINE void check(Count &c, int i) { note(c, cfg_now(), 0x10003 + i, 0x40000003 + i); }
};
ALL_MODES(P)
