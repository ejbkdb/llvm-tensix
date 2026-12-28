vFloat a = dst_reg[0], b = dst_reg[1], r = 2.0f;
v_if (a >= b) { r = a; } v_else { r = 1.0f; } v_endif;
dst_reg[2] = r;
