#include "v3.h"
// Covers: PAS-synth_opcode, PAS-synth_renumber, PAS-synth_split
// Instructions built at run time (PAS-synth_split, PAS-synth_renumber, PAS-synth_opcode): the immediates come from memory.
void program() {
  volatile int source = 3;
  int x = source;
  vInt a = in(0), b = in(1);
  for (int i = 0; i < 2; i++) { vInt t = in(i); t = t << (x + i); put(i, t); }
  a = a << x;
  b = b << x;
  put(2, a ^ b);
  put(3, in(2) + x);
}
