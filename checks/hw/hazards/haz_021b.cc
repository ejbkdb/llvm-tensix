// HAZ-021 again: what between SFPCONFIG (of Sequence or Misc) and SFPLOADMACRO is enough for the new setting?
// The pair and the way to see the old setting are those of haz_021.cc. Result vector 2 * kind + (1 for Misc) counts wrong results.
// Kinds 8, 9 are the shape of _init_reciprocal_fast_24b_5c_: six instructions are recorded into the replay buffer, not executed,
// between the two (8), and the SFPLOADMACRO then comes out of the buffer (9). In kind 13 it is recorded and executed at once.
// Kinds 14 to 16, in haz_021c.cc, are what the compiled kernels of the models have, instruction by instruction, those that a RISC-V store
// pushes included: 14 the 108 programs like glue_step and glue_rows, 15 the 16 like attn_sdpa, 16 the start of the 50 like
// attn_prefill_compute (without their SEMWAIT, and they have 26 or more further instructions before the SFPLOADMACRO).
#include "v3.h"
#ifndef FIRST
#define FIRST 0
#define KINDS 14
#endif
#define SAME_DST_BASE TT_SETC16(DEST_TARGET_REG_CFG_MATH_Offset_ADDR32, ckernel::get_dest_buffer_base())
#define ROW 0
#define NOP3 TTI_SFPNOP; TTI_SFPNOP; TTI_SFPNOP
#define SEQ_LO 0
#define SEQ_HI (((0x40 | (1 << 3) | 3) << 8) | (0x80 | 0x40 | 4))
#define MACRO TTI_SFPLOADMACRO(1, RAW, ckernel::ADDR_MOD_7, ROW)
template <bool MISC> INLINE void config() { if constexpr (MISC) { TTI_SFPCONFIG(0x109, 8, 1); } else { TTI_SFPCONFIG(0, 4, 0); } }
template <bool MISC, int KIND> static void tries() {
    if constexpr (KIND == 11 || KIND == 12) {   // the pair itself out of the buffer, one instruction in each cycle
        TTI_REPLAY(0, KIND == 11 ? 2 : 3, 0, 1);
        config<MISC>(); if constexpr (KIND == 12) { TTI_NOP; } MACRO;
    }
    SETTLE;
    TTI_SFPLOADI(4, 2, 0);
    TTI_SFPLOADI(3, 0xA, MISC ? 0 : 1);
    TTI_SFPLOADI(3, 8, MISC ? 0x80 : 0);
    for (int i = 0; i < TRIES; i++) {
        TTI_SFPLOADI(0, 0xA, 0); TTI_SFPLOADI(0, 8, MISC ? SEQ_HI : 0);
        TTI_SFPNOP;
        TTI_SFPCONFIG(0, 4, 0);
        TTI_SFPNOP;
        TTI_SFPCONFIG(0x110, 8, 1);
        NOP3;
        TTI_SFPLOADI(1, 4, 0xffff);
        STORE(1, RAW, ROW);
        TTI_SFPLOADI(0, 0xA, SEQ_LO); TTI_SFPLOADI(0, 8, SEQ_HI);
        NOP3; SETTLE;
        for (int j = 0; j < (i & 3); j++) TTI_NOP;
        if constexpr (KIND == 11) { TTI_REPLAY(0, 2, 0, 0); }
        else if constexpr (KIND == 12) { TTI_REPLAY(0, 3, 0, 0); }
        else {
            config<MISC>();
            if constexpr (KIND == 1) { TTI_SFPNOP; }
            if constexpr (KIND == 2) { TTI_NOP; }
            if constexpr (KIND == 3) { TTI_SETRWC(0, 0, 0, 0, 0, 0); }
            if constexpr (KIND == 4) { TTI_STALLWAIT(ckernel::p_stall::STALL_SFPU, ckernel::p_stall::MATH); }
            if constexpr (KIND == 5) { TTI_DMANOP; }
            if constexpr (KIND == 6) { for (unsigned t = cycles_now(); cycles_now() - t < 100;) {} }
            if constexpr (KIND == 7) { SETTLE; }
            if constexpr (KIND == 8 || KIND == 9) { TTI_REPLAY(0, 6, 0, 1); MACRO; TTI_SFPNOP; TTI_SFPNOP; TTI_SFPNOP; TTI_SFPNOP; TTI_SFPNOP; }
            if constexpr (KIND == 13) { TTI_REPLAY(0, 1, 1, 1); }
            if constexpr (KIND == 10) { TTI_SFPLOADI(6, 2, 0); }
            if constexpr (KIND == 14) {
                TTI_REPLAY(0, 6, 0, 1); MACRO; TTI_SFPNOP; TTI_SFPNOP; TTI_SFPNOP; TTI_SFPNOP; TTI_SFPNOP;
                SAME_DST_BASE; TTI_STALLWAIT(ckernel::p_stall::STALL_SFPU, ckernel::p_stall::MATH);
            }
            if constexpr (KIND == 15) { SAME_DST_BASE; TTI_STALLWAIT(ckernel::p_stall::STALL_SFPU, ckernel::p_stall::MATH); }
            if constexpr (KIND == 16) { TTI_STALLWAIT(ckernel::p_stall::STALL_CFG, ckernel::p_stall::MATH); SAME_DST_BASE; }
            if constexpr (KIND == 9 || KIND == 14) { TTI_REPLAY(0, 6, 0, 0); }
            else if constexpr (KIND == 15) { ckernel::instrn_buffer[0] = TT_OP_SFPLOADMACRO(1, RAW, ckernel::ADDR_MOD_7, ROW); }
            else { MACRO; }
        }
        NOP3; NOP3;
        LOAD(2, RAW, ROW);
        TTI_SFPXOR(0, 3, 2, 0);
        TTI_SFPSETCC(0, 2, 0, 2);
        TTI_SFPIADD(1, 4, 4, 5);
        ALL_ON;
    }
    TT_SFPSTORE(4, RAW, ckernel::ADDR_MOD_7, ROW_OUT(2 * (KIND - FIRST) + MISC));
    SETTLE;
}
template <int... K> INLINE void all(std::integer_sequence<int, K...>) { ((tries<false, FIRST + K>(), tries<true, FIRST + K>()), ...); }
void program() {
    TTI_SFPSHFT2(-31 & 0xfff, 0, 12, SFPSHFT2_MOD1_SHFT_IMM);
    TTI_SFPNOP;
    all(std::make_integer_sequence<int, KINDS>());
}
