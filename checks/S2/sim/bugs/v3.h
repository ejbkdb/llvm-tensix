// Helpers for the hand-written programs. All input and output is raw 32-bit words.
#pragma once
using namespace sfpi;
sfpi_inline vInt in(int i) { return dst_reg[i].mode<DataLayout::I32>(); }
// A whole number from -128 to 127 as a float, so that sums and products are exact.
sfpi_inline vFloat small(int i) { return convert<vFloat>(in(i) << 24 >> 24, RoundMode::Nearest); }
sfpi_inline void put(int i, vInt v) { dst_reg[32 + i].mode<DataLayout::I32>() = v; }
sfpi_inline void put(int i, vUInt v) { dst_reg[32 + i].mode<DataLayout::I32>() = as<vInt>(v); }
sfpi_inline void put(int i, vFloat v) { dst_reg[32 + i].mode<DataLayout::I32>() = as<vInt>(v); }
