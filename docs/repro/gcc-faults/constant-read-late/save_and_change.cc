// Reads a programmable constant, changes it, and uses what was read. See FND-042.
using namespace sfpi;
void program() {
  vConstFloatPrgm0 = vFloat(dst_reg[0]);
  vFloat old = vConstFloatPrgm0;
  vConstFloatPrgm0 = vFloat(dst_reg[1]);
  dst_reg[32] = old;               // dst_reg[0]
  dst_reg[33] = vConstFloatPrgm0;  // dst_reg[1]
}
