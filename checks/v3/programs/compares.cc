#include "v3.h"
void program() {
  vInt a = in(0) & 3, b = in(1) & 3, r = 0;
  vFloat f = small(2);
  v_if (a == b) { r = r + 1; } v_endif;
  v_if (a != b) { r = r + 2; } v_endif;
  v_if (a < b) { r = r + 4; } v_endif;
  v_if (a >= b) { r = r + 8; } v_endif;
  v_if (a > 1) { r = r + 16; } v_endif;
  v_if (a <= 1) { r = r + 32; } v_endif;
  v_if (f == 0.0f) { r = r + 64; } v_endif;
  v_if (f > 0.0f) { r = r + 128; } v_endif;
  v_if (f <= 3.0f) { r = r + 256; } v_endif;
  put(0, r);
}
