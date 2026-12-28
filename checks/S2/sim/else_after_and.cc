#include "v3.h"
// Covers: MSK-015, MSK-032
// MSK-015: v_else after v_and. MSK-032: || and a negated &&.
void program() {
  vInt a = in(0), b = in(1), r = 0, s = 0;
  v_if (a < 0) { v_and (b < 0); r = 1; } v_else { r = 2; } v_endif;
  v_if ((a < 0 || b < 0) && a != -7) { s = 1; } v_elseif (!(a < 5 && b < 5)) { s = 2; } v_endif;
  put(0, r);
  put(1, s);
}
