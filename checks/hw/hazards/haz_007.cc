// HAZ-007 with an empty queue: SFPMUL, SFPSETEXP that overwrites its result, where the vector unit has nothing waiting. Is the second
// instruction then always one cycle behind the first? It is not if the RISC-V core fetches it later. SFPMAD.md:109
// The pair stands at each place of a 32-byte line of the core's program: vector k has the second instruction at word (k + 1) % 8.
// dst_reg[32..39]: eight RISC-V nops before the pair. [40..47]: two of them replaced by stores that push an SFPNOP each, as GCC does it for
// run-time operands. The value is the number of wrong tries in each lane.
#include "v3.h"
template <int AT, bool PUSH> [[gnu::noinline]] static void line(int k) {
    LOAD(0, RAW, ROW_IN(0)); LOAD(1, RAW, ROW_IN(1)); LOAD(2, RAW, ROW_IN(2)); LOAD(7, RAW, ROW_IN(3));
    TTI_SFPLOADI(4, 2, 0);
    TTI_SFPMUL(0, 1, 9, 3, 0); TTI_SFPNOP; TTI_SFPNOP;
    TTI_SFPSETEXP(0, 2, 3, 2); TTI_SFPMOV(0, 3, 6, 2);   // right
    for (int i = 0; i < TRIES; i++) {
        TTI_SFPMOV(0, 7, 3, 2);                           // what the register held before
        SETTLE; ckernel::tensix_sync();
        asm volatile(".balign 32\n\t.rept %c0\n\tnop\n\t.endr\n\t"
                     ".if %c1\n\tsw %3, 0(%2)\n\tsw %3, 0(%2)\n\t.else\n\tnop\n\tnop\n\t.endif\n\t"
                     ".ttinsn %4\n\t.ttinsn %5"
                     :: "i"(AT + 6), "i"(PUSH), "r"(ckernel::instrn_buffer), "r"(TT_OP_SFPNOP), "i"(TT_OP_SFPMUL(0, 1, 9, 3, 0)),
                     "i"(TT_OP_SFPSETEXP(0, 2, 3, 2)) : "memory");
        TTI_SFPNOP; TTI_SFPNOP;
        TTI_SFPXOR(0, 6, 3, 0);
        TTI_SFPSETCC(0, 3, 0, 2);
        TTI_SFPIADD(1, 4, 4, 5);
        ALL_ON;
    }
    TT_SFPSTORE(4, RAW, ckernel::ADDR_MOD_7, ROW_OUT(k));
    SETTLE; ckernel::tensix_sync();
}
template <bool P> static void all(int k) {
    line<0, P>(k); line<1, P>(k + 1); line<2, P>(k + 2); line<3, P>(k + 3); line<4, P>(k + 4); line<5, P>(k + 5); line<6, P>(k + 6); line<7, P>(k + 7);
}
// dst_reg[48..55]: the sequence of a generated program (card_l6_d6_05c05d0dfffa, seed 42) that was right on the card although it has the pair:
// SFPSTOCHRND, two stores that push the two SFPLOADI of a constant, SFPMUL with SFPSETMAN behind it. One thing changed at a time.
template <unsigned CONST, bool STORES, int FROM, int NEG, bool EXP> [[gnu::noinline]] static void like(int k) {
    constexpr unsigned lo = TT_OP_SFPLOADI(1, 2, CONST & 0xffff), hi = TT_OP_SFPLOADI(1, 8, CONST >> 16);
    LOAD(2, RAW, ROW_IN(2)); LOAD(7, RAW, ROW_IN(3)); LOAD(0, RAW, ROW_IN(3));
    TTI_SFPLOADI(5, 2, 0);
    TTI_SFPLOADI(1, 2, CONST & 0xffff); TTI_SFPLOADI(1, 8, CONST >> 16);
    TTI_SFPMUL(1, 7, 9, 6, NEG); TTI_SFPNOP; TTI_SFPNOP;
    if constexpr (EXP) { TTI_SFPSETEXP(0, 2, 6, 2); } else { TTI_SFPSETMAN(0, 2, 6, 0); }
    for (int i = 0; i < TRIES; i++) {
        TTI_SFPMOV(0, 7, 3, 2);
        SETTLE; ckernel::tensix_sync();
        TTI_SFP_STOCH_RND(0, 0, 9, 2, 1, 7);
        if constexpr (STORES) { ckernel::instrn_buffer[0] = lo; ckernel::instrn_buffer[0] = hi; }
        else { TTI_SFPLOADI(1, 2, CONST & 0xffff); TTI_SFPLOADI(1, 8, CONST >> 16); }
        TTI_SFPMUL(1, FROM, 9, 3, NEG);
        if constexpr (EXP) { TTI_SFPSETEXP(0, 2, 3, 2); } else { TTI_SFPSETMAN(0, 2, 3, 0); }
        TTI_SFPNOP; TTI_SFPNOP;
        TTI_SFPXOR(0, 6, 3, 0);
        TTI_SFPSETCC(0, 3, 0, 2);
        TTI_SFPIADD(1, 5, 5, 5);
        ALL_ON;
    }
    TT_SFPSTORE(5, RAW, ckernel::ADDR_MOD_7, ROW_OUT(k));
    SETTLE; ckernel::tensix_sync();
}
void program() {
    all<false>(0); all<true>(8);
    like<0xbf800000, true, 3, 1, false>(16); like<0xbf800000, false, 3, 1, false>(17); like<0x3fc01234, true, 3, 1, false>(18);
    like<0x3fc01234, false, 3, 1, false>(19); like<0x3fc01234, true, 0, 1, false>(20); like<0x3fc01234, true, 3, 0, false>(21);
    like<0x3fc01234, true, 3, 1, true>(22); like<0xbf800000, true, 0, 0, false>(23);
}
