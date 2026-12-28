// HAZ-088: SETC16 selects the other configuration state, and an instruction that RISC-V pushes in the same cycle still uses the old one. SETC16.md:66-68
// RDCFG reads a word that differs in the two states. Result vectors: 4 for each distance, one for each place of the SETC16 in its group of four words:
// 0, 1, 2, 3 NOPs between, then one RISC-V instruction between. The row asks for one of the last two.
#include "v3.h"
template <int AT, int D> static Count run() {
    using namespace ckernel;
    Count c;
    volatile unsigned *zero = (volatile unsigned *)TENSIX_CFG_BASE, *one = zero + CFG_STATE_SIZE * 4;
    const unsigned was[2] = {zero[CFG], one[CFG]};
    for (int i = 0; i < TRIES; i++) {
        const unsigned old = 0x100 + i, want = 0x80000 + i;
        zero[CFG] = old; one[CFG] = want;
        while (zero[CFG] != old || one[CFG] != want) {}
        gpr(G2, 7);
        tensix_sync();
        asm volatile(".balign 16");
        gap<AT>();
        TTI_SETC16(CFG_STATE_ID_StateID_ADDR32, 1);
        if constexpr (D == 4) { asm volatile("addi x0, x0, 0"); } else { gap<D>(); }
        TTI_RDCFG(G2, CFG);
        TTI_NOP; TTI_NOP; TTI_NOP; TTI_NOP;
        TTI_SETC16(CFG_STATE_ID_StateID_ADDR32, 0);
        asm volatile("addi x0, x0, 0");
        TTI_NOP;
        tensix_sync();
        note(c, regfile[G2], want, old);
    }
    zero[CFG] = was[0]; one[CFG] = was[1];
    return c;
}
template <int D> static void places() { pack(4 * D, run<0, D>()); pack(4 * D + 1, run<1, D>()); pack(4 * D + 2, run<2, D>()); pack(4 * D + 3, run<3, D>()); }
void program() { places<0>(); places<1>(); places<2>(); places<3>(); places<4>(); }
