// The result is the argument of the next lookup, and the first argument is needed afterwards.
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
  vFloat r = vFloat(__builtin_rvtt_sfplutfp32_6r(v0.get(), v1.get(), v2.get(), v3.get(), v4.get(), v5.get(), v6.get(), 2));
  r = vFloat(__builtin_rvtt_sfplutfp32_6r(v0.get(), v1.get(), v2.get(), v3.get(), v4.get(), v5.get(), r.get(), 2));
  dst_reg[24] = r;
  dst_reg[25] = v6;
}
