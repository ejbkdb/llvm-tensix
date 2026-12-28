#include "v3.h"
// Covers: MRG-026
void program() {
  vFloat a = as<vFloat>(in(0));
  vInt r = 0; v_if (exexp(a) < 0) { r = 1; } v_endif; put(0, r); v_if (exexp(a) >= 0) { r = 2; } v_endif; put(1, r);
}
