// The same, twice, and the second time from another value.
// The operand has to be read before that, though its variable is dead when the instruction comes.
// Covers: BLT-sfplut
using namespace sfpi;
void program() {
  vFloat a = dst_reg[0];
  vFloat b = dst_reg[1];
  vFloat c = dst_reg[2];
  vFloat x = dst_reg[3];
  vInt e24 = exexp(x + vFloat(0.75f));
  vInt e26 = exexp(x * vFloat(3.0f) + vFloat(0.25f));
  vFloat r = vFloat(__builtin_rvtt_sfplut(a.get(), b.get(), c.get(), x.get(), 4));
  dst_reg[25] = r;
  dst_reg[24] = e24;
  dst_reg[26] = e26;
}
