using namespace sfpi;
void program() {
  vInt a = 0x801;
  dst_reg[32].mode<DataLayout::I32>() = 7 - a;
}
