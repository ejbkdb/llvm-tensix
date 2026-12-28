// HAZ-031: the seed of the random numbers is written twice. From which distance on does the second one count in full? VectorUnit.md:310
// Results: in how many of the tries a lane's first number, 4,000 cycles after the second write, is not the one that seed gives alone.
#include "v3.h"
constexpr int APART[] = {0, 100, 300, 600, 900, 1200, 1500, 1700, 1800, 2500};
constexpr int N = TRIES > 200 ? TRIES / 200 : 2;
INLINE void seed(unsigned s) { ckernel::get_cfg_pointer()[PRNG_SEED_Seed_Val_ADDR32] = s; }
INLINE void quiet(unsigned cycles) { for (unsigned t = cycles_now(); cycles_now() - t < cycles;) {} }
#define RANDOM(r) TTI_SFPMOV(0, 9, r, 8)
void program() {
    for (int k = 0; k < 10; k++) {
        TTI_SFPLOADI(4, 2, 0);
        for (int i = 0; i < N; i++) {
            unsigned s = 0x12345 + 7919 * i;
            ckernel::tensix_sync(); quiet(4000);
            seed(s); quiet(4000);
            RANDOM(1);
            SETTLE; ckernel::tensix_sync();
            seed(~s * 77); quiet(APART[k]); seed(s); quiet(4000);
            RANDOM(2);
            TTI_SFPXOR(0, 1, 2, 0);
            TTI_SFPSETCC(0, 2, 0, 2); TTI_SFPIADD(1, 4, 4, 5); ALL_ON;
        }
        TT_SFPSTORE(4, RAW, ckernel::ADDR_MOD_7, ROW_OUT(k));
    }
    SETTLE; ckernel::tensix_sync();
}
