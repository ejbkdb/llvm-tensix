vSMag a = dst_reg[0], b = dst_reg[1];
vInt r = 2;
v_if (a == b) { r = 0x12345678; } v_elseif (b >= -9) { r = 3; } v_endif;
dst_reg[2] = r;
