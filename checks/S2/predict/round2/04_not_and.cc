vFloat a = dst_reg[0], b = dst_reg[1], r = 4.0f;
v_if (!(a < b && b <= 2.5f)) { r = b; } v_endif;
dst_reg[2] = r;
