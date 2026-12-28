#include "v3.h"
// Covers: PAS-replay_7
// GCC bug, PAS-replay_7: the program records slots 8 to 11, then 0 to 3, and plays 0 to 3 at the end. GCC's own replay takes slots 0 to 3
// in between, so the last line repeats the wrong four instructions. Without the replay pass the program is right.
void program() {
  vInt a = in(0), b = in(1);
  __builtin_rvtt_ttreplay(8, 4, 0, 1);
  dst_reg[48] = a; dst_reg[49] = a; dst_reg[50] = a; dst_reg[51] = a;
  __builtin_rvtt_ttreplay(0, 4, 0, 1);
  put(0, b); put(1, b); put(2, b); put(3, b);
  __builtin_rvtt_ttreplay(0, 4, 0, 0);
  put(4, a); put(5, b); put(6, a); put(7, b);
  put(4, a); put(5, b); put(6, a); put(7, b);
  put(4, a); put(5, b); put(6, a); put(7, b);
  put(0, a); put(1, a); put(2, a); put(3, a);
  __builtin_rvtt_ttreplay(0, 4, 0, 0);
}
