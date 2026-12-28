#include "v3.h"  // first: after ckernel_sfpu_exp.h the name DataLayout is ambiguous
#include "ckernel_sfpu_exp.h"
// FND-034: tt-metal's own _sfpu_exp_, which has a v_and in a loop (MSK-048), against a form with nested conditions.
static inline vFloat with_if(vFloat val) {
  vInt exp = exexp(val);
  v_if (exp >= 0) { val = setexp(val, 126); } v_endif;
  vFloat tmp = val * 0.8373f + sFloat16b(0.863281f);
  val = val * tmp + 1.0f;
  v_if (exp >= 0) { val = val * val; } v_endif;
  for (int i = 0; i < 7; i++) { exp = exp - 1; v_if (exp >= 0) { val = val * val; } v_endif; }
  return val;
}
void program() {
#pragma GCC unroll 0
  for (int k = 0; k < 8; k++) {
    vFloat a = ckernel::sfpu::_sfpu_exp_(setsgn(as<vFloat>(in(0)), 0));
    put(0, a);
    vFloat b = with_if(setsgn(as<vFloat>(in(0)), 0));
    put(8, b);
    put(16, as<vInt>(a) ^ as<vInt>(b));
    dst_reg++;
  }
}
