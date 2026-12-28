// Helpers for card programs written as plain instructions. The rest is V3's own.
#pragma once
#include "../../v3/programs/v3.h"
#define ALL_LANES 10  // MOD0_FMT_INT32_ALL (SFPSTORE.md)
#define RAW 4         // MOD0_FMT_INT32
#define U16 6         // MOD0_FMT_UINT16
#define ROW_IN(i) (2 * (i))        // dst_reg[i]
#define ROW_OUT(i) (64 + 2 * (i))  // dst_reg[32 + i]
#define LOAD(r, mode, row) TTI_SFPLOAD(r, mode, ckernel::ADDR_MOD_7, row)
#define STORE(r, mode, row) TTI_SFPSTORE(r, mode, ckernel::ADDR_MOD_7, row)
// Only the lanes where register r is negative stay on.
#define ONLY_NEGATIVE(r) TTI_SFPSETCC(0, r, 0, 0); TTI_SFPNOP
#define ALL_ON TTI_SFPENCC(3, 0, 0, 10); TTI_SFPNOP
// Waits until the vector unit is idle, and holds back configuration writes until then.
#define SETTLE TTI_STALLWAIT(ckernel::p_stall::STALL_CFG | ckernel::p_stall::STALL_SFPU, ckernel::p_stall::MATH | ckernel::p_stall::WAIT_SFPU)
