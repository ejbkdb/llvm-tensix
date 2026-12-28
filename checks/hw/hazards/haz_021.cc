// HAZ-021: SFPCONFIG changes Sequence or Misc, and SFPLOADMACRO is the next vector instruction. Does it use the old setting?
// SFPLOADMACRO.md:412. Results, each a count for every lane: Sequence with 0 and 1 SFPNOP between, Misc with 0 and 1, for vector unit
// idle before (0 to 3) and busy with 8 instructions before (4 to 7).
// -1 lies in Dst. The new Sequence replaces it by its sign bit, 1, and the old one does nothing. The new Misc stores with the halves
// exchanged (mode 9), and the old one stores 1. A mode 9 store writes 0x0001 as it is into the half where Dst keeps sign, mantissa and
// exponent in another order (Dst.md, DstDecodeFP32), so an ordinary load then gives 0x00800000.
// Vectors 16 to 23: what the last try of each case left.
#include "v3.h"
#define ROW 0
#define NOP3 TTI_SFPNOP; TTI_SFPNOP; TTI_SFPNOP
#define SEQ_LO 0
#define SEQ_HI (((0x40 | (1 << 3) | 3) << 8) | (0x80 | 0x40 | 4))
template <bool MISC, int GAP, bool BUSY> static void tries(int k) {
    SETTLE;
    TTI_SFPLOADI(4, 2, 0);                     // the count
    TTI_SFPLOADI(3, 0xA, MISC ? 0 : 1);        // what the new setting leaves
    TTI_SFPLOADI(3, 8, MISC ? 0x80 : 0);
    for (int i = 0; i < TRIES; i++) {
        TTI_SFPLOADI(0, 0xA, 0); TTI_SFPLOADI(0, 8, MISC ? SEQ_HI : 0);
        TTI_SFPNOP;
        TTI_SFPCONFIG(0, 4, 0);                // Sequence 0: old
        TTI_SFPNOP;
        TTI_SFPCONFIG(0x110, 8, 1);            // Misc: old. The store takes the load's mode
        NOP3;
        TTI_SFPLOADI(1, 4, 0xffff);
        STORE(1, RAW, ROW);
        TTI_SFPLOADI(0, 0xA, SEQ_LO); TTI_SFPLOADI(0, 8, SEQ_HI);
        NOP3;
        if constexpr (BUSY) { for (int j = 0; j < 2; j++) { TTI_SFPMAD(3, 3, 3, 5, 0); TTI_SFPMAD(3, 3, 3, 6, 0); TTI_SFPMOV(0, 3, 5, 0); TTI_SFPMOV(0, 3, 6, 0); } }
        else { SETTLE; for (int j = 0; j < (i & 3); j++) TTI_NOP; }
        if constexpr (MISC) { TTI_SFPCONFIG(0x109, 8, 1); } else { TTI_SFPCONFIG(0, 4, 0); }
        if constexpr (GAP) { TTI_SFPNOP; }
        TTI_SFPLOADMACRO(1, RAW, ckernel::ADDR_MOD_7, ROW);
        NOP3; NOP3;
        LOAD(2, RAW, ROW);
        TTI_SFPMOV(0, 2, 5, 2);                // all lanes
        TTI_SFPXOR(0, 3, 2, 0);
        TTI_SFPSETCC(0, 2, 0, 2);              // where it differs
        TTI_SFPIADD(1, 4, 4, 5);
        ALL_ON;
    }
    TT_SFPSTORE(4, RAW, ckernel::ADDR_MOD_7, ROW_OUT(k));
    TT_SFPSTORE(5, RAW, ckernel::ADDR_MOD_7, ROW_OUT(16 + k));
    SETTLE;
}
void program() {
    TTI_SFPSHFT2(-31 & 0xfff, 0, 12, SFPSHFT2_MOD1_SHFT_IMM);  // template 0
    TTI_SFPNOP;
    tries<false, 0, false>(0); tries<false, 1, false>(1); tries<true, 0, false>(2); tries<true, 1, false>(3);
    tries<false, 0, true>(4); tries<false, 1, true>(5); tries<true, 0, true>(6); tries<true, 1, true>(7);
}
