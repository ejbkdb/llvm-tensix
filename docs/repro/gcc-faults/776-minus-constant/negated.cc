using namespace sfpi;
void program() {
  vInt a = 0x8000;
  dst_reg[32].mode<DataLayout::I32>() = -a;
}
