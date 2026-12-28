// HAZ-086: REG2FLOP to configuration, then RDCFG of the word. REG2FLOP.md:131
// HAZ-087: LOADIND, LOADREG or ATINCGET, then an instruction that reads or writes the register. LOADIND.md:68, LOADREG.md:50, ATINCGET.md:64
// Result vectors: 6 for each pair in the order of `all`: 0, 1, 3, 7, 15 NOPs between, then the row's STALLWAIT.
#include "v3.h"
constexpr unsigned UNP = THCON_SEC0_REG3_Base_address_ADDR32;  // REG2FLOP reaches only words from 64 on. The unpacker gets this one anew for each tile
enum { FLOP, IND, IND_WRITE, REG, ATOMIC };
template <int P, int D> static Count tries() {
    Count c;
    volatile unsigned *l1 = (volatile unsigned *)L1_WORD;
    auto cfg = ckernel::get_cfg_pointer();
    unsigned reg = *(volatile unsigned *)RISCV_DEBUG_REG_SOFT_RESET_0;
    for (int i = 0; i < TRIES; i++) {
        unsigned val = 0x51230000 + i, old = 0x100 + (i & 0xff), want = val;
        *l1 = val; while (*l1 != val) { ckernel::invalidate_data_cache(); }
        gpr(G1, old); gpr(G2, 0); gpr(G3, L1_WORD >> 4); gpr(G4, 0);
        if constexpr (P == FLOP) { cfg[UNP] = old; while (cfg[UNP] != old) {} gpr(G1, val); }
        ckernel::tensix_sync();
        if constexpr (P == FLOP) { TTI_REG2FLOP(1, 0, 0, 0, UNP - THCON_CFGREG_BASE_ADDR32, G1); }
        if constexpr (P == IND || P == IND_WRITE) { TTI_LOADIND(1, 2 * G4, 0, G1, G3); }
        if constexpr (P == REG) { TTI_LOADREG(G1, (RISCV_DEBUG_REG_SOFT_RESET_0 & 0xfffff) >> 2); want = reg; }
        if constexpr (P == ATOMIC) { TTI_ATINCGET(0, 31, 0, G1, G3); }
        if constexpr (D < 5) gap<NOPS[D]>();
        else if constexpr (P == FLOP) { TTI_STALLWAIT(ckernel::p_stall::STALL_CFG, ckernel::p_stall::THCON); }
        else { TTI_STALLWAIT(ckernel::p_stall::STALL_THCON, ckernel::p_stall::THCON); }
        if constexpr (P == FLOP) { TTI_RDCFG(G2, UNP); }
        else if constexpr (P == IND_WRITE) { TTI_SETDMAREG(0, 0x7777, 0, 2 * G1); TTI_SETDMAREG(0, 0x7777, 0, 2 * G1 + 1); want = 0x77777777; old = val; }
        else { TTI_ADDDMAREG(0, G2, G4, G1); }
        ckernel::tensix_sync();
        unsigned got = P == IND_WRITE ? ckernel::regfile[G1] : ckernel::regfile[G2];
        note(c, got, want, old);
    }
    return c;
}
template <int P> static void pair(int k) {
    pack(k, tries<P, 0>()); pack(k + 1, tries<P, 1>()); pack(k + 2, tries<P, 2>()); pack(k + 3, tries<P, 3>()); pack(k + 4, tries<P, 4>()); pack(k + 5, tries<P, 5>());
}
void program() {
    unsigned was = ckernel::get_cfg_pointer()[UNP];
    pair<FLOP>(0); pair<IND>(6); pair<IND_WRITE>(12); pair<REG>(18); pair<ATOMIC>(24);   // the simulator has none of the first instructions
    ckernel::tensix_sync();
    ckernel::get_cfg_pointer()[UNP] = was;
}
