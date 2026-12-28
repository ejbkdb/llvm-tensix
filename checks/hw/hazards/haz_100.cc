// HAZ-100: RISC-V stores to a general register, then WRCFG reads it, Auto TTSync off. ScalarUnit.md:49-58
// HAZ-101: SETDMAREG or LOADIND writes a register, then RISC-V stores to it. AutoTTSync.md:44
// HAZ-102: SETDMAREG writes a register, or WRCFG a configuration word, then RISC-V loads it. AutoTTSync.md:46-54
// HAZ-103: MOP, then RISC-V changes the MOP configuration. MOPExpander.md:248
// Result vectors: 5 for each pair in the order of `all`: 0, 1, 3, 7 RISC-V nops between, then the wait that the row asks for.
#include "v3.h"
#include "llk_math_eltwise_unary_datacopy.h"
enum { STORE_USE, SET_STORE, IND_STORE, SET_LOAD, CFG_LOAD, MOP_STORE };
template <int N> INLINE void idle() { if constexpr (N > 0) { asm volatile("addi x0, x0, 0"); idle<N - 1>(); } }
#define ADD(r) TT_OP_ADDDMAREG(0, G1, r, G1)
INLINE void mop_cfg(int i, unsigned v) { ((volatile unsigned *)TENSIX_MOP_CFG_BASE)[i] = v; }
#ifdef TT_METAL_TTSIM
template <unsigned> INLINE void ttsync() {}   // the simulator lacks the setting and needs none
#else
template <unsigned BITS> INLINE void ttsync() { ckernel::set_ttsync_enables<BITS>(); TTI_NOP; ckernel::tensix_sync(); }
#endif
template <int P, int D> static Count tries() {
    using namespace ckernel;
    Count c;
    volatile unsigned *l1 = (volatile unsigned *)L1_WORD; auto cfg = get_cfg_pointer();
    constexpr bool WAIT = D == 4;
    for (int i = 0; i < TRIES; i++) {
        unsigned old = 0x100 + i, want = 0x5A5A, got;
        *l1 = 0x51230000 + i; while (*l1 != 0x51230000u + i) invalidate_data_cache();
        gpr(G1, old); gpr(G3, L1_WORD >> 4); gpr(G4, 0);
        cfg[CFG] = old; while (cfg[CFG] != old) {}
        if constexpr (P == MOP_STORE) {
            old = 64; want = 32; gpr(G1, 0); gpr(G2, 1); gpr(G3, 2);
            mop_cfg(0, 1); mop_cfg(1, 32); mop_cfg(2, TT_OP_NOP); mop_cfg(3, TT_OP_NOP); mop_cfg(4, TT_OP_NOP);
            mop_cfg(5, ADD(G2)); mop_cfg(6, TT_OP_NOP); mop_cfg(7, ADD(G2)); mop_cfg(8, ADD(G2));
        }
        tensix_sync(); mop_sync();
        if constexpr (P == STORE_USE) {
            regfile[G1] = want;
            idle<NOPS[WAIT ? 0 : D]>();
            if constexpr (WAIT) { TTI_STALLWAIT(p_stall::STALL_CFG, p_stall::TRISC_CFG); }
            TTI_WRCFG(G1, 0, CFG); TTI_NOP;
            tensix_sync(); got = cfg[CFG];
        } else if constexpr (P == SET_STORE || P == IND_STORE) {
            if constexpr (P == SET_STORE) { old = (old & 0xffff0000) | 0x1111; TTI_SETDMAREG(0, 0x1111, 0, 2 * G1); } else { old = 0x51230000 + i; TTI_LOADIND(1, 2 * G4, 0, G1, G3); }
            idle<NOPS[WAIT ? 0 : D]>();
            if constexpr (WAIT) tensix_sync();
            regfile[G1] = want;
            for (unsigned t = cycles_now(); cycles_now() - t < 200;) {}
            tensix_sync(); got = regfile[G1];
        } else if constexpr (P == SET_LOAD) {
            TTI_SETDMAREG(0, 0x5A5A, 0, 2 * G1);
            idle<NOPS[WAIT ? 0 : D]>();
            if constexpr (WAIT) tensix_sync();
            got = regfile[G1];
        } else if constexpr (P == CFG_LOAD) {
            gpr(G2, want);
            tensix_sync();
            TTI_WRCFG(G2, 0, CFG);
            idle<NOPS[WAIT ? 0 : D]>();
            if constexpr (WAIT) { tensix_sync(); asm volatile("fence"); }
            got = cfg[CFG];
        } else {
            TTI_MOP(1, 0, 0);
            idle<NOPS[WAIT ? 0 : D]>();
            if constexpr (WAIT) mop_sync();
            mop_cfg(5, ADD(G3)); mop_cfg(7, ADD(G3)); mop_cfg(8, ADD(G3));
            mop_sync(); tensix_sync(); got = regfile[G1];
        }
        tensix_sync();
        note(c, got, want, old);
    }
    return c;
}
template <int P> static void pair(int k) { pack(k, tries<P, 0>()); pack(k + 1, tries<P, 1>()); pack(k + 2, tries<P, 2>()); pack(k + 3, tries<P, 3>()); pack(k + 4, tries<P, 4>()); }
void program() {
    Restore r;
    // The kernel library never turns Auto TTSync on in V3's driver, so off is what it was.
    ttsync<0>();
    pair<STORE_USE>(0); pair<MOP_STORE>(25);
    ttsync<ckernel::TRACK_ALL>();
    pair<SET_STORE>(5); pair<SET_LOAD>(15); pair<CFG_LOAD>(20);
#ifndef TT_METAL_TTSIM
    pair<IND_STORE>(10);   // the simulator has no LOADIND
#endif
    ttsync<0>();
    // V3's driver needs its own MOP for the next program. The configuration cannot be read back, so this is the driver's own call.
    constexpr std::uint32_t raw = static_cast<std::uint32_t>(DataFormat::Int32);
    _llk_math_eltwise_unary_datacopy_init_<ckernel::DataCopyType::A2D, true>(ckernel::make_tensor_shape_from_legacy(ckernel::FACE_R_DIM, 4), raw);
}
