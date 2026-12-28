// Two arguments, one after the other, in the same table.
// Covers: BLT-sfplut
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
  vFloat r = vFloat(__builtin_rvtt_sfplut(v0.get(), v1.get(), v2.get(), v3.get(), 4));
  dst_reg[24] = r;
  r = vFloat(__builtin_rvtt_sfplut(v0.get(), v1.get(), v2.get(), v4.get(), 4));
  dst_reg[25] = r;
  dst_reg[26] = v5; dst_reg[27] = v6; dst_reg[28] = v7;
}
