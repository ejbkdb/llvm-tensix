// Covers: BLT-sfparecip
// The same with x alone: it is in L0, so the test is right by luck.
using namespace sfpi;
void program() {
    vFloat x = dst_reg[1];
    dst_reg[20] = approx_recip(x, RecipMode::IfNegative);
}
