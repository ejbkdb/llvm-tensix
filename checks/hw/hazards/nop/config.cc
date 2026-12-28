// B: a write of the configuration that the unit itself holds back, and the instruction directly behind it that uses the word (HAZ-080, HAZ-081).
// The word is ALU_ACC_CTRL, as in haz_080.cc: its SFPU_Fp32_enabled decides whether SFPLOAD in mode 0 takes 32 bits from Dst or 16.
// HOLD stands directly in front of the write: 0 nothing, 1 WRCFG, 2 CFGSHIFTMASK, 3 RDCFG, 4 RMWCIB, 5 STREAMWRCFG, each of another word. Everything is replayed, so one
// instruction can start in each cycle. WHAT (from held.py): 0 WRCFG sets the bit, 1 WRCFG clears it, 2 CFGSHIFTMASK sets it.
// Result vector 4 * HOLD + GAP: wrong tries of 2,000 in each lane, with nothing, NOP, SFPNOP or a STALLWAIT that blocks the vector unit until the configuration unit is idle.
// Result vector 24 + HOLD: cycles for 100 replays of 16 times HOLD and the write. 30: the write and NOP.
#include "../v3.h"
constexpr unsigned ALU = ALU_ACC_CTRL_SFPU_Fp32_enabled_ADDR32, ZERO = SCRATCH_SEC0_val_ADDR32;
#ifdef TT_METAL_TTSIM              // the simulator lacks CFGSHIFTMASK, STREAMWRCFG and the scratch words
constexpr int HOLDS = 2;
constexpr unsigned OTHER = CFG;
#else
constexpr int HOLDS = 6;
constexpr unsigned OTHER = SCRATCH_SEC1_val_ADDR32;
#endif
static unsigned WAS;               // the word as V3's driver has set it
template <int H> INLINE void hold() {
    if constexpr (H == 1) { TTI_WRCFG(G3, 0, OTHER); }
#ifndef TT_METAL_TTSIM
    if constexpr (H == 2) { TTI_CFGSHIFTMASK(1, 3, 31, 0, 1, OTHER); }
    if constexpr (H == 3) { TTI_RDCFG(G4, OTHER); }
    if constexpr (H == 4) { TTI_RMWCIB0(0xff, 0x5a, OTHER); }
    if constexpr (H == 5) { TTI_STREAMWRCFG(0, 2, OTHER); }
#endif
}
INLINE void write() { if constexpr (WHAT == 2) { TTI_CFGSHIFTMASK(1, 3, 31, 0, 0, ALU); } else { TTI_WRCFG(G1, 0, ALU); } }
template <int G> INLINE void between() {
    if constexpr (G == 1) { TTI_NOP; }
    if constexpr (G == 2) { TTI_SFPNOP; }
    if constexpr (G == 3) { TTI_STALLWAIT(ckernel::p_stall::STALL_SFPU, ckernel::p_stall::CFGEXU); }
}
template <int H, int G> static void one() {
    constexpr int LEN = (H > 0) + 1 + (G > 0) + 1;
    TTI_SFPLOADI(4, 2, 0);
    SETTLE; TTI_REPLAY(0, LEN, 0, 1); hold<H>(); write(); between<G>(); LOAD(2, 0, 0);
    for (int i = 0; i < 2000; i++) {
        SETTLE; TTI_WRCFG(G2, 0, ALU); gap<3>();
        SETTLE;
        for (int j = 0; j < (i & 3); j++) TTI_NOP;
        TTI_REPLAY(0, LEN, 0, 0);
        TTI_SFPXOR(0, 1, 2, 0);
        TTI_SFPSETCC(0, 2, 0, 2);
        TTI_SFPIADD(1, 4, 4, 5);
        ALL_ON;
    }
    SETTLE; gpr(G4, WAS); TTI_WRCFG(G4, 0, ALU); gap<3>();     // the store reads the same setting
    TT_SFPSTORE(4, RAW, ckernel::ADDR_MOD_7, ROW_OUT(4 * H + G));
    SETTLE; ckernel::tensix_sync();
}
#define T8(X) X X X X X X X X
template <class A> static void timed(int k, A fill) {
    TTI_REPLAY(0, 32, 0, 1); fill();
    unsigned least = ~0u;
    for (int i = 0; i < 20; i++) {
        SETTLE; ckernel::tensix_sync();
        unsigned t = cycles_now();
        for (int j = 0; j < 100; j++) TTI_REPLAY(0, 32, 0, 0);
        TTI_STALLWAIT(ckernel::p_stall::STALL_THREAD, ckernel::p_stall::CFGEXU);
        ckernel::tensix_sync();
        t = cycles_now() - t;
        least = t < least ? t : least;
    }
    gpr(G4, WAS); TTI_WRCFG(G4, 0, ALU); gap<3>(); SETTLE; ckernel::tensix_sync();
    dst_reg[32 + k].mode<DataLayout::I32>() = vInt(int(least));
}
template <int H> static void all() {
    one<H, 0>(); one<H, 1>(); one<H, 2>(); one<H, 3>();
    if constexpr (H == 0) { timed(24, [] { T8(TTI_NOP; TTI_NOP; TTI_NOP; TTI_NOP;) }); } else { timed(24 + H, [] { T8(hold<H>(); write(); hold<H>(); write();) }); }
    if constexpr (H + 1 < HOLDS) all<H + 1>();
}
void program() {
    auto cfg = ckernel::get_cfg_pointer();
    WAS = cfg[ALU];
    unsigned other = cfg[OTHER], bit = ALU_ACC_CTRL_SFPU_Fp32_enabled_MASK, on = WAS | bit, off = WAS & ~bit;
    gpr(G1, WHAT == 1 ? off : on); gpr(G2, WHAT == 1 ? on : off); gpr(G3, 0x1234);
#ifndef TT_METAL_TTSIM
    unsigned zero = cfg[ZERO];
    cfg[ZERO] = bit;                                  // the mask of CFGSHIFTMASK
#endif
    ckernel::tensix_sync();
    TTI_SFPLOADI(0, 0xA, 0x5678); TTI_SFPLOADI(0, 8, 0x3F81);
    STORE(0, RAW, 0);
    TTI_WRCFG(G1, 0, ALU); gap<3>(); SETTLE;
    LOAD(1, 0, 0);                                    // what the new setting gives
    all<0>();
    timed(30, [] { T8(write(); TTI_NOP; write(); TTI_NOP;) });
#ifndef TT_METAL_TTSIM
    cfg[ZERO] = zero;
#endif
    cfg[OTHER] = other; ckernel::tensix_sync();
}
