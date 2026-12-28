#include "v3.h"
void program() {
  vInt a = in(0), r;
  v_if (a >= 0) { r = a + 7; } v_else { r = a - 7; } v_endif;
  put(0, r);
  put(1, a);
}
