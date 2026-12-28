// The same for a product that goes into a constant register, which SFPCONFIG reads from L0. V3's driver sets the register again for the next program.
// Covers: HAZ-006
#include "../programs/v3.h"
#define F(k) as<vFloat>(vInt(dst_reg[k].mode<DataLayout::I32>()))
#define OUT(k, v) dst_reg[32 + k].mode<DataLayout::I32>() = as<vInt>(v)
void program() {
    vFloat c = F(2), r = F(0) * F(1);
    vConstFloatPrgm0 = r;
    OUT(0, c * vConstFloatPrgm0);
}
