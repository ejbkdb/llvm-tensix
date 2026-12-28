#include "v3.h"
void program() {
  vInt a = in(0), b = in(1);
  v_if (a < 0) { b = a + 1; } v_endif;
  put(0, b);
}
