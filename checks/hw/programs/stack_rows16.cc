// The check behind stack_dst16: Dst really is in 16-bit mode there, and a save at row R overwrites the 16-bit rows 2R and 2R + 8.
// So a register stack in Dst takes twice its rows from data held in 16-bit rows, at twice the row number.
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
    // Mode 0 takes the width that Dst is configured for: 1.5 arrives in the 16-bit row only in 16-bit mode.
    TTI_SFPLOADI(3, 0, 0x3fc0);
    STORE(2, U16, 72);
    STORE(3, 0, 72);
    LOAD(4, U16, 72);
    STORE(2, U16, 128);
    STORE(2, U16, 136);
    ONLY_NEGATIVE(1);
    STORE(0, ALL_LANES, 64);
    ALL_ON;
    LOAD(5, U16, 128);
    LOAD(6, U16, 136);
    SETTLE;
    ckernel::cfg_reg_rmw_tensix<ALU_ACC_CTRL_Fp32_enabled_RMW>(1);
    ckernel::cfg_reg_rmw_tensix<ALU_ACC_CTRL_SFPU_Fp32_enabled_RMW>(1);
    SETTLE;
    STORE(4, RAW, ROW_OUT(8));
    STORE(5, RAW, ROW_OUT(9));
    STORE(6, RAW, ROW_OUT(10));
}
