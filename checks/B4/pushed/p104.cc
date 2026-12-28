// The scheduler moved the pushed instructions behind the vector code, and lanes were wrong without a message (FND-049).
// If nothing moves across them, it needs too many registers and is refused.
// What it means: lane 0, then the other lanes. x is dst_reg[0], y is dst_reg[1].
// dst_reg[32]: y + 97, y + 97
// dst_reg[33]: x + 83, y + 75
// dst_reg[34]: x + 25, x + 22
// dst_reg[35]: y + 82, y + 82
// dst_reg[36]: y + 43, y + 43
// dst_reg[37]: x + 59, x + 59
// dst_reg[38]: y + 57, y + 16
using namespace sfpi;
void program() {
  vInt x = dst_reg[0]; vInt y = dst_reg[1];
  vInt v0 = x + 22;
  vInt v1 = x + 59;
  vInt v2 = x + 6;
  vInt v3 = y + 75;
  vInt v4 = y + 97;
  vInt v5 = y + 43;
  vInt v6 = y + 16;
  __instrn_buffer[0] = 2063601414u;
  v3 = x + 83;
  __instrn_buffer[0] = 2315268106u;
  v2 = y + 82;
  __instrn_buffer[0] = 2063601414u;
  v6 = y + 57;
  v0 = x + 37;
  v0 = x + 25;
  __instrn_buffer[0] = 2315268106u;
  dst_reg[32] = v4;
  dst_reg[33] = v3;
  dst_reg[34] = v0;
  dst_reg[35] = v2;
  dst_reg[36] = v5;
  dst_reg[37] = v1;
  dst_reg[38] = v6;
}
