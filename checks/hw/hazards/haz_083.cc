// HAZ-083: RDCFG, then a scalar instruction that reads the register. Does it see the old value? RDCFG.md:58
// Results: for each of 4 states of the units, 0 to 3 NOPs between, then with the STALLWAIT: two vectors (old, other). 40 vectors do not
// fit, so states 0 and 3 come first here and 1 and 2 in haz_083b.
#include "v3.h"
#ifndef STATES
#define STATES 0, 3
#endif
template <int C, int G> static Count tries() {
    Count c;
    for (int i = 0; i < TRIES; i++) {
        unsigned want = 0x10000 + i, old = 0x40000000 + i;
        ckernel::get_cfg_pointer()[CFG] = want;
        gpr(G1, old); gpr(G3, 3);
        ckernel::tensix_sync();
        before<C>();
        TTI_RDCFG(G1, CFG);
        if constexpr (G < 4) gap<G>(); else TTI_STALLWAIT(ckernel::p_stall::STALL_THCON, ckernel::p_stall::CFGEXU);
        TTI_ADDDMAREG(0, G2, G3, G1);
        ckernel::tensix_sync();
        note(c, ckernel::regfile[G2], want + 3, old + 3);
    }
    return c;
}
template <int C> static void state(int k) {
    report(k, tries<C, 0>()); report(k + 2, tries<C, 1>()); report(k + 4, tries<C, 2>()); report(k + 6, tries<C, 3>()); report(k + 8, tries<C, 4>());
}
template <int A, int B> static void both() { state<A>(0); state<B>(10); }
void program() { Restore r; both<STATES>(); }
