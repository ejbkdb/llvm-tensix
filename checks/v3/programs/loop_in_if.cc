#include "v3.h"
void program() {
  vInt a = in(0), r = 0;
  v_if (a < 0) {
    for (int i = 1; i <= 5; i++) { r = r + in(i); }
  } v_else {
    r = a;
  } v_endif;
  put(0, r);
}
