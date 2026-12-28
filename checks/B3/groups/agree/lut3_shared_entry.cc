// Two tables that live at the same time and share an entry. An entry of each is needed after both lookups.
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
  vFloat v4 = dst_reg[4];
  vFloat v5 = dst_reg[5];
  dst_reg[24] = look(v0, v1, v2, v3);
  dst_reg[25] = look(v4, v5, v2, v3);
  dst_reg[16] = v0;
  dst_reg[20] = v4;
}
