// PAS-sfpi767_6: SFPI 7.67.0 counts both minus signs of (-x) * (-y) in the mode, but bit 1 of the mode negates the addend, not the
// second factor. This becomes -(a * b) - c.
#include "v3.h"
// Covers: PAS-sfpi767_6
void program() {
  vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
  dst_reg[32] = -a * -b + c;
}
