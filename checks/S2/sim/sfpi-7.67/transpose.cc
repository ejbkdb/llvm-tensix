// PAS-sfpi767_7: L4 to L7 are changed by SFPTRANSP too, and SFPI 7.67.0 does not know it. Values that are live across the call
// come back transposed. For 7.94.0, which has eight operands, the program names the four values itself.
#include "v3.h"
// Covers: PAS-sfpi767_7
void program() {
  vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2], d = dst_reg[3], e = dst_reg[4], f = dst_reg[5], g = dst_reg[6];
#if __riscv_xttzbkb
  dst_reg[35] = e; dst_reg[36] = f; dst_reg[37] = g;
  auto r = __builtin_rvtt_sfptransp(a.get(), b.get(), c.get(), d.get(), a.get(), a.get(), a.get(), a.get());
  dst_reg[32] = vFloat(__builtin_rvtt_sfpselect8(r, 0)); dst_reg[33] = vFloat(__builtin_rvtt_sfpselect8(r, 1));
  dst_reg[34] = vFloat(__builtin_rvtt_sfpselect8(r, 2));
#else
  subvec_transp(a, b, c, d);
  dst_reg[32] = a; dst_reg[33] = b; dst_reg[34] = c;
  dst_reg[35] = e; dst_reg[36] = f; dst_reg[37] = g;
#endif
}
