// The pairs of HAZ-083, HAZ-084 and HAZ-085 with the two other threads at work. Result vector 5 * mode + gap: wrong tries, the old value in the low half,
// neither in the high half. Gaps: next instruction, 1 NOP, 3 NOPs, the pair out of the replay buffer, STALLWAIT.
#pragma once
#include "help.h"
#include "../hazards/v3.h"
template <int G> INLINE void between() {
    if constexpr (G == 1) { gap<1>(); }
    if constexpr (G == 2) { gap<3>(); }
    if constexpr (G == 4) { TTI_STALLWAIT(ckernel::p_stall::STALL_THCON | ckernel::p_stall::STALL_CFG, ckernel::p_stall::THCON | ckernel::p_stall::CFGEXU); }
}
// P has: before(i) sets the registers up, FIRST and SECOND, and check(c, i).
template <typename P, int M, int G> static void tries(int k) {
    Count c;
    if constexpr (G == 3) { TTI_REPLAY(0, P::LENGTH, 0, 1); P::first(); P::second(); }
    helpers(M + 1);
    for (int i = 0; i < TRIES; i++) {
        P::before(i);
        ckernel::tensix_sync();
        for (int j = 0; j < (i & 7); j++) { asm volatile("nop"); }
        if constexpr (G == 3) { TTI_REPLAY(0, P::LENGTH, 0, 0); } else { P::first(); between<G>(); P::second(); }
        ckernel::tensix_sync();
        P::check(c, i);
    }
    pack(k, c);
}
template <typename P, int M> static void mode() {
    // 32 vectors: the mixed mode has room for two gaps only.
    if constexpr (M < 6) { tries<P, M, 0>(5 * M); tries<P, M, 1>(5 * M + 1); tries<P, M, 2>(5 * M + 2); tries<P, M, 3>(5 * M + 3); tries<P, M, 4>(5 * M + 4); }
    else { tries<P, M, 0>(30); tries<P, M, 3>(31); }
}
template <typename P, int... M> static void modes(std::integer_sequence<int, M...>) { (mode<P, M>(), ...); }
INLINE unsigned cfg_now() { return ckernel::get_cfg_pointer()[CFG]; }
INLINE void cfg_set(unsigned v) { ckernel::get_cfg_pointer()[CFG] = v; while (cfg_now() != v) {} }
#ifdef TT_METAL_TTSIM
constexpr unsigned CFG2 = THCON_SEC1_REG3_Base_address_ADDR32;
#else
constexpr unsigned CFG2 = SCRATCH_SEC2_val_ADDR32;
#endif
struct Restore2 { unsigned was = ckernel::get_cfg_pointer()[CFG2]; ~Restore2() { ckernel::tensix_sync(); ckernel::get_cfg_pointer()[CFG2] = was; } };
INLINE unsigned cfg2_now() { return ckernel::get_cfg_pointer()[CFG2]; }
#define ALL_MODES(P) void program() { { Restore a; Restore2 b; modes<P>(std::make_integer_sequence<int, MODES>()); } helpers(0xff); helpers(0); }
