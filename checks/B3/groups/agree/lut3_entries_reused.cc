// The same for the three entries of the table.
// The operand has to be read before that, though its variable is dead when the instruction comes.
// Covers: BLT-sfplut
using namespace sfpi;
void program() {
  vFloat a = dst_reg[0];
  vFloat b = dst_reg[1];
  vFloat c = dst_reg[2];
  vFloat x = dst_reg[3];
  vInt e24 = exexp(a + vFloat(0.75f));
  vInt e26 = exexp(b + vFloat(1.25f));
  vInt e27 = exexp(c + vFloat(2.5f));
  vFloat r = vFloat(__builtin_rvtt_sfplut(a.get(), b.get(), c.get(), x.get(), 4));
  dst_reg[25] = r;
  dst_reg[24] = e24;
  dst_reg[26] = e26;
  dst_reg[27] = e27;
}
