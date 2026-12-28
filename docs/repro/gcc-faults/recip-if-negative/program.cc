// Covers: BLT-sfparecip
// approx_recip(x, RecipMode::IfNegative) is meant to give |1/x| where x is negative and x elsewhere. SFPARECIP mode 1 tests the sign of a register VB and not of x.
// The assembler has no operand for VB and leaves 0 there, so the test is the sign of L0. Here L0 holds a.
using namespace sfpi;
void program() {
    vFloat a = dst_reg[0], x = dst_reg[1];
    dst_reg[20] = approx_recip(x, RecipMode::IfNegative);
    dst_reg[21] = a + x;
}
