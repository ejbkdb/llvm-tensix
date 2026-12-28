vFloat a = dst_reg[0], b = dst_reg[1], r = 0.0f;
v_block {
  v_and (a < 4.0f);
  r = a * b;
  v_and (b != 0.0f);
  r = b;
} v_endblock;
dst_reg[2] = r;
