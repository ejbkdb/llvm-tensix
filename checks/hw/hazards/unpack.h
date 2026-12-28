// Lets the math thread start unpacker 0 itself, so that a pair of an UNPACR to Dst and another instruction runs in one thread.
// Configuration context 0, as V3's unpack thread leaves it when its tiles are done, but writing to Dst: 256 words from V3's first input tile to
// rows 144 to 159. That is V3's status tile, which nothing reads while a program runs. 256 words are what the unpack thread's counters say: an
// UNPACR in the mode that the kernel library uses takes the counters of thread 0, whichever thread issues it (UNPACR_Regular.md, WhichADC).
#pragma once
#include "pair.h"
#define UNPACK_ROW 144   // bit 4 is set, so that a wrong SetOvrdWithAddr shows (HAZ-069)
struct Unpack {
    static constexpr unsigned WORDS[] = {THCON_SEC0_REG2_Unpack_if_sel_cntx0_ADDR32, THCON_SEC0_REG3_Base_address_ADDR32, THCON_SEC0_REG5_Dest_cntx0_address_ADDR32};
    unsigned was[3];
    Unpack() {
        volatile std::uint32_t *cfg = ckernel::get_cfg_pointer();
        for (unsigned t = cycles_now(); cycles_now() - t < 5000;) {}   // the unpack thread is setting its context back after the last tile
        ckernel::tensix_sync();
        for (int i = 0; i < 3; i++) was[i] = cfg[WORDS[i]];
        cfg[WORDS[0]] = was[0] | THCON_SEC0_REG2_Unpack_if_sel_cntx0_MASK;
        cfg[WORDS[1]] = V3_IN / 16 - 1;
        cfg[WORDS[2]] = (was[2] & ~THCON_SEC0_REG5_Dest_cntx0_address_MASK) | 16 * (4 + UNPACK_ROW + ckernel::get_dest_buffer_base());
        (void)cfg[WORDS[2]];
        TTI_SETC16(UNPACK_MISC_CFG_CfgContextOffset_0_ADDR32, 0);
        TTI_SETC16(SRCA_SET_Base_ADDR32, 0);     // SetOvrdWithAddr off: rows are not renumbered
        // For HAZ-096: what the scalar unit writes over the last four words of the input, their right values, and their address.
        const volatile unsigned *last = (const volatile unsigned *)(V3_IN + 4 * 252);
        for (unsigned i = 0; i < 4; i++) { gpr(G1 + i, ~last[i]); gpr(24 + i, last[i]); }
        gpr(20, unsigned(last) / 16); gpr(21, 0);
        QUIET;
    }
    ~Unpack() {
        ckernel::tensix_sync();
        for (int i = 0; i < 3; i++) ckernel::get_cfg_pointer()[WORDS[i]] = was[i];
        TTI_SETC16(SRCA_SET_Base_ADDR32, 4);
    }
};

// Unpacks to the source registers, for HAZ-063, 064 and 066. The numbers become 19-bit floats on the way (FP32 to TF32).
template <int N> struct Changed : Unpack {
    const unsigned (&words)[N];
    unsigned before[N];
    Changed(const unsigned (&w)[N]) : words(w) { ckernel::tensix_sync(); for (int i = 0; i < N; i++) before[i] = ckernel::get_cfg_pointer()[w[i]]; }
    ~Changed() { QUIET; ckernel::tensix_sync(); for (int i = 0; i < N; i++) ckernel::get_cfg_pointer()[words[i]] = before[i]; }
    static void set(unsigned word, unsigned shift, unsigned mask, unsigned value) {
        volatile std::uint32_t *cfg = ckernel::get_cfg_pointer();
        cfg[word] = (cfg[word] & ~mask) | value << shift;
        (void)cfg[word];
    }
};
#define SET(field, value) set(field##_ADDR32, field##_SHAMT, field##_MASK, value)
constexpr unsigned FP32 = unsigned(DataFormat::Float32), TF32 = unsigned(DataFormat::Tf32), INT32 = unsigned(DataFormat::Int32);
// Unpacker 1, 256 words: rows 0 to 15. This thread's own counters: V3 never sets the unpack thread's for this unpacker. Its output address is zero since the reset: the kernel library never writes it.
constexpr unsigned WORDS_B[] = {THCON_SEC1_REG0_TileDescriptor_ADDR32, THCON_SEC1_REG2_Out_data_format_ADDR32, THCON_SEC1_REG3_Base_address_ADDR32};
struct ToSrcB : Changed<3> {
    ToSrcB() : Changed(WORDS_B) {
        set(THCON_SEC1_REG0_TileDescriptor_ADDR32, 0, 15, FP32);
        SET(THCON_SEC1_REG2_Out_data_format, TF32);
        SET(THCON_SEC1_REG3_Base_address, V3_IN / 16 - 1);
        TTI_SETC16(SRCA_SET_Base_ADDR32, 4);     // the kernel library's setting. Only an unpack to Dst needs the other one
        TTI_SETADCXX(ckernel::p_setadc::UNP_B, 255, 0);
        QUIET;
    }
};
// Unpacker 0, configuration context 1, 256 words: rows 0 to 15. Context 0 still writes Dst, and each context has its own formats, which the simulator lacks.
constexpr unsigned WORDS_A[] = {THCON_SEC0_REG2_Ovrd_data_format_ADDR32, THCON_SEC0_REG2_Unpack_if_sel_cntx1_ADDR32, THCON_SEC0_REG3_Base_cntx1_address_ADDR32,
                                THCON_SEC0_REG5_Dest_cntx1_address_ADDR32, THCON_SEC0_REG7_Unpack_data_format_cntx0_ADDR32, THCON_SEC0_REG7_Unpack_data_format_cntx1_ADDR32};
