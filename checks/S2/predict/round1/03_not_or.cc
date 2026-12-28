vFloat a = dst_reg[0], b = dst_reg[1], r = b;
v_if (!(a > 0.0f || b == 1.0f)) { r = 0.5f; } v_endif;
dst_reg[2] = r;
