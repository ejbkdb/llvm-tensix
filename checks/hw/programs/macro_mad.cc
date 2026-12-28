// SFPLOADMACRO with a MAD and a Store step: 2 * a + b for eight vectors a, one per cycle, and one vector b.
// Covers: INS-SFPLOADMACRO INS-SFPMAD INS-SFPCONFIG FND-006
#include "v3.h"
void program() {
    for (int i = 0; i < 9; i++) {
        dst_reg[40 + i].mode<DataLayout::I32>() = as<vInt>(small(i));
    }
    LOAD(3, RAW, ROW_OUT(16));       // b
    TTI_SFPLOADI(2, 0, 0x4000);      // 2.0
    TTI_SFPMAD(2, 0, 3, 13, 0);      // template 1: L2 * [a] + L3
    TTI_SFPNOP;
    TTI_SFPLOADI(0, SFPLOADI_MOD0_LOWER, (0x80 | 0x40 | 5) << 8);           // MAD at once, a as VB, result in L16
    TTI_SFPLOADI(0, SFPLOADI_MOD0_UPPER, (0x40 | (2 << 3) | 3) << 8);       // store L16 after 2
    TTI_SFPCONFIG(0, 4, 0);
    TTI_SFPCONFIG(0x110, 8, 1);
    TTI_SFPNOP;
#define STEP8(i) TTI_SFPLOADMACRO((i) & 1, RAW, ckernel::ADDR_MOD_7, ROW_OUT(8 + i))
    STEP8(0); STEP8(1); STEP8(2); STEP8(3); STEP8(4); STEP8(5); STEP8(6); STEP8(7);
    TTI_SFPNOP;
    TTI_SFPNOP;
    TTI_SFPNOP;
    TTI_SFPNOP;
}
