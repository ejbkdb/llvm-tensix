#include "ckernel.h"
#include "sfpi.h"
#undef v_else
#define v_else } __cc.pred(sfpi::SFPXPRED_MOD1_ELSE); if (0) {
