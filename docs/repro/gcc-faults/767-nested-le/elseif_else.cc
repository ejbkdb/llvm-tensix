using namespace sfpi;
void program() {
  vInt a = dst_reg[0], b = dst_reg[1], r = 3;
  a = (a & 7) - 3;
  b = (b & 7) - 3;
  v_if (b < 0) { r = 2; } v_elseif (a <= 0) { r = 1; } v_else { r = 7; } v_endif;
  dst_reg[32] = r;
}
