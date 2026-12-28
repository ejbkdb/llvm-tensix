// The scheduler moved the pushed instructions behind the vector code, and lanes were wrong without a message (FND-049).
// What it means: lane 0, then the other lanes. x is dst_reg[0], y is dst_reg[1].
// dst_reg[32]: x + 31, y + 57
// dst_reg[33]: y + 17, y + 17
// dst_reg[34]: x + 82, x + 82
// dst_reg[35]: y + 71, y + 71
// dst_reg[36]: x + 84, x + 50
// dst_reg[37]: x + 36, y + 29
using namespace sfpi;
void program() {
  vInt x = dst_reg[0]; vInt y = dst_reg[1];
  vInt v0 = x + 50;
  vInt v1 = y + 71;
  vInt v2 = y + 57;
  vInt v3 = y + 29;
  vInt v4 = x + 82;
  vInt v5 = y + 62;
  v5 = y + 17;
  __instrn_buffer[0] = 2063601414u;
  v2 = y + 53;
  v0 = x + 84;
  __instrn_buffer[0] = 2315268106u;
  __instrn_buffer[0] = 2063601414u;
  v3 = x + 36;
  v2 = x + 31;
  __instrn_buffer[0] = 2315268106u;
  dst_reg[32] = v2;
  dst_reg[33] = v5;
  dst_reg[34] = v4;
  dst_reg[35] = v1;
  dst_reg[36] = v0;
  dst_reg[37] = v3;
}
