// The argument of a lookup is a member of a transposed group, and the member goes on in place.
// The operand has to be read before that, though its variable is dead when the instruction comes.
// Covers: BLT-sfplut, INS-SFPTRANSP
using namespace sfpi;
void program() {
  vFloat v0 = dst_reg[0];
  vFloat v1 = dst_reg[1];
  vFloat v2 = dst_reg[2];
  vFloat v3 = dst_reg[3];
  vFloat v4 = dst_reg[4];
  vFloat v5 = dst_reg[5];
  vFloat v6 = dst_reg[6];
  vFloat v7 = dst_reg[7];
  subvec_transp(v0, v1, v2, v3);
  vInt e24 = exexp(v1 + vFloat(0.75f));
  vInt e26 = exexp(v2 + vFloat(1.25f));
  dst_reg[25] = vFloat(__builtin_rvtt_sfplut(v0.get(), v1.get(), v2.get(), v3.get(), 4));
  dst_reg[24] = e24;
  dst_reg[26] = e26;
}
