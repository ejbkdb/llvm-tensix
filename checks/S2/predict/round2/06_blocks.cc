vInt a = dst_reg[0], b = dst_reg[1], r = 0, s = 9;
v_block {
  v_and (a >= 0);
  r = 4;
  v_and (b < 100 || a == 50);
  r = 5;
  v_if (b < 0) { s = b; } v_endif;
} v_endblock;
dst_reg[2] = r;
dst_reg[3] = s;
