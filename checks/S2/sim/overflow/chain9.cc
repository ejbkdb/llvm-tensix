#include "v3.h"
// Covers: MSK-061
// MSK-061: one v_if with 9 v_elseif uses 9 stack entries.
void program() {
  vInt a = in(0) & 15, r = 100;
  v_if (a == 0) { r = 0; }
  v_elseif (a == 1) { r = 1; }
  v_elseif (a == 2) { r = 2; }
  v_elseif (a == 3) { r = 3; }
  v_elseif (a == 4) { r = 4; }
  v_elseif (a == 5) { r = 5; }
  v_elseif (a == 6) { r = 6; }
  v_elseif (a == 7) { r = 7; }
  v_elseif (a == 8) { r = 8; }
  v_elseif (a == 9) { r = 9; }
  v_else { r = 50; }
  v_endif;
  put(0, r);
}
