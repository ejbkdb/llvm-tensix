#include "v3.h"
// Covers: MSK-048
// GCC fault, MSK-048: a v_and in a loop. Assignments in the first part of the loop's body lose the values of lanes that are off.
// expect.py says what the program means. Tree pass rvtt_live is at fault.
void program() {
  vInt a = in(0), b = in(1), c = in(2);
  int n = 3; asm("" : "+r"(n));  // the compiler must keep the loop
  vInt x = c, y = c;
  v_if (a < 0) { int i = 0; do { v_and (b < 0); x = b; } while (++i < n); } v_endif;
  put(0, x);
  // A complete v_if in the loop does the same without the fault.
  v_if (a < 0) { int i = 0; do { v_if (b < 0) { y = b; } v_endif; } while (++i < n); } v_endif;
  put(1, y);
  // The fault also reaches a complete v_if that shares the first part of the body with a v_and.
  put(2, vInt(0));
  v_if (a < 0) {
    int i = 0;
    do {
      vInt t = a;
      v_if (c < 0) { t = b; } v_endif;
      put(2, t);
      v_and (b < 0);
    } while (++i < n);
  } v_endif;
}
