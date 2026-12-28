// The same, and the change is in a recording that is replayed.
// Covers: MSK-062, INS-SFPCONFIG
#include "lltt.h"
using namespace sfpi;
static volatile int four = 4;
void program() {
  vConstIntPrgm0 = vInt(dst_reg[0]);
  lltt::record<lltt::NoExec>(0, 1);
  TTI_SFPCONFIG(0, 12, 0);
  for (int i = 0; i < four; i++) {
#ifdef __clang__
    vInt old = vConstIntPrgm0;
    l_reg[LRegs::LReg0] = vInt(dst_reg[8]);
    lltt::replay(0, 1);
    dst_reg[32] = vInt(dst_reg[1]) ^ old;
#else
    // GCC reads the register where the value is used, too late here (FND-042). So it gets the uses in front of the change.
    dst_reg[32] = vInt(dst_reg[1]) ^ vConstIntPrgm0;
    l_reg[LRegs::LReg0] = vInt(dst_reg[8]);
    lltt::replay(0, 1);
#endif
    dst_reg[48] = vConstIntPrgm0;
    dst_reg++;
  }
  dst_reg += -4;
}
