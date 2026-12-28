// An entry is the first one in one table and the second one in the other, the argument is an entry too, and all are needed afterwards.
// Covers: BLT-sfplut
using namespace sfpi;
sfpi_inline vFloat look(vFloat a, vFloat b, vFloat c, vFloat x) {
  return vFloat(__builtin_rvtt_sfplut(a.get(), b.get(), c.get(), x.get(), 4));
}
void program() {
  vFloat v0 = dst_reg[0];
  vFloat v1 = dst_reg[1];
  vFloat v2 = dst_reg[2];
  vFloat v3 = dst_reg[3];
  dst_reg[24] = look(v0, v1, v2, v3);
  dst_reg[25] = look(v1, v0, v3, v2);
  dst_reg[16] = v0;
  dst_reg[17] = v1;
  dst_reg[18] = v2;
  dst_reg[19] = v3;
}
