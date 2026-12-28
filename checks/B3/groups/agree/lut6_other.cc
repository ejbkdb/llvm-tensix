// A value that has nothing to do with the lookup takes the eighth register, so the result replaces the argument.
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
  vFloat v7 = dst_reg[7];
  vFloat r = vFloat(__builtin_rvtt_sfplutfp32_6r(v0.get(), v1.get(), v2.get(), v3.get(), v4.get(), v5.get(), v6.get(), 2));
  dst_reg[24] = r;
  dst_reg[25] = v7;
  dst_reg[16] = v0;
  dst_reg[17] = v1;
  dst_reg[18] = v2;
  dst_reg[19] = v3;
  dst_reg[20] = v4;
  dst_reg[21] = v5;
}
