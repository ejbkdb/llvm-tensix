vUInt a = dst_reg[0], r = 1;
v_if (a >= 100) { r = 2; } v_elseif (a == 5 || a == 6) { r = 3; } v_endif;
dst_reg[1] = r;
