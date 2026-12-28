#include "v3.h"
void program() {
  vInt a = in(0), b = in(1), c = in(2), r = 0, s = 0, t = 0;
  v_if (a < 0 && b < 0) { r = 1; } v_endif;
  v_if ((b < 0 && c >= 0) || a < 0) { s = 1; } v_else { s = 2; } v_endif;
  v_if (!(a < 0 || b < 0)) { t = 1; } v_endif;
  put(0, r);
  put(1, s);
  put(2, t);
}
