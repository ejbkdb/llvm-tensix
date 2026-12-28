// In place of V3's program.h for a program built with an older SFPI release: the kernel library beside V3 needs the newest one. SFPI's headers
// themselves need no more than this. run.py --sfpi.
#pragma once
#include <cstdint>
namespace ckernel { extern volatile std::uint32_t *instrn_buffer; }
#include "sfpi.h"
extern "C" void program();
