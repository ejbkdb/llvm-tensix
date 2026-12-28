#include "v3.h"
// Covers: MRG-106
void program() {
  vFloat a = as<vFloat>(in(0)), b = as<vFloat>(in(1));
  put(0, -1.0f * (a + b)); put(1, -1.0f * (a + a));
}
