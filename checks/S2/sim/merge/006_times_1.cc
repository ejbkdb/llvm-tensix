#include "v3.h"
// Covers: MRG-006
void program() {
  vFloat a = as<vFloat>(in(0));
  put(0, a * 1.0f);
}
