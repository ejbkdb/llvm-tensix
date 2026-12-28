#include "v3.h"
// Covers: MRG-017
void program() {
  vFloat a = as<vFloat>(in(0)), b = as<vFloat>(in(1)), c = as<vFloat>(in(2));
  put(0, a * b + c); put(1, c + a * b); put(2, small(3) * a + small(4));
}
