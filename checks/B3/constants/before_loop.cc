// Read in front of a loop that changes the constant, and used in it. From the second iteration on the register has another value.
// Covers: MSK-062, INS-SFPCONFIG
using namespace sfpi;
static volatile int four = 4;
void program() {
  vConstIntPrgm0 = vInt(dst_reg[0]);
#ifdef __clang__
  vInt first = vConstIntPrgm0;
#else
  // GCC reads the register where the value is used, too late here (FND-042). So it gets the uses in front of the loop.
  dst_reg[32] = vInt(dst_reg[1]) ^ vConstIntPrgm0;
  dst_reg[33] = vInt(dst_reg[2]) ^ vConstIntPrgm0;
  dst_reg[34] = vInt(dst_reg[3]) ^ vConstIntPrgm0;
  dst_reg[35] = vInt(dst_reg[4]) ^ vConstIntPrgm0;
#endif
  for (int i = 0; i < four; i++) {
#ifdef __clang__
    dst_reg[32] = vInt(dst_reg[1]) ^ first;
#endif
    vConstIntPrgm0 = vInt(dst_reg[8]);
    dst_reg[48] = vConstIntPrgm0;
    dst_reg++;
  }
  dst_reg += -4;
}
