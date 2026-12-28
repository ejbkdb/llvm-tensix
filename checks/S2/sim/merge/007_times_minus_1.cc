#include "v3.h"
// Covers: MRG-007
void program() {
  vFloat a = as<vFloat>(in(0));
  put(0, a * -1.0f);
}
