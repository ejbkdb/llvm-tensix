#include "v3.h"
// Covers: PAS-sfpi767
// PAS-sfpi767: 7.67.0 compares floats by subtracting. Equal infinities, and a NaN on either side, are then "greater" and nothing else, and
// different denormals are equal. 7.94.0 orders by bit pattern (MSK-020, MSK-021). Result bits: <, >=, >, <=, ==.
sfpi_inline void compare(int k, unsigned x, unsigned y) {
  vFloat a = as<vFloat>((in(0) & 0) | int(x)), b = as<vFloat>((in(1) & 0) | int(y));
  vInt r = 0;
  v_if (a < b) { r = r | 1; } v_endif;
  v_if (a >= b) { r = r | 2; } v_endif;
  v_if (a > b) { r = r | 4; } v_endif;
  v_if (a <= b) { r = r | 8; } v_endif;
  v_if (a == b) { r = r | 16; } v_endif;
  put(k, r);
}
void program() {
  compare(0, 0x7f800000, 0x7f800000);  // infinity, infinity
  compare(1, 0x3f800000, 0x7fc00000);  // 1.0, NaN
  compare(2, 0xffc00000, 0x3f800000);  // -NaN, 1.0
  compare(3, 0x7fc00000, 0x7fc00000);  // NaN, NaN
  compare(4, 0x00000100, 0x00000200);  // denormals
  compare(5, 0x3f800000, 0x40000000);  // 1.0, 2.0: the same in both
}
