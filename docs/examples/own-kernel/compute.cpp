// y = 2 x + 0.5 where x is at least 0, and 1 everywhere else. docs/user-guide.md builds and runs it.
#include "api/compute/common.h"
#include "api/compute/tile_move_copy.h"
#include "api/compute/eltwise_unary/eltwise_unary.h"
#include "api/compute/eltwise_unary/fill.h"      // for tt-metal's macros that start a vector function

#ifdef TRISC_MATH
inline void double_or_one() {
    using namespace sfpi;
    for (int d = 0; d < 8; d++) {      // one face of a tile, 32 lanes at a time
        vFloat x = dst_reg[0];
        v_if(x >= 0.0f) { dst_reg[0] = x * 2.0f + 0.5f; }
        v_else { dst_reg[0] = 1.0f; }
        v_endif;
        dst_reg++;
    }
}
#endif

void kernel_main() {
    constexpr auto in = tt::CBIndex::c_0, out = tt::CBIndex::c_16;
    constexpr uint32_t tiles = get_compile_time_arg_val(0);
    compute_kernel_hw_startup(in, out);
    copy_init(in);
    MATH(SFPU_UNARY_INIT(unused));
    for (uint32_t i = 0; i < tiles; i++) {
        cb_wait_front(in, 1);
        cb_reserve_back(out, 1);
        tile_regs_acquire();
        copy_tile(in, 0, 0);
        MATH(_llk_math_eltwise_unary_sfpu_params_(double_or_one, 0));
        tile_regs_commit();
        tile_regs_wait();
        pack_tile(0, out);
        tile_regs_release();
        cb_pop_front(in, 1);
        cb_push_back(out, 1);
    }
}
