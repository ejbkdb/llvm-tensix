// 0.0 - 1.0 with L11 changed. GCC takes L11, and so did LLVM up to 46cab93ae: FND-058.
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
  vFloat one = 1.0f;
  vFloat zero = 0.0f;
  dst_reg[32] = zero - one;
  reset();
}
