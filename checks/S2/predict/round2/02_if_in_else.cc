vInt a = dst_reg[0], b = dst_reg[1], r = 12;
v_if (a >= 2048) { r = b; } v_else {
  v_if (b == a) { r = a + 5; } v_endif;
} v_endif;
dst_reg[2] = r;
