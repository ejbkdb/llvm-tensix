// x = a * b, then x gets the sum, with the product as first operand, in all lanes.
// Covers: MRG-101, MRG-103, MSK-045
using namespace sfpi;
void program() {
  vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2], d = dst_reg[3];
  vFloat x = a * b;
  x = x + d;
  dst_reg[32] = x;
}
