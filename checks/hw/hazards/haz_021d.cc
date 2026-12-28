// HAZ-021 with the setting of binary_max_min_init, SFPCONFIG 0x330 into Misc, and what stands between it and the first SFPLOADMACRO in the kernels: SETC16 and STALLWAIT.
// Neither goes to the vector unit, and this STALLWAIT waits for the matrix unit. So do they still help if the SFPCONFIG itself is held back (FND-051)?
// Both instructions are the kernels' own words. Result vector 7 * hold + between: wrong tries. setting.py makes a program for each WAY: 0 pushed, 1 out of the replay buffer, 2 out of a queue that SEMWAIT held until all were in.
//   hold     0 none   1 SFPSWAP   2 SFPMUL, SFPSWAP of its result   3 SFPMUL into L0
//   between  0 nothing   1 NOP   2 SETC16, STALLWAIT, as in the kernels   3 SFPNOP   4 STALLWAIT that waits for the vector unit too   5 SETC16   6 STALLWAIT as in the kernels
// The old setting, 0x109, stores the result in another format than the new one, so the two can be told apart. What the new one gives is read from a try with many waits. If it did not differ
// from the old one, nothing between would not be wrong.
#include "v3.h"
#define MACRO TTI_SFPLOADMACRO(0, 0, ckernel::ADDR_MOD_7, 0)
static_assert(TT_OP_SFPLOADMACRO(0, 0, ckernel::ADDR_MOD_7, 0) == 0x9300e000 && TT_OP_SFPCONFIG(0x330, 8, 1) == 0x91033081 &&
              TT_OP_STALLWAIT(ckernel::p_stall::STALL_SFPU, ckernel::p_stall::MATH) == 0xa2800010);
#define NOP3 TTI_SFPNOP; TTI_SFPNOP; TTI_SFPNOP
constexpr unsigned SEQUENCE = (((0x40 | (1 << 3) | 3) << 8) | (0x80 | 0x40 | 4));
constexpr unsigned HOLD_SEM = ckernel::semaphore::t6_sem(ckernel::semaphore::PACK_DONE);
constexpr int HOLD_LENGTH[] = {0, 1, 2, 1}, BETWEEN_LENGTH[] = {0, 1, 2, 1, 1, 1, 1};
template <int HOLD, int BETWEEN> INLINE void issue() {
    if constexpr (HOLD == 1) { TTI_SFPSWAP(0, 7, 6, 0); }
    if constexpr (HOLD == 2) { TTI_SFPMUL(6, 6, 9, 6, 0); TTI_SFPSWAP(0, 7, 6, 0); }
    if constexpr (HOLD == 3) { TTI_SFPMUL(6, 6, 9, 0, 0); }
    TTI_SFPCONFIG(0x330, 8, 1);
    if constexpr (BETWEEN == 1) { TTI_NOP; }
    if constexpr (BETWEEN == 2) { TT_SETC16(DEST_TARGET_REG_CFG_MATH_Offset_ADDR32, ckernel::get_dest_buffer_base()); TTI_STALLWAIT(ckernel::p_stall::STALL_SFPU, ckernel::p_stall::MATH); }
    if constexpr (BETWEEN == 3) { TTI_SFPNOP; }
    if constexpr (BETWEEN == 4) { TTI_STALLWAIT(ckernel::p_stall::STALL_SFPU, ckernel::p_stall::MATH | ckernel::p_stall::WAIT_SFPU); }
    if constexpr (BETWEEN == 5) { TT_SETC16(DEST_TARGET_REG_CFG_MATH_Offset_ADDR32, ckernel::get_dest_buffer_base()); }
    if constexpr (BETWEEN == 6) { TTI_STALLWAIT(ckernel::p_stall::STALL_SFPU, ckernel::p_stall::MATH); }
    MACRO;
}
INLINE void prepare() {      // the old setting, and the word that the macro works on
    TTI_SFPLOADI(0, 0xA, 0); TTI_SFPLOADI(0, 8, SEQUENCE);
    TTI_SFPNOP;
    TTI_SFPCONFIG(0, 4, 0);
    TTI_SFPNOP;
    TTI_SFPCONFIG(0x109, 8, 1);
    NOP3;
    TTI_SFPLOADI(1, 4, 0xffff); TTI_SFPLOADI(6, 0, 0x3f80); TTI_SFPLOADI(7, 0, 0x3f80);
    STORE(1, RAW, 0);
    NOP3; SETTLE;
}
template <int HOLD, int BETWEEN> static void tries() {
    constexpr int LENGTH = HOLD_LENGTH[HOLD] + BETWEEN_LENGTH[BETWEEN] + 2;
    SETTLE;
    if constexpr (WAY == 1) { TTI_REPLAY(0, LENGTH, 0, 1); issue<HOLD, BETWEEN>(); }
    SETTLE;
    TTI_SFPLOADI(4, 2, 0);
    prepare(); TTI_SFPCONFIG(0x330, 8, 1); NOP3; NOP3; SETTLE; MACRO; NOP3; NOP3; SETTLE; LOAD(3, RAW, 0); TTI_SFPNOP;
    for (int i = 0; i < TRIES; i++) {
        prepare();
        if constexpr (WAY == 2) { ckernel::tensix_sync(); TTI_SEMWAIT(0x1ff, HOLD_SEM, ckernel::p_stall::STALL_ON_ZERO); }
        for (int j = 0; j < (i & 3) && WAY == 0; j++) { TTI_NOP; }
        if constexpr (WAY == 1) { TTI_REPLAY(0, LENGTH, 0, 0); } else { issue<HOLD, BETWEEN>(); }
        if constexpr (WAY == 2) { ckernel::semaphore_post(ckernel::semaphore::PACK_DONE); ckernel::tensix_sync(); ckernel::semaphore_get(ckernel::semaphore::PACK_DONE); }
        NOP3; NOP3;
        LOAD(2, RAW, 0);
        TTI_SFPXOR(0, 3, 2, 0);
        TTI_SFPSETCC(0, 2, 0, 2);
        TTI_SFPIADD(1, 4, 4, 5);
        ALL_ON;
    }
    TT_SFPSTORE(4, RAW, ckernel::ADDR_MOD_7, ROW_OUT(7 * HOLD + BETWEEN));
    SETTLE;
}
template <int... K> INLINE void all(std::integer_sequence<int, K...>) { (tries<K / 7, K % 7>(), ...); }
void program() {
    TTI_SFPSHFT2(-31 & 0xfff, 0, 12, SFPSHFT2_MOD1_SHFT_IMM);
    TTI_SFPNOP;
    if constexpr (WAY == 2) { TTI_SEMINIT(1, 0, HOLD_SEM); }
    all(std::make_integer_sequence<int, 28>());
}
