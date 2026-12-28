// The scheduler moved the pushed instructions behind the vector code, and lanes were wrong without a message (FND-049).
// What it means: lane 0, then the other lanes. x is dst_reg[0], y is dst_reg[1].
// dst_reg[32]: y + 35, y + 35
// dst_reg[33]: y + 4, y + 4
// dst_reg[34]: x + 24, x + 24
// dst_reg[35]: x + 82, y + 24
// dst_reg[36]: x + 50, x + 50
// dst_reg[37]: x + 66, x + 66
// dst_reg[38]: x + 98, x + 98
using namespace sfpi;
void program() {
  vInt x = dst_reg[0]; vInt y = dst_reg[1];
  vInt v0 = y + 35;
  vInt v1 = y + 4;
  vInt v2 = x + 50;
  vInt v3 = y + 74;
  vInt v4 = x + 40;
  vInt v5 = x + 24;
  vInt v6 = x + 66;
  v4 = y + 43;
  v3 = y + 24;
  v4 = x + 98;
  __instrn_buffer[0] = 2063601414u;
  v3 = x + 82;
  __instrn_buffer[0] = 2315268106u;
  dst_reg[32] = v0;
  dst_reg[33] = v1;
  dst_reg[34] = v5;
  dst_reg[35] = v3;
  dst_reg[36] = v2;
  dst_reg[37] = v6;
  dst_reg[38] = v4;
}
