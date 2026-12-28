#include "ckernel.h"
#include "sfpi.h"
using namespace sfpi;
// The integrator's own forms: sign, exponent and mantissa taken from c, after a product or a sum.
extern "C" void p1() { vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2]; vFloat r = a * b; r = copysgn(c, r); dst_reg[3] = r; }
extern "C" void p2() { vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2]; vFloat r = a + b; r = copyexp(c, r); dst_reg[3] = r; }
extern "C" void p3() { vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2]; vFloat r = a * b + c; r = copyman(c, r); dst_reg[3] = r; }
extern "C" void ok1() { vFloat a = dst_reg[0], b = dst_reg[1]; vFloat r = a * b; r = setsgn(r, 0); dst_reg[3] = r; }
