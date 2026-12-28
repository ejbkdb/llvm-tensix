#include "v3.h"
void program() {
  vInt a = in(0), b = in(1), c = in(2), r = 0;
  v_if (a < 0) {
    r = 1;
    v_if (b < 0) {
      r = 2;
      v_if (c < 0) { r = 3; } v_else { r = 4; } v_endif;
      r = r + 10;
    } v_endif;
    r = r + 100;
  } v_else {
    r = r - 1;
  } v_endif;
  put(0, r);
}
