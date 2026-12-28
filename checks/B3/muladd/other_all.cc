// x = a * b, then x gets a sum without the product: only the assignment uses it, in all lanes.
// Covers: MRG-101, MRG-103, MSK-045
using namespace sfpi;
void program() {
  vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2], d = dst_reg[3];
  vFloat x = a * b;
  x = c + d;
  dst_reg[32] = x;
}
