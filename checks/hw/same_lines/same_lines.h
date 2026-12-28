// A pair of HAZ-083 or HAZ-084 with the operands that Inkling's kernels have, as close as it can come there and with nothing between, while the two other threads work.
// The thread that has the pair in the kernels issues it: unpack for HAZ-083, pack for HAZ-084. run.py includes this file in a copy of V3's driver, which that thread runs,
// and math is a helper and hands the results over. The thread holds its queue with SEMWAIT, pushes the whole sequence, and only then lets go. So no gap in the RISC-V code can help the pair.
// Word RESULT(case), and result vector 32 + case: wrong tries, the old value in the low half, neither in the high half, each at most 65,535.
// Words RESULT(16) to RESULT(19): the bits that each of CONFIG_WORDS holds. RESULT(20): tries that could not tell, because the right and the old value are the same in those bits.
//   case = 4 * (2 * way + gap) + helpers     way 0 out of the held queue, 1 out of the replay buffer     gap 0 nothing between, 1 as in the kernels
#pragma once
#include "../contention/help.h"
#define RESULT(c) (0x30100 + 4 * (c))
#include <utility>
#define INLINE [[gnu::always_inline]] static inline
constexpr int SLOT = 16;      // of the replay buffer. V3's driver uses the first ones of the unpack thread itself
template <int N> INLINE void gap() { if constexpr (N > 0) { TTI_NOP; gap<N - 1>(); } }
INLINE void gpr(unsigned r, unsigned v) { ckernel::regfile[r] = v; ckernel::sync_regfile_write(r); }
#ifdef TT_METAL_TTSIM
constexpr unsigned W(unsigned w) { return w == 0x18 ? 0x4c : w == 0x19 ? 0x4d : w == 0x15 || w == 0x7c ? 0x7d : w; }      // the simulator cannot read the pack words back, and there the helpers write 0x7c. It only shows that the program is right
#else
constexpr unsigned W(unsigned w) { return w; }
#endif
constexpr int HELPERS[4] = {4, 5, 8, 9};      // help.h's modes plus one: MULDMAREG, RDCFG, WRCFG with stores to Config, all in turn
constexpr unsigned HOLD = ckernel::semaphore::t6_sem(ckernel::semaphore::PACK_DONE);       // for performance events only, so nobody else uses it here
struct Kept {        // whatever the program writes and does not own
    static constexpr unsigned WORDS[] = {CONFIG_WORDS}, REGISTERS[] = {GENERAL_REGISTERS};
    unsigned word[sizeof(WORDS) / 4], reg[sizeof(REGISTERS) / 4];
    INLINE volatile unsigned *config() { return reinterpret_cast<volatile unsigned *>(ckernel::get_cfg_pointer()); }
    Kept() { for (unsigned i = 0; i < sizeof(word) / 4; i++) { word[i] = config()[WORDS[i]]; } for (unsigned i = 0; i < sizeof(reg) / 4; i++) { reg[i] = ckernel::regfile[REGISTERS[i]]; } }
    ~Kept() {
        ckernel::tensix_sync();
        for (unsigned i = 0; i < sizeof(word) / 4; i++) { config()[WORDS[i]] = word[i]; }
        for (unsigned i = 0; i < sizeof(reg) / 4; i++) { gpr(REGISTERS[i], reg[i]); }
    }
};
INLINE unsigned word_now(unsigned w) { return Kept::config()[w]; }
// A configuration word holds only the bits that the chip uses: on the card 0x18 never gave 0x3c3c3c3c back. So every program asks first, and compares those bits.
constexpr int WORD_COUNT = sizeof(Kept::WORDS) / 4;
static_assert(WORD_COUNT <= 4);
static unsigned held_bits[WORD_COUNT], cannot_tell;
constexpr int place(unsigned w) { int i = 0; while (Kept::WORDS[i] != w) { i++; } return i; }
#define BITS(w) held_bits[std::integral_constant<int, place(w)>::value]
static void learn() {
    for (int k = 0; k < WORD_COUNT; k++) {
        if (Kept::WORDS[k] == PACK_COUNTERS_SEC0_pack_reads_per_xy_plane_ADDR32) { continue; }      // only kept, never compared
        Kept::config()[Kept::WORDS[k]] = 0xffffffff;
        for (int i = 0; i < 100; i++) { held_bits[k] = word_now(Kept::WORDS[k]); }
    }
}
template <unsigned w> INLINE void word_set(unsigned v) { Kept::config()[w] = v; while (word_now(w) != (v & BITS(w))) {} }
INLINE void add(unsigned &half) { if (half < 0xffff) { half++; } }
struct Seen { unsigned old = 0, other = 0; };
INLINE void judge(Seen &s, unsigned got, unsigned want, unsigned old) { if (got != want) { if (got == old) { add(s.old); } else { add(s.other); } } }
// The queue takes fewer than 13 instructions: a longer sequence would wait for room, and nobody would let go. Such a P lets go itself, once its first ones are in (LETS_GO).
// Compares a configuration word. If its bits cannot tell the right value from the old one, that is counted apart: it is neither right nor wrong, and no pass.
template <unsigned w> INLINE void judge_word(Seen &s, unsigned want, unsigned old) {
    unsigned b = BITS(w);
    if ((want ^ old) & b) { judge(s, word_now(w) & b, want & b, old & b); } else { add(cannot_tell); }
}
// P: before(i), issue<gap, held>(), LENGTH<gap>() in Tensix instructions, check(s, i)
INLINE void let_go() { ckernel::semaphore_post(ckernel::semaphore::PACK_DONE); }
template <typename P, int WAY, int GAP, int H> static void tries() {
    Seen s;
    if constexpr (WAY == 1) { TTI_REPLAY(SLOT, P::template length<GAP>(), 0, 1); P::template issue<GAP, false>(); }
    helpers(HELPERS[H], ISSUER);
    for (int i = 0; i < SAME_LINES_TRIES; i++) {
        P::before(i);
        ckernel::tensix_sync();
        TTI_SEMWAIT(0x1ff, HOLD, ckernel::p_stall::STALL_ON_ZERO);
        if constexpr (WAY == 1) { TTI_REPLAY(SLOT, P::template length<GAP>(), 0, 0); } else { P::template issue<GAP, true>(); }
        if (WAY == 1 || !P::LETS_GO) { pause<7>(); let_go(); }
        ckernel::tensix_sync();
        ckernel::semaphore_get(ckernel::semaphore::PACK_DONE);
        P::check(s, i);
    }
    ckernel::store_blocking(reinterpret_cast<volatile std::uint32_t *>(RESULT(4 * (2 * WAY + GAP) + H)), s.old | s.other << 16);
}
template <typename P, int... C> static void cases(std::integer_sequence<int, C...>) { (tries<P, C / 8, C / 4 % 2, C % 4>(), ...); }
#define CASES(P) static void issue_all() { ask_helpers(ISSUER); for (int i = 16; i < 21; i++) { ckernel::store_blocking(reinterpret_cast<volatile std::uint32_t *>(RESULT(i)), 0); } { Kept k; learn(); TTI_SEMINIT(1, 0, HOLD); cases<P>(std::make_integer_sequence<int, 16>()); for (int i = 0; i < WORD_COUNT; i++) { ckernel::store_blocking(reinterpret_cast<volatile std::uint32_t *>(RESULT(16 + i)), held_bits[i]); } ckernel::store_blocking(reinterpret_cast<volatile std::uint32_t *>(RESULT(20)), cannot_tell); } helpers(0xff, ISSUER); helpers(0, ISSUER); }
#undef HELP_HERE
#define HELP_HERE() issue_all()
