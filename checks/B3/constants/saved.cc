// The value is saved, then the constant is changed, then the saved value is used.
// Covers: MSK-062, INS-SFPCONFIG
using namespace sfpi;
static volatile int four = 4;
void program() {
  vConstIntPrgm0 = vInt(dst_reg[0]);
  for (int i = 0; i < four; i++) {
#ifdef __clang__
    vInt old = vConstIntPrgm0;
    vConstIntPrgm0 = vInt(dst_reg[8]);
    dst_reg[32] = vInt(dst_reg[1]) ^ old;
#else
    // GCC reads the register where the value is used, too late here (FND-042). So it gets the uses in front of the change.
    dst_reg[32] = vInt(dst_reg[1]) ^ vConstIntPrgm0;
    vConstIntPrgm0 = vInt(dst_reg[8]);
#endif
    dst_reg[48] = vConstIntPrgm0;
    dst_reg++;
  }
  dst_reg += -4;
}
