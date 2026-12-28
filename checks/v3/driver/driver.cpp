// V3's driver, always built by GCC. It runs many small vector programs, one per step, on one Tensix core.
//
// The host writes three tiles of raw 32-bit words, then the step number into GO. For each step:
//   unpack  moves the tiles into Dest: dst_reg[0..31] input, dst_reg[32..63] output (filled with a pattern),
//           dst_reg[64..95] status (random words)
//   math    sets everything about addressing anew, because the last program may have changed it: the Dst counter, the copy's own
//           address modes and loop, and then all eight address modes to "add nothing". Without this, programs after one that changed
//           them read and write the wrong places with both compilers alike, and agree (FND-021; planted in checks/H0/spoil);
//           fills L0 to L7 from the status tile, so that reading an undefined register shows; runs the program; then writes 1
//           into dst_reg[72], which reaches a lane only if the program left that lane enabled
//   pack    moves the three tiles back to memory, then writes the step number into DONE
// NOW holds the number of the program that is running. It stays readable while the card runs.
#include <cstdint>

#include "ckernel.h"
#include "ckernel_defs.h"
#include "ckernel_ops.h"
#include "llk_defs.h"
#include "params.h"
#include "layout.h"

std::uint32_t unp_cfg_context = 0;
std::uint32_t pack_sync_tile_dst_ptr = 0;
std::uint32_t math_sync_tile_dst_index = 0;

namespace {
constexpr std::uint32_t RAW = static_cast<std::uint32_t>(DataFormat::Int32);
constexpr std::uint32_t TILES = 3, TILE_BYTES = 4096;

volatile std::uint32_t* word(std::uint32_t address) { return reinterpret_cast<volatile std::uint32_t*>(address); }

// Waits for step `n`. Returns the program to run, or V3_STOP.
std::uint32_t wait_go(std::uint32_t n) {
    for (;;) {
        ckernel::invalidate_data_cache();
        std::uint32_t go = ckernel::load_blocking(word(V3_GO));
        if (go == V3_STOP) {
            return V3_STOP;
        }
        if (go == n) {
            return ckernel::load_blocking(word(V3_PROGRAM));
        }
    }
}
}  // namespace

#ifdef LLK_TRISC_UNPACK
#include "llk_unpack_A.h"
#include "llk_unpack_common.h"

void run_kernel(RUNTIME_PARAMETERS) {
    using namespace ckernel;
    _llk_unpack_hw_configure_<is_fp32_dest_acc_en>(RAW, RAW, RAW, RAW, FACE_R_DIM, FACE_R_DIM, 4, 4);
    _llk_unpack_A_init_<BroadcastType::NONE, false, EltwiseBinaryReuseDestType::NONE, true>(
        0, 0, make_tensor_shape_from_legacy(FACE_R_DIM, 4), RAW, RAW);
    for (std::uint32_t n = 1; wait_go(n) != V3_STOP; n++) {
        for (std::uint32_t t = 0; t < TILES; t++) {
            _llk_unpack_A_<BroadcastType::NONE, false, EltwiseBinaryReuseDestType::NONE, true>(
                L1_ADDRESS(V3_IN + t * TILE_BYTES), RAW, RAW);
        }
    }
}
#endif

#ifdef LLK_TRISC_MATH
#include "llk_math_common.h"
#include "llk_math_eltwise_unary_datacopy.h"
#include "llk_math_eltwise_unary_sfpu.h"

extern "C" void (*const v3_programs[])();

