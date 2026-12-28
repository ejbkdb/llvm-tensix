// Two helper threads for the hazard programs: while one thread, usually math, runs its program, the two others keep general registers and
// the scalar and configuration units busy. run.py puts HELP_HERE() into a copy of V3's driver, on both threads, in every step.
#pragma once
#include <cstdint>
// Without a pause of changing length the tries of a program run in step with the helpers: on 28 December a pair was wrong exactly once in each of 16 rows of 200,000 tries, so each row met the
// same few situations again and again. pause<BITS>() takes 0 to 2^BITS - 1 turns of a loop. The numbers are a linear congruential generator's, whose upper bits are the better ones. Not inlined: the pack thread has no room for 32 copies.
#ifndef PAUSE_SEED
#define PAUSE_SEED 1
#endif
[[maybe_unused]] static unsigned chance = PAUSE_SEED;
template <int BITS> [[gnu::noinline]] static void pause() { chance = chance * 1664525u + 1013904223u; for (unsigned k = chance >> (32 - BITS); k; k--) { asm volatile("nop"); } }
#define HELP_MODE 0x30040      // math thread: 0 nothing yet, 0xff finished, otherwise the mode + 1
#define HELP_SEEN(t) (0x30050 + 16 * (t))   // helper thread: the last word it saw in HELP_MODE
constexpr int MODES = 7;
#ifdef TT_METAL_TTSIM
#define HELP_WORD THCON_SEC1_REG3_Base_address_ADDR32
#else
#define HELP_WORD SCRATCH_SEC1_val_ADDR32
#endif
// 0 the helpers sleep   1 SETDMAREG   2 ADDDMAREG   3 MULDMAREG   4 RDCFG   5 RISC-V stores to registers   6 all of these in turn
// 7 WRCFG and RISC-V stores to Config   8 all of 1 to 5 and 7 in turn. These two are for checks/hw/same_lines; run.py here goes up to MODES
#define WRITE_SET TTI_SETDMAREG(0, 0x1234, 0, LO_16(62)); TTI_SETDMAREG(0, 0x4321, 0, HI_16(62));
#define WRITE_ADD TTI_ADDDMAREG(0, 62, 61, 61); TTI_ADDDMAREG(0, 63, 61, 61);
#define WRITE_MUL TTI_MULDMAREG(0, 62, 61, 61); TTI_MULDMAREG(0, 63, 61, 61);
#define WRITE_CFG TTI_RDCFG(62, HELP_WORD); TTI_RDCFG(63, HELP_WORD);
#define WRITE_WORD TTI_WRCFG(62, 0, HELP_WORD); TTI_WRCFG(63, 0, HELP_WORD);
#define EIGHT(X) X X X X X X X X
[[maybe_unused]] static void help(int thread) {
    using namespace ckernel;
    auto at = [](std::uint32_t a) { return reinterpret_cast<volatile std::uint32_t*>(a); };
    std::uint32_t kept[3] = {regfile[61], regfile[62], regfile[63]}, last = 0, word = get_cfg_pointer()[HELP_WORD];
    for (;;) {
        invalidate_data_cache();
        std::uint32_t m = load_blocking(at(HELP_MODE));
        if (m != last) { tensix_sync(); store_blocking(at(HELP_SEEN(thread)), m); last = m; }
        if (m == 0xff) { break; }
        if (m == 2 || m == 7 || m == 9) { EIGHT(WRITE_SET) }
        if (m == 3 || m == 7 || m == 9) { EIGHT(WRITE_ADD) }
        if (m == 4 || m == 7 || m == 9) { EIGHT(WRITE_MUL) }
        if (m == 5 || m == 7 || m == 9) { EIGHT(WRITE_CFG) }
        if (m == 6 || m == 7 || m == 9) { for (int i = 0; i < 16; i++) { regfile[62] = i; regfile[63] = i; } }
        if (m == 8 || m == 9) { EIGHT(WRITE_WORD) for (int i = 0; i < 4; i++) { get_cfg_pointer()[HELP_WORD] = i; } }
    }
    tensix_sync();
    get_cfg_pointer()[HELP_WORD] = word;
    regfile[61] = kept[0]; regfile[62] = kept[1]; regfile[63] = kept[2];
    sync_regfile_write(63);
    // The next step must not see this one's end.
    while (load_blocking(at(HELP_MODE)) == 0xff) { invalidate_data_cache(); }
    store_blocking(at(HELP_SEEN(thread)), 0);
}
// If another thread than math runs the program, nobody knows who comes first, and the words may be left from a job that was stopped. So `me` begins with ask_helpers, a helper with await_start.
[[maybe_unused]] static void ask_helpers(int me) {
    auto at = [](std::uint32_t a) { return reinterpret_cast<volatile std::uint32_t*>(a); };
    ckernel::store_blocking(at(HELP_MODE), 0);
    for (int t = 0; t < 3; t++) { if (t != me) { ckernel::store_blocking(at(HELP_SEEN(t)), 1); } }
    for (int t = 0; t < 3; t++) { while (t != me && ckernel::load_blocking(at(HELP_SEEN(t))) != 0) { ckernel::invalidate_data_cache(); } }
}
[[maybe_unused]] static void await_start(int thread) {
    auto at = [](std::uint32_t a) { return reinterpret_cast<volatile std::uint32_t*>(a); };
    while (ckernel::load_blocking(at(HELP_SEEN(thread))) != 1) { ckernel::invalidate_data_cache(); }
    ckernel::store_blocking(at(HELP_SEEN(thread)), 0);
}
#ifndef HELP_HERE
#define HELP_HERE() help(COMPILE_FOR_TRISC)
#endif
// me: the thread that runs the program
[[maybe_unused]] static void helpers(std::uint32_t m, int me = 1) {
    auto at = [](std::uint32_t a) { return reinterpret_cast<volatile std::uint32_t*>(a); };
    ckernel::store_blocking(at(HELP_MODE), m);
    for (int t = 0; t < 3; t++) { while (t != me && ckernel::load_blocking(at(HELP_SEEN(t))) != m) { ckernel::invalidate_data_cache(); } }
}
