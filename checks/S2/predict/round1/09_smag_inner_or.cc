vSMag a = dst_reg[0], b = dst_reg[1];
vInt r = 1;
v_if (a <= b) {
  v_if (a < 3 || b > 7) { r = 2; } v_endif;
} v_endif;
dst_reg[2] = r;
