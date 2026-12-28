#include "v3.h"
// Covers: MRG-014
void program() {
  vFloat a = as<vFloat>(in(0));
  put(0, a + 0.375f); put(1, a + 1e30f); put(2, a + 1e-30f);
}
