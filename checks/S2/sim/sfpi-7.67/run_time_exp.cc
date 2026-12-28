// PAS-sfpi767_5: with a value known only at run time, SFPI 7.67.0 changes places of source and result in the instruction word.
#include "v3.h"
// Covers: PAS-sfpi767_5
volatile unsigned n = 130;
void program() {
  vFloat a = dst_reg[0], b = dst_reg[1];
  unsigned x = n;
  dst_reg[32] = setexp(a, x);
  dst_reg[33] = a;
  dst_reg[34] = b;
}
