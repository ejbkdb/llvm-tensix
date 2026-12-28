#include "v3.h"
// Covers: MSK-034
// MSK-034: `v_and` with an "or" turns lanes on again that were off. Expected here is what GCC's code does, not what the source means.
void program() {
  vInt a = in(0), b = in(1), r = 0, s = 0, t = 0;
  v_block { v_and (a >= 0); v_and (b < 0 || a == 5); r = 1; } v_endblock;
  v_if (a >= 0) { v_and (!(b < 0 && a < 9)); s = 1; } v_endif;
  v_if (a >= 0) { v_if (b < 0 || a == 5) { t = 1; } v_endif; } v_endif;  // as the first should be
  put(0, r); put(1, s); put(2, t);
}
