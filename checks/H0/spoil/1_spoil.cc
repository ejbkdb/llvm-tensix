// Leaves behind everything a program can change about addressing: the Dst counter, and all eight address modes.
// V3's driver must undo it, or 2_known.cc compares the wrong places on both sides.
#include "../../v3/programs/v3.h"
void program() {
  put(0, in(0));
  TTI_SETC16(ADDR_MOD_DST_SEC0_DestIncr_ADDR32, 32); TTI_SETC16(ADDR_MOD_DST_SEC1_DestIncr_ADDR32, 64);
  TTI_SETC16(ADDR_MOD_DST_SEC2_DestIncr_ADDR32, 32); TTI_SETC16(ADDR_MOD_DST_SEC3_DestIncr_ADDR32, 64);
  TTI_SETC16(ADDR_MOD_DST_SEC4_DestIncr_ADDR32, 32); TTI_SETC16(ADDR_MOD_DST_SEC5_DestIncr_ADDR32, 64);
  TTI_SETC16(ADDR_MOD_DST_SEC6_DestIncr_ADDR32, 32); TTI_SETC16(ADDR_MOD_DST_SEC7_DestIncr_ADDR32, 64);
  TTI_SETRWC(0, 0, 8, 0, 0, 4);  // Dst counter and its saved copy to 8
}
