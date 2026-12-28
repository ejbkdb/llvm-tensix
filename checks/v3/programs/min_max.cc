#include "v3.h"
void program() {
  vFloat a = small(0), b = small(1);
  // Each step needs the one before, so nothing can move in between, and the hardware does not make the comparison wait for
  // the sum. The compiler has to.
  vFloat p = a * b;
  put(0, min(p + b, p));
  put(1, max(a, b));
  vInt c = in(2), d = in(3);
  swap(c, d);
  put(2, c);
  put(3, d);
}
