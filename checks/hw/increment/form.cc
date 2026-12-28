// FND-053. run.py sets READ (what reads s), WAIT and STEP (what stands behind the multiply-add) and builds one program for each choice.
// s waits for m, so the hardware holds the multiply-add back. dst_reg++ is an INCRWC, goes to the matrix unit and passes it (FND-051). So the reader gets the value from before.
// dst_reg[0], [1], [3]: a, b and c. dst_reg[2]: the right result, worked out by run.py. dst_reg[32], [34]: the result of the second and of the
// first pass through the same code. The first one comes from memory and not from the instruction cache, so there can be gaps between the instructions, and a gap is a wait.
// dst_reg[33]: how often each lane was wrong in 2,000 more tries.
#include "v3.h"
INLINE vFloat calculate() {
    vFloat a = as<vFloat>(in(0)), b = as<vFloat>(in(1)), c = as<vFloat>(in(3));
    vFloat m = a * b;
    vFloat s = m * b + a;
    WAIT STEP
    READ
    TTI_SETRWC(ckernel::p_setrwc::CLR_NONE, 0, 0, 0, 0, ckernel::p_setrwc::SET_D);      // dst_reg back to 0, where V3's driver has started
    return s;
}
extern "C" [[gnu::noinline]] void once() { put(0, calculate()); }
extern "C" [[gnu::noinline]] void twice() { for (int i = 0; i < 2; i++) { once(); if (i == 0) { put(2, in(32)); } } }
void program() {
    twice();
    vInt wrong = 0;
    for (int i = 0; i < 2000; i++) { v_if (as<vInt>(calculate()) != in(2)) { wrong += 1; } v_endif; }
    put(1, wrong);
}
