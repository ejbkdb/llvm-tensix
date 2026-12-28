// The same save and restore while Dst is in 16-bit mode, with lanes off. FND-017.
// Also which 16-bit rows a save overwrites. Dst.md says that a 32-bit row R lies in the 16-bit rows 2R (rounded to its group of
// eight) and 2R + 8. So a save at row 64 leaves the 16-bit row 64 alone and overwrites 128 and 136.
// Covers: INS-SFPSTORE INS-SFPLOAD FND-017
#include "v3.h"
void program() {
    LOAD(0, RAW, ROW_IN(0));
    LOAD(1, RAW, ROW_IN(1));
    LOAD(2, RAW, ROW_IN(2));
    SETTLE;
    ckernel::cfg_reg_rmw_tensix<ALU_ACC_CTRL_Fp32_enabled_RMW>(0);
    ckernel::cfg_reg_rmw_tensix<ALU_ACC_CTRL_SFPU_Fp32_enabled_RMW>(0);
    SETTLE;
    STORE(2, U16, 64);
    STORE(2, U16, 128);
    STORE(2, U16, 136);
    ONLY_NEGATIVE(1);
    STORE(0, ALL_LANES, 64);
    TTI_SFPLOADI(0, 2, 0);
    LOAD(3, ALL_LANES, 64);
    ALL_ON;
    LOAD(4, U16, 64);
    LOAD(5, U16, 128);
    LOAD(6, U16, 136);
    SETTLE;
    ckernel::cfg_reg_rmw_tensix<ALU_ACC_CTRL_Fp32_enabled_RMW>(1);
    ckernel::cfg_reg_rmw_tensix<ALU_ACC_CTRL_SFPU_Fp32_enabled_RMW>(1);
    SETTLE;
    STORE(3, RAW, ROW_OUT(8));
    STORE(4, RAW, ROW_OUT(9));
    STORE(5, RAW, ROW_OUT(10));
    STORE(6, RAW, ROW_OUT(11));
}
