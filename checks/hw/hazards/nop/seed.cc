// HAZ-030 with instructions as the wait: how many tries lack the new seed after so many NOPs, with the vector unit idle, or after so many SFPNOPs?
// Result vector k: wrong tries of N, in each lane, for WAIT[k / 2]: even k with NOP, odd k with SFPNOP. Vectors 20 and 21: the cycles that 800 of
// them took, from behind the write to an idle coprocessor.
#include "../v3.h"
constexpr int WAIT[] = {320, 480, 608, 704, 736, 768, 800, 832};       // multiples of 32, the length of the replay buffer
constexpr int N = TRIES > 200 ? 100 : 2;
INLINE void seed(unsigned s) { auto c = ckernel::get_cfg_pointer(); c[PRNG_SEED_Seed_Val_ADDR32] = s; (void)c[CFG]; }      // the read ends once the write is done
INLINE void until(unsigned from, unsigned cycles) { while (cycles_now() - from < cycles) { } }
#define RANDOM(r) TTI_SFPMOV(0, 9, r, 8)
#define R8(X) X X X X X X X X
INLINE void replay(int n) { for (; n; n -= 32) TTI_REPLAY(0, 32, 0, 0); }
void program() {
    for (int vector = 0; vector < 2; vector++) {
        TTI_REPLAY(0, 32, 0, 1);
        if (vector) { R8(TTI_SFPNOP; TTI_SFPNOP; TTI_SFPNOP; TTI_SFPNOP;) } else { R8(TTI_NOP; TTI_NOP; TTI_NOP; TTI_NOP;) }
        for (int w = 0; w < 8; w++) {
            int k = 2 * w + vector;
            TTI_SFPLOADI(4, 2, 0); TT_SFPSTORE(4, RAW, ckernel::ADDR_MOD_7, ROW_OUT(k));
            for (int i = 0; i < N; i++) {
                unsigned s = 0x12345 + 7919 * i, t;
                ckernel::tensix_sync(); t = cycles_now(); until(t, 4000);      // two writes within 1,800 cycles would be HAZ-031
                seed(s); t = cycles_now(); until(t, 4000);
                RANDOM(1);                                                     // what this seed gives when all is quiet
                ckernel::tensix_sync(); seed(~s * 77); t = cycles_now(); until(t, 4000);
                seed(s); replay(WAIT[w]); RANDOM(2);
                TTI_SFPXOR(0, 1, 2, 0);
                TT_SFPLOAD(4, RAW, ckernel::ADDR_MOD_7, ROW_OUT(k));
                TTI_SFPSETCC(0, 2, 0, 2); TTI_SFPIADD(1, 4, 4, 5); ALL_ON;
                TT_SFPSTORE(4, RAW, ckernel::ADDR_MOD_7, ROW_OUT(k));
            }
        }
        ckernel::tensix_sync(); unsigned t = cycles_now(); replay(800); ckernel::tensix_sync(); t = cycles_now() - t;
        SETTLE; ckernel::tensix_sync();
        dst_reg[52 + vector].mode<DataLayout::I32>() = vInt(int(t));
    }
}
