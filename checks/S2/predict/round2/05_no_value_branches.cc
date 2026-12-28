vInt a = dst_reg[0], b = dst_reg[1], r;
v_if (a < 30) { r = b + 1; } v_else { r = b + 2; } v_endif;
v_if (b != 77) { r = r + a; } v_endif;
r = r + 3;
dst_reg[2] = r;
