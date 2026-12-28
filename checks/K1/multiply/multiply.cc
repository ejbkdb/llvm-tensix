// One vector multiply through SFPI: C++, clang, LLVM's assembler, the linker, the simulator.
// Covers: BLT-sfpload, BLT-sfpmul, BLT-sfpstore, INS-SFPLOAD, INS-SFPMUL, INS-SFPSTORE
using namespace sfpi;
void program() { dst_reg[32] = dst_reg[0] * dst_reg[1]; }
