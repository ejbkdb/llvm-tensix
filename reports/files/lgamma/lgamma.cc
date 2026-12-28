#include "ckernel_sfpu_lgamma.h"
#ifndef ACC
#define ACC true
#endif
void lg() { ckernel::sfpu::calculate_lgamma_stirling<false, ACC, N>(); }
