// x < y with L11 changed. SFPI 7.67.0 works out y * L11 + x: FND-058. 7.94.0 has SFPGT for this and is right.
using namespace sfpi;
// L11 = 2.0, in another function, as ckernel_sfpu_softmax_k.h does it
__attribute__((noinline)) static void set() {
  TTI_SFPLOADI(0, 8, 0x4000);
  TTI_SFPLOADI(0, 10, 0);
  TTI_SFPCONFIG(0, 11, 0);
}
__attribute__((noinline)) static void reset() { TTI_SFPCONFIG(0, 11, 1); }  // -1.0 again
// 1.0 to 1.99 in steps of 1/128, so that every step below is exact
sfpi_inline vFloat small(int row) { return as<vFloat>((vInt(dst_reg[row]) & 0x7f0000) | 0x3f800000); }
void program() {
  set();
  vFloat x = small(0), y = small(1), z = 3.0f;
  v_if (x < y) { z = 5.0f; }
  v_endif;
  dst_reg[32] = z;
  reset();
}
