// HAZ-084: a scalar instruction writes a register, then WRCFG reads it. Does WRCFG take the old value? ScalarUnit.md:11, SETDMAREG.md:55
// Results: for SETDMAREG, then MULDMAREG as the writer: 0 to 3 NOPs between, then with the STALLWAIT, two vectors each (old, other).
// The multiplication is the control: it is slow, so if nothing is seen there the program cannot see the hazard at all.
#include "v3.h"
#ifndef STATE
#define STATE 0
#endif
template <int W, int G> static Count tries() {
    Count c;
    for (int i = 0; i < TRIES; i++) {
        unsigned want = W ? 3 * 7 : 0x5A5A, old = 0x8000 + (i & 0xfff);
        ckernel::get_cfg_pointer()[CFG] = 0;
        gpr(G1, old); gpr(G3, 3); gpr(G2, 7);
        ckernel::tensix_sync();
        before<STATE>();
        if constexpr (W) { TTI_MULDMAREG(0, G1, G2, G3); } else { TTI_SETDMAREG(0, 0x5A5A, 0, 2 * G1); }
        if constexpr (G < 4) gap<G>(); else TTI_STALLWAIT(ckernel::p_stall::STALL_CFG, ckernel::p_stall::THCON);
        TTI_WRCFG(G1, 0, CFG);
        TTI_NOP;
        ckernel::tensix_sync();
        note(c, ckernel::get_cfg_pointer()[CFG], want, old);
    }
    return c;
}
template <int W> static void writer(int k) {
    report(k, tries<W, 0>()); report(k + 2, tries<W, 1>()); report(k + 4, tries<W, 2>()); report(k + 6, tries<W, 3>()); report(k + 8, tries<W, 4>());
}
void program() { Restore r; writer<0>(0); writer<1>(10); }
