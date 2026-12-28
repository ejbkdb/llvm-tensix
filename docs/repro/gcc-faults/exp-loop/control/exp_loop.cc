#include "v3.h"
// Control for ../real: the same test must fail when the loop stays a loop and its step copies another variable (MSK-048).
static inline vFloat with_and(vFloat val, bool) {
  vInt exp = exexp(val);
  v_if (exp >= 0) { val = setexp(val, 126); } v_endif;
  vFloat tmp = val * 0.8373f + sFloat16b(0.863281f);
  val = val * tmp + 1.0f;
  v_if (exp >= 0) {
    val = val * val;
    int n = 7; asm("" : "+r"(n)); int i = 0; do { exp = exp - 1; v_and (exp >= 0); val = tmp; } while (++i < n);
  } v_endif;
  return val;
}
static inline vFloat with_if(vFloat val) {
  vInt exp = exexp(val);
  v_if (exp >= 0) { val = setexp(val, 126); } v_endif;
  vFloat tmp = val * 0.8373f + sFloat16b(0.863281f);
  val = val * tmp + 1.0f;
  v_if (exp >= 0) { val = val * val; } v_endif;
  for (int i = 0; i < 7; i++) { exp = exp - 1; v_if (exp >= 0) { val = tmp; } v_endif; }
  return val;
}
void program() {
#pragma GCC unroll 0
  for (int k = 0; k < 8; k++) {
    vFloat a = with_and(setsgn(as<vFloat>(in(0)), 0), true);
    put(0, a);
    vFloat b = with_if(setsgn(as<vFloat>(in(0)), 0));
    put(8, b);
    put(16, as<vInt>(a) ^ as<vInt>(b));
    dst_reg++;
  }
}
