#include "v3.h"
void program() {
  vInt a = in(0) & 7, r = 100;
  v_if (a == 0) { r = 1; }
  v_elseif (a == 1) { r = 2; }
  v_elseif (a < 4) { r = r + a; }
  v_else { r = -a; }
  v_endif;
  put(0, r);
}
