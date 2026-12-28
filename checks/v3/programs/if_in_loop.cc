#include "v3.h"
void program() {
  vInt sum = 0, last = -1;
  for (int i = 0; i < 8; i++) {
    vInt x = in(i);
    v_if (x < 0) { sum = sum + 1; } v_else { last = x; } v_endif;
  }
  put(0, sum);
  put(1, last);
}
