vInt a = dst_reg[0], b = dst_reg[1], r = 4;
v_if ((a < 0 || b != 6) && a < 20) { r = 11; } v_endif;
dst_reg[2] = r;
