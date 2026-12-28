#include "v3.h"
// Covers: PAS-schedule_3
// GCC bug, PAS-schedule_3: an instruction written as a number moves the row counter of Dst by 2 (INCRWC), so the load reads another row
// than the store wrote. GCC does not look into the number and takes the stored value. Without tree pass rvtt_schedule the program is right.
void program() {
  vInt a = in(0);
  put(0, a);
  __builtin_rvtt_ttinsn(ckernel::instrn_buffer, 0x38000000u | 2 << 14, 0, 0, 0);
  vInt b = dst_reg[32];
  put(3, b);
  __builtin_rvtt_ttincrwc(0, -2, 0, 0);
}
