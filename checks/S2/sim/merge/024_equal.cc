#include "v3.h"
// Covers: MRG-024
void program() {
  vInt a = in(0), b = in(1);
  vInt r = 0; v_if (a == b) { r = 1; } v_endif; put(0, r); v_if (a == in(0)) { r = 2; } v_endif; put(1, r);
}
