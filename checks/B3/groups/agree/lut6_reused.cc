// A value is calculated in place from an entry of a lookup with six and dies before the lookup.
// The operand has to be read before that, though its variable is dead when the instruction comes.
// Covers: BLT-sfplutfp32_6r
using namespace sfpi;
void program() {
  vFloat v0 = dst_reg[0];
  vFloat v1 = dst_reg[1];
  vFloat v2 = dst_reg[2];
  vFloat v3 = dst_reg[3];
  vFloat v4 = dst_reg[4];
  vFloat v5 = dst_reg[5];
  vFloat v6 = dst_reg[6];
  vInt e24 = exexp(v0 + vFloat(0.75f));
  dst_reg[25] = vFloat(__builtin_rvtt_sfplutfp32_6r(v0.get(), v1.get(), v2.get(), v3.get(), v4.get(), v5.get(), v6.get(), 2));
  dst_reg[24] = e24;
}
