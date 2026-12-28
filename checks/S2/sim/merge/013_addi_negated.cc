#include "v3.h"
// Covers: MRG-013
void program() {
  vFloat a = as<vFloat>(in(0));
  vFloat k = 0.375f; put(0, a + -k);
}
