// HAZ-030: how long after a write of the seed does each lane of the vector unit's random numbers have it? VectorUnit.md:306-310 says that
// lane 31 has it after about 280 cycles and lane 0 after about 780. The kernel library waits 600 instructions (init_prng_seed).
// Results: how often a lane's first number differs from the one after 4,000 cycles, for the waits below. Vector 10 is for
// init_prng_seed itself, vector 11 the smallest and vector 12 the largest number of cycles it took.
#include "v3.h"
constexpr int WAIT[] = {200, 300, 400, 500, 600, 700, 750, 800, 900, 1200};
constexpr int N = TRIES > 200 ? TRIES / 100 : 2;
INLINE void seed(unsigned s) { ckernel::get_cfg_pointer()[PRNG_SEED_Seed_Val_ADDR32] = s; }
INLINE void until(unsigned from, unsigned cycles) { while (cycles_now() - from < cycles) { } }
#define RANDOM(r) TTI_SFPMOV(0, 9, r, 8)
static void one(int w, unsigned s, int k, unsigned &least, unsigned &most) {
    ckernel::tensix_sync();
    unsigned t = cycles_now();
    until(t, 4000);                             // two writes of the seed within 1,800 cycles would be HAZ-031
    t = cycles_now();
    seed(s);
    until(t, 4000);
    RANDOM(1);                                  // what this seed gives when all is quiet
    SETTLE; ckernel::tensix_sync();
    t = cycles_now();
    seed(~s * 77);                              // another state
    until(t, 4000);
    t = cycles_now();
    if (w) { seed(s); until(t, w); }
    else {
        ckernel::init_prng_seed(s);
        ckernel::tensix_sync();
        unsigned d = cycles_now() - t;
        least = d < least ? d : least; most = d > most ? d : most;
    }
    RANDOM(2);
    TTI_SFPXOR(0, 1, 2, 0);
    TT_SFPLOAD(4, RAW, ckernel::ADDR_MOD_7, ROW_OUT(k));
    TTI_SFPSETCC(0, 2, 0, 2);
    TTI_SFPIADD(1, 4, 4, 5);
    ALL_ON;
    TT_SFPSTORE(4, RAW, ckernel::ADDR_MOD_7, ROW_OUT(k));
}
void program() {
    unsigned least = ~0u, most = 0;
    for (int k = 0; k < 11; k++) {
        TTI_SFPLOADI(4, 2, 0);
        TT_SFPSTORE(4, RAW, ckernel::ADDR_MOD_7, ROW_OUT(k));
        for (int i = 0; i < N; i++) one(k < 10 ? WAIT[k] : 0, 0x12345 + 7919 * i, k, least, most);
    }
    SETTLE; ckernel::tensix_sync();
    dst_reg[43].mode<DataLayout::I32>() = vInt(int(least)); dst_reg[44].mode<DataLayout::I32>() = vInt(int(most));
}
