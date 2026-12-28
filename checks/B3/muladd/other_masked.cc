// x = a * b, then x gets a sum without the product: only the assignment uses it, where c is negative. The other lanes keep the rounded product.
// Covers: MRG-101, MRG-103, MSK-045
using namespace sfpi;
void program() {
  vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2], d = dst_reg[3];
  vFloat x = a * b;
  v_if (c < 0.0f) { x = c + d; } v_endif;
  dst_reg[32] = x;
}
