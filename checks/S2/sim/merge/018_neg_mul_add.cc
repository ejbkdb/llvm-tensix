#include "v3.h"
// Covers: MRG-018
void program() {
  vFloat a = as<vFloat>(in(0)), b = as<vFloat>(in(1)), c = as<vFloat>(in(2));
  put(0, -(a * b) + c);
}
