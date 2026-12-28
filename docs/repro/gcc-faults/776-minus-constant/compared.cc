// A comparison of two integer constants. It needs their difference, 5 - 0x7fff, and 7.76.0 loses the minus. So both conditions are false.
using namespace sfpi;
void program() {
  vInt r = 0, q = 0;
  v_if (vInt(5) < vInt(0x7fff)) { r = 1; } v_endif;
  v_if (vInt(0x7fff) > vInt(5)) { q = 1; } v_endif;
  dst_reg[32].mode<DataLayout::I32>() = r;
  dst_reg[33].mode<DataLayout::I32>() = q;
}
