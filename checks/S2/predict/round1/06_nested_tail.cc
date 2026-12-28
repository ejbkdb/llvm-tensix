vInt a = dst_reg[0], b = dst_reg[1], c = dst_reg[2], r = 0;
v_if (a == 0) {
  r = 5;
  v_if (b < 0) { r = 6; } v_endif;
  v_if (c < 0) { r = r + 7; } v_endif;
} v_endif;
dst_reg[3] = r;
