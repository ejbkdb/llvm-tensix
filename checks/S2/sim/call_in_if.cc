#include "v3.h"
// Covers: MSK-062
// MSK-062: a call inside a condition. GCC keeps `a` in a register that `callee` overwrites, and `callee` turns all lanes on.
// Expected here is what GCC's code does, not what the source means.
[[gnu::noinline]] static void callee() {
  vInt b = in(4);
  v_if (b < 0) { put(1, b); } v_endif;
}
void program() {
  put(0, vInt(7));
  vInt a = in(0);
  v_if (a < 0) { callee(); put(0, a); } v_endif;
}
