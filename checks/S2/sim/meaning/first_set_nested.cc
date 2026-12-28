#include "v3.h"
// Covers: MSK-041 MSK-042
// GCC fault, MSK-041: x has no value when it is declared and is first set two conditions deep. The next assignment one condition out
// loses that first value. expect.py says what the program means. Tree pass rvtt_live is at fault.
void program() {
  vInt a = in(0), b = in(1), c = in(2);
  vInt x, r = 0;
  v_if (a < 0) { v_if (b < 0) { x = 7; } v_endif; } v_else { x = 9; } v_endif;
  v_if (a < 0) { v_if (b < 0) { r = x; } v_endif; } v_else { r = x; } v_endif;  // x has no value where a < 0 and b >= 0
  put(0, r);
  vInt y, s = 0;
  v_if (a < 0) {
    v_if (b < 0) { y = 7; } v_endif;
    v_and (c < 0);
    y = 9;
  } v_endif;
  v_if (a < 0) { v_if (b < 0 || c < 0) { s = y; } v_endif; } v_endif;
  put(1, s);
  vInt z = 0;  // with a value from the start nothing is lost
  v_if (a < 0) { v_if (b < 0) { z = 7; } v_endif; } v_else { z = 9; } v_endif;
  put(2, z);
}
