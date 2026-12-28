extern int n;
void f() {
  vFloat a = dst_reg[0], b = dst_reg[1], r = a;
  int i = 0;
  do {
    v_if (b > 6.0f) { r = r * a; } v_else { r = -1.0f; } v_endif;
    b = b * a;
  } while (++i != n);
  dst_reg[2] = r;
}