struct ToSrcA : Changed<6> {
    ToSrcA() : Changed(WORDS_A) {
        SET(THCON_SEC0_REG7_Unpack_data_format_cntx0, INT32); SET(THCON_SEC0_REG7_Unpack_out_data_format_cntx0, INT32);
        SET(THCON_SEC0_REG7_Unpack_data_format_cntx1, FP32); SET(THCON_SEC0_REG7_Unpack_out_data_format_cntx1, TF32);
        SET(THCON_SEC0_REG2_Ovrd_data_format, 1);
        SET(THCON_SEC0_REG2_Unpack_if_sel_cntx1, 0);
        SET(THCON_SEC0_REG3_Base_cntx1_address, V3_IN / 16 - 1);
        SET(THCON_SEC0_REG5_Dest_cntx1_address, 4 * 16);     // row 0: the unpacker takes 4 off (UNPACR_Regular.md, "Output rows 0 to 3")
        QUIET;
    }
};
// Packs rows 232 to 235 of Dst into 256 bytes of L1 and unpacks them again, as the last 64 words of an unpack to Dst: rows 156 to 159. The packer
// keeps the formats of V3's pack thread. L1: V3's first output tile, which the packer writes after the program has ended.
// Registers 22 and 23: the word with the edge mask, with no column let through and as it was (HAZ-089).
constexpr unsigned WORDS_P[] = {THCON_SEC0_REG1_L1_Dest_addr_ADDR32};
constexpr unsigned PACKED = V3_OUT + 0x800;
struct ToL1 : Changed<1> {
    // The first row that the packer reads. Written as the kernel library does it, by the configuration unit: the simulator lets no processor read this word.
    static void from(unsigned row) { gpr(G1, row + ckernel::get_dest_buffer_base()); TTI_WRCFG(G1, 0, DEST_TARGET_REG_CFG_PACK_SEC0_Offset_ADDR32); TTI_NOP; TTI_NOP; }
    ~ToL1() { QUIET; from(0); }
    ToL1() : Changed(WORDS_P) {
        set(THCON_SEC0_REG1_L1_Dest_addr_ADDR32, 0, ~0u, 1u << 31 | (PACKED / 16 - 1));
        from(232);
        TTI_SETADCXX(ckernel::p_setadc::PAC, 15, 0);           // this thread's own counters: 16 numbers of each row, from the first row and tile
        TTI_SETADCXY(ckernel::p_setadc::PAC, 0, 0, 0, 0, 0b1010);
        TTI_SETADCZW(ckernel::p_setadc::PAC, 0, 0, 0, 0, 0b1111);
        SET(THCON_SEC0_REG3_Base_address, (PACKED - 768) / 16 - 1);
        const unsigned edge = ckernel::get_cfg_pointer()[PCK_EDGE_OFFSET_SEC0_mask_ADDR32];
        gpr(22, edge & ~PCK_EDGE_OFFSET_SEC0_mask_MASK); gpr(23, edge);
        QUIET;
    }
};
#undef SET
