extern int n;
void f() {
  vInt a = dst_reg[0], r = 3;
  int i = 0;
  do {
    v_if (a <= 8) { r = r + a; } v_else { vInt t = a + 1; r = t; } v_endif;
    a = a + 2;
  } while (++i != n);
  dst_reg[1] = r;
}
