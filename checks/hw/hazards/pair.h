// Tries one pair of instructions from pairs.py, thousands of times, and counts for every lane
//   wrong   the result differs from the one with the pair far apart
//   old     of these, it equals the result without the first instruction, or without the second if WITHOUT says so
// The including program defines SETUP(i), BEFORE, FIRST, SECOND, AFTER (instruction text), CASES (gap text and its length) and RESULTS (registers).
#pragma once
#include "v3.h"
#ifndef WITHOUT
#define WITHOUT SECOND   // the instruction that runs alone, to know what a result without the other looks like
#endif
// Holds everything of this thread until the vector, matrix, configuration, unpack and pack units have finished its earlier instructions.
#define QUIET TTI_STALLWAIT(ckernel::p_stall::STALL_THREAD, ckernel::p_stall::MATH | ckernel::p_stall::WAIT_SFPU | ckernel::p_stall::UNPACK | ckernel::p_stall::PACK | ckernel::p_stall::CFGEXU)
// The matrix unit takes the source formats that V3's driver has set, 32-bit floats, and not the unpacker's, which are integers.
#define IMPLIED(off) TTI_SETC16(DISABLE_IMPLIED_SRCA_FMT_Base_ADDR32, off); TTI_SETC16(DISABLE_IMPLIED_SRCB_FMT_Base_ADDR32, off)
#define SCRATCH(n) (192 + 2 * (n))  // rows of Dst that V3 does not use
#define SAVE(n) store_results<n, RESULTS>()
template <int N, int... R> INLINE void store_results() { int k = N; ((TT_SFPSTORE(R, RAW, ckernel::ADDR_MOD_7, SCRATCH(k)), k += 3), ...); }
// Compares result n of the three ways to run the pair, and adds to the three counters.
INLINE void compare(int n) {
    TT_SFPLOAD(0, RAW, ckernel::ADDR_MOD_7, SCRATCH(3 * n)); TT_SFPLOAD(1, RAW, ckernel::ADDR_MOD_7, SCRATCH(3 * n + 1));
    TT_SFPLOAD(2, RAW, ckernel::ADDR_MOD_7, SCRATCH(3 * n + 2));
    LOAD(3, RAW, SCRATCH(10)); LOAD(4, RAW, SCRATCH(11)); LOAD(5, RAW, SCRATCH(12));
    TT_SFPLOAD(6, RAW, ckernel::ADDR_MOD_7, SCRATCH(3 * n));
    TTI_SFPXOR(0, 2, 6, 0);   // L6: far apart against tried
    TTI_SFPXOR(0, 1, 0, 0);   // L0: far apart against without the first
    TTI_SFPXOR(0, 2, 1, 0);   // L1: without the first against tried
    TTI_SFPSETCC(0, 0, 0, 2); TTI_SFPIADD(1, 5, 5, 5); ALL_ON;   // a difference can show in this lane
    TTI_SFPSETCC(0, 6, 0, 2); TTI_SFPIADD(1, 3, 3, 5);           // wrong
    TTI_SFPSETCC(0, 1, 0, 6); TTI_SFPIADD(1, 4, 4, 5); ALL_ON;   // and the same as without the first
    STORE(3, RAW, SCRATCH(10)); STORE(4, RAW, SCRATCH(11)); STORE(5, RAW, SCRATCH(12));
}
template <int... R> constexpr int how_many() { return sizeof...(R); }
template <class A> static void tries(int k, A pair) {
    TTI_SFPLOADI(0, 2, 0); STORE(0, RAW, SCRATCH(10)); STORE(0, RAW, SCRATCH(11)); STORE(0, RAW, SCRATCH(12));
    for (int i = 0; i < TRIES / 10; i++) {
        SETUP(i); asm volatile(BEFORE); QUIET; asm volatile(FIRST); QUIET; TTI_SFPNOP; TTI_SFPNOP; asm volatile(SECOND); QUIET; asm volatile(AFTER); SAVE(0);
        SETUP(i); asm volatile(BEFORE); QUIET; asm volatile(WITHOUT); QUIET; asm volatile(AFTER); SAVE(1);
        SETUP(i); asm volatile(BEFORE); if (i & 1) { QUIET; } else { TTI_SFPNOP; }
        pair();
        QUIET; asm volatile(AFTER); SAVE(2);
        for (int n = 0; n < how_many<RESULTS>(); n++) compare(n);
    }
    for (int n = 0; n < 3; n++) { TT_SFPLOAD(0, RAW, ckernel::ADDR_MOD_7, SCRATCH(10 + n)); TT_SFPSTORE(0, RAW, ckernel::ADDR_MOD_7, ROW_OUT(3 * k + n)); }
    SETTLE;
}
