vInt a = dst_reg[0], b = dst_reg[1], x = 7, y = a;
v_if (b < 9 && !(a < 0)) { x = b - a; y = y + b; } v_endif;
dst_reg[2] = x;
dst_reg[3] = y;
