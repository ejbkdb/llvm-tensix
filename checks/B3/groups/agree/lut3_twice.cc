// The result of a lookup is the argument of the next one in the same table, and all 7 values are needed afterwards.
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
  vFloat r = vFloat(__builtin_rvtt_sfplut(v0.get(), v1.get(), v2.get(), v3.get(), 4));
  r = vFloat(__builtin_rvtt_sfplut(v0.get(), v1.get(), v2.get(), r.get(), 4)) + v4;
  dst_reg[24] = r;
  dst_reg[16] = v0;
  dst_reg[17] = v1;
  dst_reg[18] = v2;
  dst_reg[19] = v3;
  dst_reg[20] = v4;
  dst_reg[21] = v5;
  dst_reg[22] = v6;
}
