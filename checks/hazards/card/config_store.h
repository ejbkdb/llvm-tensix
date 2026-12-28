// HAZ-100 as in Inkling's head_stream: RISC-V stores a whole configuration word, and then a pushed RMWCIB0 sets bit 2 of the same word. Which of the two lands last?
// The kernel (pack thread): cfg[THCON_SEC0_REG1_Row_start_section_size_ADDR32 + 2] = config.val[2], cpack_common.h:445, and then llk_pack_reconfig_l1_acc(1), RMWCIB0(4, 4, 70).
// If the store lands last, bit 2 is lost. It is Disable_pack_zero_flags (cfg_defines.h:3121), so the packer sets zero flags again while it adds up in L1.
// run.py includes this file in a copy of V3's driver. The pack thread runs it, the unpack and the math thread keep the configuration unit busy (../../hw/contention/help.h).
//   WAY     what stands between, see enum      FORM  0: .ttinsn, 1: a store to the instruction buffer, as in the kernel
//   BURST   1: eight more stores to the configuration right in front, so that the store has to queue. In both
// RESULT(3 * gap + helpers): tries that lost the bit in the low half, any other wrong word in the high half, each at most 65,535. gap: GAPS[] NOPs in front of RMWCIB0.
// RESULT(18): the bits that the word holds. RESULT(19): the Auto TTSync settings of this thread, before in the low half, and in the high half what is read once all are switched on.
// RESULT(20): of the other wrong words, those with the old byte 0 in the low half, and in the high half those that are the old word with bit 2.
#pragma once
#include "../../hw/contention/help.h"
#define RESULT(c) (0x30100 + 4 * (c))
#include <utility>
#define INLINE [[gnu::always_inline]] static inline
enum { NOTHING, SOURCE, ROW, BACK, KERNEL, AUTO, LATE, STALE };      // The planted cases. LATE: RMWCIB0 first, and the store when it is done. STALE: RMWCIB0 writes the old byte 0 back, as if it had read it before the store
constexpr int GAPS[6] = {0, 1, 2, 4, 8, 16}, HELPERS[3] = {1, 8, 9};      // help.h's modes plus one: asleep, WRCFG with stores to Config, all in turn
constexpr unsigned WORD = STORE_WORD, BIT = 4;
#ifdef TT_METAL_TTSIM
constexpr unsigned SPARE = THCON_SEC0_REG3_Base_address_ADDR32;      // the simulator lacks the word below
#else
constexpr unsigned SPARE = SCRATCH_SEC0_val_ADDR32;
#endif
constexpr unsigned SEM = ckernel::semaphore::t6_sem(ckernel::semaphore::PACK_DONE);      // for performance events only, so nobody else uses it here
INLINE volatile unsigned *config() { return reinterpret_cast<volatile unsigned *>(TENSIX_CFG_BASE); }
// Config[2][224], ConfigDualWrite[224], ThreadConfig[3][68], 4 bytes each (BackendConfiguration.md:5-10)
#ifdef TT_METAL_TTSIM      // the simulator lacks the setting
INLINE unsigned auto_ttsync() { return 0; }
#else
INLINE unsigned auto_ttsync() { ckernel::tensix_sync(); return config()[12 * CFG_STATE_SIZE + THD_STATE_SIZE * COMPILE_FOR_TRISC + TENSIX_TRISC_SYNC_TrackGlobalCfg_ADDR32] & 0xffff; }
#endif
template <unsigned BITS> INLINE void switch_auto() {
#ifndef TT_METAL_TTSIM
    TTI_SETC16(CFG_STATE_ID_StateID_ADDR32, 0);      // before the first one it takes no access to the configuration into account (AutoTTSync.md)
    ckernel::set_ttsync_enables<BITS>(); TTI_NOP; ckernel::tensix_sync();
#endif
}
template <int N> INLINE void gap() { if constexpr (N > 0) { TTI_NOP; gap<N - 1>(); } }
template <int FORM> INLINE void set_bit() { if constexpr (FORM) { ckernel::instrn_buffer[0] = TT_OP_RMWCIB0(BIT, BIT, WORD); } else { TTI_RMWCIB0(BIT, BIT, WORD); } }
template <int WAY> INLINE void between(unsigned i) {
    using namespace ckernel;
    if constexpr (WAY == SOURCE) { TTI_STALLWAIT(p_stall::STALL_CFG, p_stall::PACK); }
    if constexpr (WAY == ROW) { TTI_STALLWAIT(p_stall::STALL_CFG, p_stall::TRISC_CFG); }
    if constexpr (WAY == BACK) { unsigned v = config()[WORD]; asm volatile("and zero, zero, %0" : : "r"(v)); }
    if constexpr (WAY == KERNEL) {      // what the way through head_stream has, without its hundred other RISC-V instructions, so shorter than there
        for (int k = 0; k < 4; k++) { config()[SPARE] = i + k; }
        regfile[63] = i; sync_regfile_write(63);
        mop_sync(); tensix_sync();
        TTI_SEMWAIT(p_stall::STALL_CFG, SEM, p_stall::STALL_ON_ZERO);
        TTI_STALLWAIT(p_stall::STALL_CFG, p_stall::PACK);
    }
}
static unsigned held, stale, whole;      // tries with the old byte 0 in the new word, and with the whole old word
template <int WAY, int FORM, int BURST, int N, int H> static void tries() {
    unsigned lost = 0, other = 0;
    helpers(HELPERS[H], COMPILE_FOR_TRISC);
    for (unsigned i = 0; i < STORE_TRIES; i++) {
        unsigned before = i * 0x9e3779b1u & held & ~BIT, stored = ~before & held & ~BIT, got = 0;      // each bit that the word holds changes, but for bit 2, which only RMWCIB0 sets
        ckernel::tensix_sync();
        config()[WORD] = before; while (config()[WORD] != before) {}
        pause<7>();
        if constexpr (BURST) { for (int k = 0; k < 8; k++) { config()[SPARE] = i + k; } }
        if constexpr (WAY == LATE) { set_bit<FORM>(); ckernel::tensix_sync(); for (int k = 0; k < 20; k++) { got = config()[WORD]; } }
        config()[WORD] = stored;
        if constexpr (WAY == STALE) { ckernel::tensix_sync(); while (config()[WORD] != stored) {} ckernel::instrn_buffer[0] = TT_OP_RMWCIB0(0xff, (before & 0xff) | BIT, WORD); }
        else if constexpr (WAY != LATE) { if (i & 1) { pause<5>(); } between<WAY>(i); gap<GAPS[N]>(); set_bit<FORM>(); }
        ckernel::tensix_sync();
        for (int k = 0; k < 30; k++) { got = config()[WORD]; }      // a load behind the store to the same place, and time for RMWCIB0
        if (got != (stored | BIT)) { if (got == stored) { lost += lost < 0xffff; } else { other += other < 0xffff; stale += stale < 0xffff && got == ((stored & ~0xffu) | (before & 0xff) | BIT); whole += whole < 0xffff && got == (before | BIT); } }
    }
    ckernel::store_blocking(reinterpret_cast<volatile std::uint32_t *>(RESULT(3 * N + H)), lost | other << 16);
}
template <int WAY, int FORM, int BURST, int... C> static void cases(std::integer_sequence<int, C...>) { (tries<WAY, FORM, BURST, C / 3, C % 3>(), ...); }
static void issue_all() {
    ask_helpers(COMPILE_FOR_TRISC);
    unsigned word = config()[WORD], spare = config()[SPARE], reg = ckernel::regfile[63], was = auto_ttsync();
    switch_auto<ckernel::TRACK_ALL>(); unsigned on = auto_ttsync();
    if constexpr (STORE_WAY != AUTO) { switch_auto<0>(); }
    config()[WORD] = 0xffffffff;
    for (int i = 0; i < 100; i++) { held = config()[WORD]; }
    TTI_SEMINIT(1, 0, SEM); ckernel::tensix_sync(); ckernel::semaphore_post(ckernel::semaphore::PACK_DONE);
    cases<STORE_WAY, STORE_FORM, STORE_BURST>(std::make_integer_sequence<int, 18>());
    ckernel::tensix_sync();
    ckernel::semaphore_get(ckernel::semaphore::PACK_DONE);
#ifndef TT_METAL_TTSIM
    TT_SETC16(TENSIX_TRISC_SYNC_TrackGlobalCfg_ADDR32, was); ckernel::tensix_sync();
#endif
    config()[WORD] = word; config()[SPARE] = spare; ckernel::regfile[63] = reg; ckernel::sync_regfile_write(63);
    while (config()[WORD] != word) {}
    ckernel::store_blocking(reinterpret_cast<volatile std::uint32_t *>(RESULT(18)), held);
    ckernel::store_blocking(reinterpret_cast<volatile std::uint32_t *>(RESULT(19)), was | on << 16);
    ckernel::store_blocking(reinterpret_cast<volatile std::uint32_t *>(RESULT(20)), stale | whole << 16);
    helpers(0xff, COMPILE_FOR_TRISC); helpers(0, COMPILE_FOR_TRISC);
}
#undef HELP_HERE
#define HELP_HERE() issue_all()
