// A value is calculated in place from what SFPCONFIG gets and dies before the SFPCONFIG.
// The operand has to be read before that, though its variable is dead when the instruction comes.
// Covers: INS-SFPCONFIG
using namespace sfpi;
void program() {
  vFloat a = dst_reg[0];
  vInt e24 = exexp(a + vFloat(0.75f));
  vConstFloatPrgm0 = a;
  dst_reg[25] = vConstFloatPrgm0;
  dst_reg[24] = e24;
}
