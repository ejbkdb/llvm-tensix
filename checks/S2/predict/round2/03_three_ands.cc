vInt a = dst_reg[0], b = dst_reg[1], c = dst_reg[2], r = c;
v_if (a != 0 && b <= 6 && !(c >= a)) { r = r + 8; } v_endif;
dst_reg[3] = r;
