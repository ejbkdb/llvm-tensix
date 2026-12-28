// Stores a value as U32 and loads it again as F32. Is the loaded value the stored one, bit for bit? See FND-041.
using namespace sfpi;
void program() {
  vFloat v = as<vFloat>(vUInt(dst_reg[11].mode<DataLayout::U32>()));
  dst_reg[15].mode<DataLayout::U32>() = as<vUInt>(v);
  dst_reg[63].mode<DataLayout::U32>() = as<vUInt>(vFloat(dst_reg[15].mode<DataLayout::F32>()));
}
