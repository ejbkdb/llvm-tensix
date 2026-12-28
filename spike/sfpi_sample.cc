namespace ckernel { extern volatile unsigned long instrn_buffer[]; }
#include "sfpi.h"
using namespace sfpi;
void f(){ vFloat a = dst_reg[0]; v_if (a < 0.0f) { a = a * a + 1.0f; } v_endif; dst_reg[0] = a; }
