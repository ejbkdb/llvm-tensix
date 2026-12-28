// Each iteration reads the constant and changes it at its end.
// Covers: MSK-062, INS-SFPCONFIG
using namespace sfpi;
static volatile int four = 4;
void program() {
  vConstIntPrgm0 = vInt(dst_reg[0]);
  for (int i = 0; i < four; i++) {
    dst_reg[32] = vInt(dst_reg[1]) ^ vConstIntPrgm0;
    vConstIntPrgm0 = vInt(dst_reg[8]);
    dst_reg[48] = vConstIntPrgm0;
    dst_reg++;
  }
  dst_reg += -4;
}
