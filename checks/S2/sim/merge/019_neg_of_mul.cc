#include "v3.h"
// Covers: MRG-019
void program() {
  vFloat a = as<vFloat>(in(0)), b = as<vFloat>(in(1));
  put(0, -(a * b));
}
