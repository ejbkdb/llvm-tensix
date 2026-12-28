// The builtin for SFPSHFT2 mode 2: which argument goes to which register?
// Covers: BLT-sfpshft2_subvec_shfl1_copy4, INS-SFPSHFT2
#include "../../v3/programs/v3.h"
void program() {
  vInt a = in(0), b = in(1), c = in(2), d = in(3);
  auto g = __builtin_rvtt_sfpshft2_subvec_shfl1_copy4(a.get(), b.get(), c.get(), d.get(), 2);
  put(0, vInt(__builtin_rvtt_sfpselect4(g, 0)));
  put(1, vInt(__builtin_rvtt_sfpselect4(g, 1)));
  put(2, vInt(__builtin_rvtt_sfpselect4(g, 2)));
  put(3, vInt(__builtin_rvtt_sfpselect4(g, 3)));
}
