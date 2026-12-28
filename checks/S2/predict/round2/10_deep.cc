vInt a = dst_reg[0], b = dst_reg[1], c = dst_reg[2], r = 1;
v_if (a < 0) {
  v_if (b < 0) {
    r = 2;
    v_if (c < 0) { r = 3; } v_else { r = r + 1; } v_endif;
  } v_endif;
  dst_reg[4] = c;
} v_endif;
dst_reg[3] = r;
