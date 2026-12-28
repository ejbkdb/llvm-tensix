// Eight values live in a loop. GCC finds no registers.
// Spec: ADR-007
using namespace sfpi;
sfpi_inline void sort(vFloat &a, vFloat &b) {
  auto r = __builtin_rvtt_sfpswap(a.get(), b.get(), 1);
  a = vFloat(__builtin_rvtt_sfpselect2(r, 0));
  b = vFloat(__builtin_rvtt_sfpselect2(r, 1));
}
void program() {
  vFloat v0 = dst_reg[0];
  vFloat v1 = dst_reg[1];
  vFloat v2 = dst_reg[2];
  vFloat v3 = dst_reg[3];
  vFloat v4 = dst_reg[4];
  vFloat v5 = dst_reg[5];
  vFloat v6 = dst_reg[6];
  vFloat v7 = dst_reg[7];
  for (int i = 0; i < 3; i++) {
    sort(v0, v5);
    sort(v5, v6);
    sort(v2, v7);
    dst_reg[30] = v4;
  }
  dst_reg[16] = v0;
  dst_reg[17] = v1;
  dst_reg[18] = v2;
  dst_reg[19] = v3;
  dst_reg[20] = v4;
  dst_reg[21] = v5;
  dst_reg[22] = v6;
  dst_reg[23] = v7;
}
