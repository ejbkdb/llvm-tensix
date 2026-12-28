vUInt a = dst_reg[0], b = dst_reg[1], x = a, y = 40;
v_if (a <= b) { x = a - b; vUInt t = b + 6; y = t; } v_endif;
v_if (a < 3000) { y = x; } v_endif;
dst_reg[2] = x;
dst_reg[3] = y;
