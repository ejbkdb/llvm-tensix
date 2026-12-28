// Helpers for the programs that try rows of spec/hazards.md. Each repeats a pair of instructions many times and counts wrong results.
#pragma once
#include "../programs/v3.h"
#include "../../v3/driver/layout.h"
#ifdef TT_METAL_TTSIM
constexpr int TRIES = 20;     // the simulator does not model the hazards. There a run only shows that the program itself is right.
#else
constexpr int TRIES = 20000;
#endif
constexpr unsigned G1 = 56, G2 = 57, G3 = 58, G4 = 59;  // general registers that the kernel library's math thread does not use
#ifdef TT_METAL_TTSIM
constexpr unsigned CFG = THCON_SEC0_REG3_Base_address_ADDR32;                        // the simulator lacks the word below. This one belongs to an unpacker at rest
#else
constexpr unsigned CFG = SCRATCH_SEC0_val_ADDR32;       // a configuration word without a function
#endif
struct Restore { unsigned was = ckernel::get_cfg_pointer()[CFG]; ~Restore() { ckernel::tensix_sync(); ckernel::get_cfg_pointer()[CFG] = was; } };
#define INLINE [[gnu::always_inline]] static inline
template <int N> INLINE void gap() { if constexpr (N > 0) { TTI_NOP; gap<N - 1>(); } }
INLINE void gpr(unsigned r, unsigned v) { ckernel::regfile[r] = v; ckernel::sync_regfile_write(r); }
INLINE unsigned cycles_now() { return *(volatile unsigned *)0xFFB121F0; }  // RISCV_DEBUG_REG_WALL_CLOCK_L
// What the units are doing when the pair arrives.
//   0 nothing    1 the scalar unit multiplies    2 the configuration unit reads into other registers    3 both
template <int C> INLINE void before() {
    if constexpr (C & 1) { TTI_MULDMAREG(0, G4, G3, G3); }
    if constexpr (C & 2) { TTI_RDCFG(G4, CFG); TTI_RDCFG(G4, CFG); TTI_RDCFG(G4, CFG); }
}
struct Count { int old = 0, other = 0; };
INLINE void note(Count &c, unsigned got, unsigned want, unsigned old) { if (got != want) { if (got == old) c.old++; else c.other++; } }
// Every lane of two result vectors: how often the old value was seen, and how often neither.
INLINE void report(int k, Count c) { dst_reg[32 + k].mode<DataLayout::I32>() = vInt(c.old); dst_reg[33 + k].mode<DataLayout::I32>() = vInt(c.other); }
// Both counts in one result vector: the old value in the low half, neither in the high half. TRIES is below 65,536.
INLINE void pack(int k, Count c) { dst_reg[32 + k].mode<DataLayout::I32>() = vInt(int(unsigned(c.old) | unsigned(c.other) << 16)); }
// The distances that the longer programs try.
constexpr int NOPS[] = {0, 1, 3, 7, 15};
#define L1_WORD (V3_OUT + 0x800)   // V3's own output tile. The packer writes it after the program has ended
