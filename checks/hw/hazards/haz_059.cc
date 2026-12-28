// HAZ-059: a semaphore says that a pack or an unpack is over, but it is not. SEMWAIT.md:105, STALLWAIT.md:251-252
//   A  PACR, SEMPOST. RISC-V sees the semaphore and reads the last packed word
//   B  UNPACR, SEMPOST. RISC-V sees the semaphore and writes over the last word of the input
// Result vectors: 5 for each: 0, 1, 3, 7 NOPs between the two, then the STALLWAIT that the row asks for. A counts in all lanes, B in the lane of that word.
#define SETUP(i)
#define BEFORE ""
#define FIRST ""
#define SECOND ""
#define AFTER ""
#define RESULTS 0
#include "unpack.h"
constexpr unsigned SEM = ckernel::semaphore::FPU_SFPU;     // V3's threads do not use it
template <bool PACKS, int D> static void run(int k) {
    volatile unsigned *l1 = (volatile unsigned *)PACKED;
    vInt wrong = 0;
    int c = 0;
    for (int i = 1; i <= TRIES; i++) {
        const unsigned before = PACKS ? 0xAAAA0000 : unsigned(i);
        for (int n = 0; n < 64; n++) l1[n] = before;
        while (l1[63] != before) ckernel::invalidate_data_cache();
        if constexpr (PACKS) { vInt v = i; dst_reg[116].mode<DataLayout::I32>() = v; dst_reg[117].mode<DataLayout::I32>() = v; }     // rows 232 to 235
        QUIET; ckernel::tensix_sync();
        if constexpr (PACKS) { TTI_PACR(0, 0, 0, 0, 0, 0, 15, 0, 0, 0, 0, 1); } else { TTI_UNPACR(0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 1); }
        if constexpr (D == 4) { TTI_STALLWAIT(ckernel::p_stall::STALL_SYNC, PACKS ? ckernel::p_stall::PACK : ckernel::p_stall::UNPACK); } else { gap<NOPS[D]>(); }
        TTI_SEMPOST(1 << SEM);
        while (ckernel::semaphore_read(SEM) == 0) {}
        if constexpr (PACKS) { ckernel::invalidate_data_cache(); c += l1[63] != unsigned(i); } else { l1[63] = 0xBBBB0000; }
        QUIET; ckernel::tensix_sync();
        TTI_SEMGET(1 << SEM);
        while (ckernel::semaphore_read(SEM) != 0) {}
        if constexpr (!PACKS) { v_if (vInt(dst_reg[79].mode<DataLayout::I32>()) != i) { wrong += 1; } v_endif; }                       // rows 156 to 159, odd columns
    }
    if constexpr (PACKS) wrong = c;
    dst_reg[32 + k].mode<DataLayout::I32>() = wrong;
}
void program() {
    ToL1 packer;
    run<true, 0>(0); run<true, 1>(1); run<true, 2>(2); run<true, 3>(3); run<true, 4>(4);
    run<false, 0>(5); run<false, 1>(6); run<false, 2>(7); run<false, 3>(8); run<false, 4>(9);
}
