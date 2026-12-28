#include "v3.h"
// Covers: MRG-022
void program() {
  vFloat a = as<vFloat>(in(0)), b = as<vFloat>(in(1)), c = as<vFloat>(in(2));
  vFloat n = -c; put(0, vFloat(__builtin_rvtt_sfpmad(a.get(), b.get(), n.get(), 0)));
}
