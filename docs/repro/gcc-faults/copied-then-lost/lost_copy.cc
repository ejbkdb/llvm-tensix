using namespace sfpi;
void program() {
  vInt x = 0, y;
  int n = 0;
  asm("" : "+r"(n));
  if (n) { v_if (x >= 9) { } v_endif; }
  v_if (x >= 0) { y = 1; x = y; } v_endif;
  dst_reg[33] = x;
  dst_reg[32] = y;
}
