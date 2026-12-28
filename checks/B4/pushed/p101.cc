// The scheduler moved the pushed instructions behind the vector code, and lanes were wrong without a message (FND-049).
// If nothing moves across them, it needs too many registers and is refused.
// What it means: lane 0, then the other lanes. x is dst_reg[0], y is dst_reg[1].
// dst_reg[32]: y + 10, y + 9
// dst_reg[33]: y + 61, y + 61
// dst_reg[34]: x + 77, x + 77
// dst_reg[35]: y + 98, x + 41
// dst_reg[36]: x + 49, y + 37
// dst_reg[37]: x + 81, x + 81
// dst_reg[38]: y + 70, y + 70
using namespace sfpi;
void program() {
  vInt x = dst_reg[0]; vInt y = dst_reg[1];
  vInt v0 = y + 61;
  vInt v1 = x + 77;
  vInt v2 = y + 70;
  vInt v3 = x + 81;
  vInt v4 = x + 41;
  vInt v5 = y + 37;
  vInt v6 = y + 9;
  __instrn_buffer[0] = 2063601414u;
  v4 = y + 98;
  __instrn_buffer[0] = 2315268106u;
  __instrn_buffer[0] = 2063601414u;
  v5 = y + 4;
  __instrn_buffer[0] = 2315268106u;
  __instrn_buffer[0] = 2063601414u;
  v5 = x + 49;
  __instrn_buffer[0] = 2315268106u;
  __instrn_buffer[0] = 2063601414u;
  v6 = y + 10;
  __instrn_buffer[0] = 2315268106u;
  dst_reg[32] = v6;
  dst_reg[33] = v0;
  dst_reg[34] = v1;
  dst_reg[35] = v4;
  dst_reg[36] = v5;
  dst_reg[37] = v3;
  dst_reg[38] = v2;
}
