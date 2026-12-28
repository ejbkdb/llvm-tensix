#include "v3.h"
// Covers: MRG-025
void program() {
  vInt a = in(0);
  vInt r = 0, d = a + 5; v_if (d < 0) { r = 1; } v_endif; put(0, r); d = a - 9; v_if (d >= 0) { r = d; } v_endif; put(1, r);
}