void run_kernel(RUNTIME_PARAMETERS) {
    using namespace ckernel;
    constexpr std::uint32_t f32 = static_cast<std::uint32_t>(DataFormat::Float32);
    _llk_math_pack_sync_init_<dest_sync, is_fp32_dest_acc_en>();
    _llk_math_hw_configure_<is_fp32_dest_acc_en>(f32, f32);
    std::uint32_t p;
    for (std::uint32_t n = 1; (p = wait_go(n)) != V3_STOP; n++) {
        store_blocking(word(V3_NOW), p);
        _llk_math_wait_for_dest_available_<dest_sync>();
        TTI_STALLWAIT(p_stall::STALL_CFG, p_stall::MATH | p_stall::WAIT_SFPU);  // the hardware does not order SETC16 after these
        _llk_math_eltwise_unary_datacopy_init_<DataCopyType::A2D, is_fp32_dest_acc_en>(make_tensor_shape_from_legacy(FACE_R_DIM, 4), RAW);
        for (std::uint32_t t = 0; t < TILES; t++) {
            _llk_math_eltwise_unary_datacopy_<DataCopyType::A2D, dest_sync, is_fp32_dest_acc_en, BroadcastType::NONE, true>(t, RAW, RAW);
        }
        TTI_STALLWAIT(p_stall::STALL_CFG, p_stall::MATH);
        _llk_math_eltwise_unary_sfpu_init_once_();
        constexpr addr_mod_t still = {};
        still.set(ADDR_MOD_0); still.set(ADDR_MOD_1); still.set(ADDR_MOD_2); still.set(ADDR_MOD_3);
        still.set(ADDR_MOD_4); still.set(ADDR_MOD_5); still.set(ADDR_MOD_6); still.set(ADDR_MOD_7);
        math::reset_counters(p_setrwc::SET_ABD_F);
        _llk_math_eltwise_sfpu_start_(0);
        TTI_SFPENCC(3, 0, 0, 10);  // all lanes on
        // The programmable constants: minus one where SFPI expects it, zero in the others.
        TTI_SFPLOADI(0, 2, 0);
        TTI_SFPCONFIG(0, 12, 0);
        TTI_SFPCONFIG(0, 13, 0);
        TTI_SFPCONFIG(0, 14, 0);
        TTI_SFPCONFIG(0, 11, 1);
#define V3_JUNK(r) TTI_SFPLOAD(r, 4, ADDR_MOD_7, 128 + 2 * r)
        V3_JUNK(0); V3_JUNK(1); V3_JUNK(2); V3_JUNK(3); V3_JUNK(4); V3_JUNK(5); V3_JUNK(6); V3_JUNK(7);
        fence_compiler();
        v3_programs[p]();
        fence_compiler();
        math::reset_counters(p_setrwc::SET_ABD_F);
        TTI_SFPLOADI(0, 2, 1);
        TTI_SFPSTORE(0, 4, ADDR_MOD_7, 128 + 2 * 8);
        TTI_SFPENCC(3, 0, 0, 10);
        _llk_math_eltwise_sfpu_done_();
        _llk_math_dest_section_done_<dest_sync, is_fp32_dest_acc_en>();
    }
}
#endif

#ifdef LLK_TRISC_PACK
#include "llk_lib_pack_wrappers.h"
#include "llk_pack_common.h"

void run_kernel(RUNTIME_PARAMETERS) {
    using namespace ckernel;
    _llk_pack_hw_configure_<is_fp32_dest_acc_en, PackMode::Default>(RAW, RAW, FACE_R_DIM * FACE_C_DIM * 4);
    _llk_pack_init_wrapper_<PackMode::Default, false>(RAW, FACE_R_DIM, TILE_C_DIM, 4);
    _llk_pack_dest_init_<dest_sync, is_fp32_dest_acc_en>();
    for (std::uint32_t n = 1; wait_go(n) != V3_STOP; n++) {
        _llk_packer_wait_for_math_done_();
        for (std::uint32_t t = 0; t < TILES; t++) {
            _llk_pack_<dest_sync, is_fp32_dest_acc_en, PackMode::Default>(t, L1_ADDRESS(V3_OUT + t * TILE_BYTES));
        }
        _llk_pack_dest_section_done_<dest_sync, is_fp32_dest_acc_en>();
        tensix_sync();
        store_blocking(word(V3_DONE), n);
    }
}
#endif
