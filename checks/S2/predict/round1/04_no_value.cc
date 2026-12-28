vInt a = dst_reg[0], b = dst_reg[1], r;
v_if (a > b) { r = a; } v_endif;
v_if (b >= 3) { r = 9; } v_else { r = r + 2; } v_endif;
dst_reg[2] = r;
