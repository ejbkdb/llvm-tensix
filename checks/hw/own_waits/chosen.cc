// One expression for each row of spec/hazards.md whose pair a compiler makes of plain SFPI. Each result vector is one of them.
// Constants and run-time instruction words are left out: they need parts of LLVM that are not merged (B3, B2).
// Covers: HAZ-001 HAZ-002 HAZ-003 HAZ-004 HAZ-005 HAZ-007 HAZ-008 HAZ-009 HAZ-010 HAZ-011 HAZ-012 HAZ-013
#include "../programs/v3.h"
#define F(k) as<vFloat>(vInt(dst_reg[k].mode<DataLayout::I32>()))
#define I(k) vInt(dst_reg[k].mode<DataLayout::I32>())
#define OUT(k, v) dst_reg[32 + k].mode<DataLayout::I32>() = as<vInt>(v)
void program() {
    // The second operand is loaded first, so that nothing comes between the pair.
    { vInt c = I(2); vFloat r = F(0) * F(1); OUT(0, as<vInt>(r) & c); }
    { vInt c = I(2); vFloat r = F(0) * F(1); OUT(1, as<vInt>(r) | c); }
    { vFloat r = F(0) * F(1); OUT(2, approx_recip(r)); }
    { vInt c = I(2); vFloat r = F(0) * F(1); OUT(3, as<vInt>(r) + c); }
    { vInt c = I(2); vFloat r = F(0) + F(1); OUT(4, c + as<vInt>(r)); }
    { vInt c = I(2); vFloat r = F(0) * F(1); OUT(5, as<vInt>(r) - c); }
    { vInt n = I(3); vFloat r = F(0) * F(1); OUT(6, shft(as<vInt>(r), n)); }
    { vFloat c = F(2), r = F(0) * F(1); OUT(7, copyexp(c, r)); }
    { vFloat c = F(2), r = F(0) * F(1); OUT(8, copyman(c, r)); }
    { vFloat c = F(2), r = F(0) * F(1); OUT(9, copysgn(c, r)); }
    { vFloat c = F(2), r = F(0) * F(1) + c; OUT(10, copysgn(c, r)); }
    { vFloat c = F(2), r = F(0) * F(1); OUT(11, min(r, c)); }
    { vFloat r = F(0) * F(1); OUT(12, subvec_shflror1(r)); }
    { vFloat r = F(0) * F(1); OUT(13, subvec_shflshr1(r)); }
    { vFloat r = F(0) * F(1); OUT(14, abs(r)); }
    { vFloat c = F(2), r = F(0) * F(1); OUT(15, r * c); }   // the hardware waits by itself here: right with and without
}
