// SFPLOAD modes 14 and 15 write one half of a register and keep the other, in lanes that are on. So the old value is an input also where all lanes are on.
// Not in a condition: GCC 7.94.0 crashes on that.
// The example in the spec reads an odd address, which the simulator lacks. This one can run there.
// Covers: BLT-sfpload_lv, INS-SFPLOAD
#include "v3.h"
constexpr int LOW = 14, HIGH = 15;
void program() {
  vInt a = in(0), b = in(1);
  vInt low = __builtin_rvtt_sfpload_lv(ckernel::instrn_buffer, a.get(), 2, 0, 0, LOW, 7);
  vInt high = __builtin_rvtt_sfpload_lv(ckernel::instrn_buffer, a.get(), 2, 0, 0, HIGH, 7);
  put(0, low);
  put(1, high);
  put(2, a);
  vInt both = __builtin_rvtt_sfpload_lv(ckernel::instrn_buffer, b.get(), 0, 0, 0, LOW, 7);
  both = __builtin_rvtt_sfpload_lv(ckernel::instrn_buffer, both.get(), 2, 0, 0, HIGH, 7);
  put(3, both);
}
