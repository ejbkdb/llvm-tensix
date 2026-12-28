#include "v3.h"
// Covers: MSK-020, MSK-021, MSK-022
// MSK-020, MSK-021, MSK-022: floats are compared by the order of their bit patterns. One result bit per compare.
void program() {
  vFloat a = as<vFloat>(in(0)), b = as<vFloat>(in(1));
  vInt r = 0;
  v_if (a > b) { r = r | 1; } v_endif;
  v_if (a <= b) { r = r | 2; } v_endif;
  v_if (a < b) { r = r | 4; } v_endif;
  v_if (a >= b) { r = r | 8; } v_endif;
  v_if (a == b) { r = r | 16; } v_endif;
  v_if (a != b) { r = r | 32; } v_endif;
  v_if (a < 0.0f) { r = r | 64; } v_endif;
  v_if (a >= 0.0f) { r = r | 128; } v_endif;
  v_if (a > 0.0f) { r = r | 256; } v_endif;
  v_if (a <= 0.0f) { r = r | 512; } v_endif;
  v_if (a == 0.0f) { r = r | 1024; } v_endif;
  v_if (!(a < b)) { r = r | 2048; } v_endif;
  put(0, r);
}
