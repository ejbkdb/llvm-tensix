// FND-035: what does SFPSETMAN with an immediate put into the mantissa? SFPSETMAN.md: Imm12 << 11.
// dst_reg[32..35]: the instruction itself with Imm12 1, 2, 0x800 and 0xfff. dst_reg[36..39]: SFPI's setman(v, 1), (v, 2), (v, 0xfff), and
// setman(v, 0). expect.py holds what the document says for the instruction that GCC writes, so a pass shows that the instruction does that.
// It does not mean that SFPI's result is right: a mantissa of 1 was asked for.
// Covers: INS-SFPSETMAN FND-035
#include "v3.h"
#define ONE(imm, k) LOAD(0, RAW, ROW_IN(0)); TTI_SFPSETMAN(imm, 0, 1, 1); STORE(1, RAW, ROW_OUT(k))
void program() {
    ONE(1, 0); ONE(2, 1); ONE(0x800, 2); ONE(0xfff, 3);
    // As raw words: a load or store of floats would flush the denormals that a zero with a small mantissa becomes.
    vFloat v = as<vFloat>(vInt(dst_reg[0].mode<DataLayout::I32>()));
    dst_reg[36].mode<DataLayout::I32>() = as<vInt>(setman(v, 1));
    dst_reg[37].mode<DataLayout::I32>() = as<vInt>(setman(v, 2));
    dst_reg[38].mode<DataLayout::I32>() = as<vInt>(setman(v, 0xfff));
    dst_reg[39].mode<DataLayout::I32>() = as<vInt>(setman(v, 0));
}
