// Every value has to move to the next register, and there is no free one.
// Spec: ADR-007
using namespace sfpi;
void program() {
  vFloat v0 = dst_reg[0];
  vFloat v1 = dst_reg[1];
  vFloat v2 = dst_reg[2];
  vFloat v3 = dst_reg[3];
  vFloat v4 = dst_reg[4];
  vFloat v5 = dst_reg[5];
  vFloat v6 = dst_reg[6];
  vFloat v7 = dst_reg[7];
  subvec_transp(v0, v1, v2, v3, v4, v5, v6, v7);
  subvec_transp(v1, v2, v3, v4, v5, v6, v7, v0);
  dst_reg[16] = v0;
  dst_reg[17] = v1;
  dst_reg[18] = v2;
  dst_reg[19] = v3;
  dst_reg[20] = v4;
  dst_reg[21] = v5;
  dst_reg[22] = v6;
  dst_reg[23] = v7;
}
