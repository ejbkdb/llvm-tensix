// HAZ-080: WRCFG, then an instruction of another unit that uses the word. WRCFG.md:59
// HAZ-081: the same after CFGSHIFTMASK. CFGSHIFTMASK.md:84
// HAZ-082: STREAMWRCFG, then RDCFG of the word, or WRCFG of the word, which can overtake it. STREAMWRCFG.md:40-44
// The word for the first two is ALU_ACC_CTRL. Its SFPU_Fp32_enabled decides whether SFPLOAD in mode 0 takes 32 bits from Dst or 16.
// Result vectors 0 to 11: WRCFG that sets the bit, WRCFG that clears it, CFGSHIFTMASK that sets it, each with 0 to 3 NOPs between; the value is
// the number of wrong tries in each lane. 12 to 17 and 18 to 23: STREAMWRCFG with RDCFG and WRCFG as in haz_087.cc.
#include "v3.h"
constexpr unsigned ALU = ALU_ACC_CTRL_SFPU_Fp32_enabled_ADDR32;
template <int W, int G> static void user(int k) {
    unsigned was = ckernel::get_cfg_pointer()[ALU], bit = ALU_ACC_CTRL_SFPU_Fp32_enabled_MASK, on = was | bit, off = was & ~bit;
    gpr(G1, W == 1 ? off : on); gpr(G2, W == 1 ? on : off);
    ckernel::get_cfg_pointer()[SCRATCH_SEC0_val_ADDR32] = bit;
    ckernel::tensix_sync();
    TTI_SFPLOADI(4, 2, 0);
    TTI_SFPLOADI(0, 0xA, 0x5678); TTI_SFPLOADI(0, 8, 0x3F81);
    STORE(0, RAW, 0);
    TTI_WRCFG(G1, 0, ALU); gap<3>(); SETTLE;
    LOAD(1, 0, 0);                                    // what the new setting gives
    for (int i = 0; i < TRIES; i++) {
        SETTLE; TTI_WRCFG(G2, 0, ALU); gap<3>();
        SETTLE;
        for (int j = 0; j < (i & 3); j++) TTI_NOP;
        if constexpr (W == 2) { TTI_CFGSHIFTMASK(1, 3, 31, 0, 0, ALU); } else { TTI_WRCFG(G1, 0, ALU); }
        gap<G>();
        LOAD(2, 0, 0);
        TTI_SFPXOR(0, 1, 2, 0);
        TTI_SFPSETCC(0, 2, 0, 2);
        TTI_SFPIADD(1, 4, 4, 5);
        ALL_ON;
    }
    SETTLE; gpr(G1, was); TTI_WRCFG(G1, 0, ALU); gap<3>();
    TT_SFPSTORE(4, RAW, ckernel::ADDR_MOD_7, ROW_OUT(k));
    SETTLE; ckernel::tensix_sync();
}
template <int W> static void word(int k) { user<W, 0>(k); user<W, 1>(k + 1); user<W, 2>(k + 2); user<W, 3>(k + 3); }
#ifndef TT_METAL_TTSIM
constexpr unsigned STREAM_REG = 2;   // any register of the stream that keeps its value
template <bool WRITE, int D> static Count stream() {
    Count c;
    auto cfg = ckernel::get_cfg_pointer();
    TTI_STREAMWRCFG(0, STREAM_REG, CFG); ckernel::tensix_sync();
    unsigned val = cfg[CFG];
    for (int i = 0; i < TRIES; i++) {
        unsigned old = ~val ^ (i & 0xff), mine = 0x6000 + i;
        cfg[CFG] = old; while (cfg[CFG] != old) {}
        gpr(G1, mine); gpr(G2, 0);
        ckernel::tensix_sync();
        TTI_STREAMWRCFG(0, STREAM_REG, CFG);
        if constexpr (D < 5) gap<NOPS[D]>(); else TTI_STALLWAIT(ckernel::p_stall::STALL_CFG, ckernel::p_stall::CFGEXU);
        if constexpr (WRITE) { TTI_WRCFG(G1, 0, CFG); } else { TTI_RDCFG(G2, CFG); }
        ckernel::tensix_sync(); gap<3>(); ckernel::tensix_sync();
        if constexpr (WRITE) note(c, cfg[CFG], mine, val); else note(c, ckernel::regfile[G2], val, old);
    }
    return c;
}
template <bool W> static void both(int k) {
    pack(k, stream<W, 0>()); pack(k + 1, stream<W, 1>()); pack(k + 2, stream<W, 2>()); pack(k + 3, stream<W, 3>()); pack(k + 4, stream<W, 4>()); pack(k + 5, stream<W, 5>());
}
#endif
void program() {
    Restore r;
    word<0>(0); word<1>(4);
#ifndef TT_METAL_TTSIM
    word<2>(8);                                       // the simulator has neither CFGSHIFTMASK nor STREAMWRCFG
    both<false>(12); both<true>(18);
#endif
}
