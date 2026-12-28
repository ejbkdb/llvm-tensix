// Is the late writer held at all? Cycles for 100 replays of 32 instructions: 16 times SFPMUL L2 or SFPSWAP, and an SFPMAD that has to wait for it or not.
// Result vectors: 0 SFPMOVs only   1 SFPMUL L2, SFPMAD of other registers   2 SFPMUL L2, SFPMAD of L2   3 SFPSWAP of other registers, SFPMAD
//                 4 SFPMOV, SFPMAD   5 SFPMUL L2, SFPMAD of L2, NOP, SFPMOV, eight times
#include "../v3.h"
#define T8(X) X X X X X X X X
#define SQUARE TTI_SFPMUL(2, 2, 9, 2, 0)
#define FREE TTI_SFPMAD(3, 4, 5, 1, 0)
#define NEEDS TTI_SFPMAD(2, 4, 5, 1, 0)
#define OTHER TTI_SFPMOV(0, 6, 7, 0)
template <class A> static void timed(int k, A fill) {
    TTI_REPLAY(0, 32, 0, 1); fill();
    unsigned least = ~0u;
    for (int i = 0; i < 20; i++) {
        SETTLE; ckernel::tensix_sync();
        unsigned t = cycles_now();
        for (int j = 0; j < 100; j++) TTI_REPLAY(0, 32, 0, 0);
        ckernel::tensix_sync();
        t = cycles_now() - t;
        least = t < least ? t : least;
    }
    SETTLE; ckernel::tensix_sync();
    dst_reg[32 + k].mode<DataLayout::I32>() = vInt(int(least));
}
void program() {
    timed(0, [] { T8(OTHER; OTHER; OTHER; OTHER;) });
    timed(1, [] { T8(SQUARE; FREE; SQUARE; FREE;) });
    timed(2, [] { T8(SQUARE; NEEDS; SQUARE; NEEDS;) });
    timed(3, [] { T8(TTI_SFPSWAP(0, 6, 7, 0); FREE; TTI_SFPSWAP(0, 6, 7, 0); FREE;) });
    timed(4, [] { T8(OTHER; FREE; OTHER; FREE;) });
    timed(5, [] { T8(SQUARE; NEEDS; TTI_NOP; OTHER;) });
}
