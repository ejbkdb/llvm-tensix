// Does GCC leave the cycle that SFPSETEXP, SFPSETMAN and SFPSETSGN need after a multiply-add that wrote the register they overwrite?
// dst_reg[32..38]: plain SFPI. dst_reg[40..46]: the same lines with an SFPNOP in between. The source means the same for both.
// Covers: HAZ-007 HAZ-008 HAZ-009
#include "v3.h"
#define F(k) as<vFloat>(vInt(dst_reg[k].mode<DataLayout::I32>()))
#define OUT(k, v) dst_reg[k].mode<DataLayout::I32>() = as<vInt>(v)
#define WAIT __builtin_rvtt_sfpnop()
#define ALL(k, W) \
    { vFloat a = F(0), b = F(1), c = F(2), r = a * b;     W; r = copyexp(c, r); OUT(k, r); } \
    { vFloat a = F(0), b = F(1), c = F(2), r = a + b;     W; r = copyexp(c, r); OUT(k + 1, r); } \
    { vFloat a = F(0), b = F(1), c = F(2), r = a * b;     W; r = copyman(c, r); OUT(k + 2, r); } \
    { vFloat a = F(0), b = F(1), c = F(2), r = a + b;     W; r = copyman(c, r); OUT(k + 3, r); } \
    { vFloat a = F(0), b = F(1), c = F(2), r = a * b;     W; r = copysgn(c, r); OUT(k + 4, r); } \
    { vFloat a = F(0), b = F(1), c = F(2), r = a + b;     W; r = copysgn(c, r); OUT(k + 5, r); } \
    { vFloat a = F(0), b = F(1), c = F(2), r = a * b + c; W; r = copysgn(c, r); OUT(k + 6, r); }
void program() {
    ALL(32, )
    ALL(40, WAIT)
}
