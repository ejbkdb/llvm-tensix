using namespace sfpi;
void program() {
  vInt a = 0x7fff, b = dst_reg[0].mode<DataLayout::I32>();
  dst_reg[32].mode<DataLayout::I32>() = b + (-a);
}
