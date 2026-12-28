// The smallest vector function: -x where x is below 0. Used by docs/user-guide.md to look at the instructions.
#include <cstdint>
namespace ckernel { inline volatile std::uint32_t *instrn_buffer; }      // SFPI's header expects tt-metal to declare it
#include "sfpi.h"

void negate() {
    using namespace sfpi;
    vFloat x = dst_reg[0];
    v_if(x < 0.0f) { dst_reg[0] = -x; }
    v_endif;
}
