vFloat a = dst_reg[0], b = dst_reg[1], r = b;
v_if (a < -1.0f) { r = 3.0f; } v_elseif (a != 1.0f) { r = a; } v_else { r = 0.0f; } v_endif;
dst_reg[2] = r;
