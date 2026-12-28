// HAZ-085: a scalar instruction writes a register, then RDCFG writes the same one. Does the scalar unit's value land last? RDCFG.md:59
// Results as in haz_084: SETDMAREG first (the documents disagree about it), then MULDMAREG (the control).
// "Old" means that the register holds the scalar instruction's value at the end.
#include "v3.h"
#ifndef STATE
#define STATE 0
#endif
template <int W, int G> static Count tries() {
    Count c;
    for (int i = 0; i < TRIES; i++) {
        unsigned want = 0x10000 + i, scalar = W ? 3 * 7 : 0x5A5A;
        ckernel::get_cfg_pointer()[CFG] = want;
        gpr(G1, 0); gpr(G3, 3); gpr(G2, 7);
        ckernel::tensix_sync();
        before<STATE>();
        if constexpr (W) { TTI_MULDMAREG(0, G1, G2, G3); } else { TTI_SETDMAREG(0, 0x5A5A, 0, 2 * G1); }
        if constexpr (G < 4) gap<G>(); else TTI_STALLWAIT(ckernel::p_stall::STALL_CFG, ckernel::p_stall::THCON);
        TTI_RDCFG(G1, CFG);
        ckernel::tensix_sync();
        note(c, ckernel::regfile[G1], want, W ? scalar : (want & 0xffff0000) | scalar);
    }
    return c;
}
template <int W> static void writer(int k) {
    report(k, tries<W, 0>()); report(k + 2, tries<W, 1>()); report(k + 4, tries<W, 2>()); report(k + 6, tries<W, 3>()); report(k + 8, tries<W, 4>());
}
void program() { Restore r; writer<0>(0); writer<1>(10); }
