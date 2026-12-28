// Whether the machine has ROW_MASK: a store does not write the row, whatever the compiler does with values.
// Covers: INS-SFPCONFIG
#include "../../v3/programs/v3.h"
void program() {
  vInt x = in(0), y = in(1);
  put(0, x);
  __instrn_buffer[0] = 0x911000f1;  // SFPCONFIG 15, 0x1000, 1: ROW_MASK holds off lanes 0 to 7
  __instrn_buffer[0] = 0x8f000000;  // SFPNOP, so that no compiler's waits matter
  __builtin_rvtt_sfpencc(10, 3);
  put(0, y);
  __instrn_buffer[0] = 0x910000f1;  // SFPCONFIG 15, 0, 1
  __instrn_buffer[0] = 0x8f000000;
}
