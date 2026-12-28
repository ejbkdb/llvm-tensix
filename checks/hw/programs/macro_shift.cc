// SFPLOADMACRO with a Round and a Store step: eight vectors replaced by their sign bit, one per cycle.
// Same settings as Tenstorrent's signbit kernel for 32-bit integers (ckernel_sfpu_signbit.h, Apache-2.0).
// Covers: INS-SFPLOADMACRO INS-SFPSHFT2 INS-SFPCONFIG FND-006
#include "v3.h"
void program() {
    TTI_SFPSHFT2(-31 & 0xfff, 0, 12, SFPSHFT2_MOD1_SHFT_IMM);  // template 0
    TTI_SFPNOP;
    TTI_SFPLOADI(0, SFPLOADI_MOD0_LOWER, 0);
    TTI_SFPLOADI(0, SFPLOADI_MOD0_UPPER, ((0x40 | (1 << 3) | 3) << 8) | (0x80 | 0x40 | 4));  // store after 1, shift at once, through L16
    TTI_SFPCONFIG(0, 4, 0);
    TTI_SFPCONFIG(0x110, 8, 1);  // the store takes the load's mode; delays count instructions
    TTI_SFPNOP;
#define STEP(i) TTI_SFPLOADMACRO(0, RAW, ckernel::ADDR_MOD_7, ROW_IN(i))
    STEP(0); STEP(1); STEP(2); STEP(3); STEP(4); STEP(5); STEP(6); STEP(7);
    TTI_SFPNOP;
    TTI_SFPNOP;
    TTI_SFPNOP;
}
