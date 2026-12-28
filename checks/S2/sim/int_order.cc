#include "v3.h"
// Covers: MSK-023, MSK-024, MSK-025
// MSK-023, MSK-024, MSK-025: whole numbers are compared by the sign of their difference, which may wrap. One result bit per compare.
void program() {
  vInt a = in(0), b = in(1);
  vInt r = 0;
  v_if (a > b) { r = r | 1; } v_endif;
  v_if (a <= b) { r = r | 2; } v_endif;
  v_if (a < b) { r = r | 4; } v_endif;
  v_if (a >= b) { r = r | 8; } v_endif;
  v_if (a == b) { r = r | 16; } v_endif;
  v_if (a != b) { r = r | 32; } v_endif;
  v_if (a < 0) { r = r | 64; } v_endif;
  v_if (a >= 0) { r = r | 128; } v_endif;
  v_if (a > 0) { r = r | 256; } v_endif;
  v_if (a <= 0) { r = r | 512; } v_endif;
  v_if (vUInt(a) < vUInt(b)) { r = r | 1024; } v_endif;
  v_if (vUInt(a) > 7u) { r = r | 2048; } v_endif;
  put(0, r);
}
