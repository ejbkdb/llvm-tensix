// Workaround for GCC's fault in FND-057: the second assignment stands in a v_if.
// Covers: MSK-040, INS-SFPCONFIG, INS-SFPENCC
#include "../../v3/programs/v3.h"
void program() {
  vInt x = in(0), y = in(1), r = x + 1;
  __instrn_buffer[0] = 0x911000f1;  // SFPCONFIG 15, 0x1000, 1: ROW_MASK holds off lanes 0 to 7
  __instrn_buffer[0] = 0x8f000000;  // SFPNOP, so that no compiler's waits matter
  __builtin_rvtt_sfpencc(10, 3);
  v_if (y >= 0) { r = x + 2; }
  v_endif;
  __instrn_buffer[0] = 0x910000f1;  // SFPCONFIG 15, 0, 1
  __instrn_buffer[0] = 0x8f000000;
  put(0, r);
}
