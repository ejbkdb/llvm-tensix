// Each iteration reads a programmable constant and changes it at its end. The loop is unrolled. A second form of FND-042.
using namespace sfpi;
void program() {
  vConstIntPrgm0 = vInt(dst_reg[0]);
#pragma GCC unroll 8
  for (int i = 0; i < 4; i++) {
    dst_reg[32] = vInt(dst_reg[1]) ^ vConstIntPrgm0;
    vConstIntPrgm0 = vInt(dst_reg[8]);
    dst_reg[48] = vConstIntPrgm0;
    dst_reg++;
  }
  dst_reg += -4;
}
