// The row that ROW_MASK holds off keeps the old value, also behind the word of SFPENCC 3, 10.
// Covers: MSK-040, INS-SFPCONFIG, INS-SFPENCC
#include "../../v3/programs/v3.h"
void program() {
  vInt x = in(0), r = x + 1;
  __instrn_buffer[0] = 0x911000f1;  // SFPCONFIG 15, 0x1000, 1: ROW_MASK holds off lanes 0 to 7
  __instrn_buffer[0] = 0x8f000000;  // SFPNOP, so that no compiler's waits matter
  __instrn_buffer[0] = 0x8a00300a;  // SFPENCC 3, 10
  r = x + 2;
  __instrn_buffer[0] = 0x910000f1;  // SFPCONFIG 15, 0, 1
  __instrn_buffer[0] = 0x8f000000;
  put(0, r);
}
