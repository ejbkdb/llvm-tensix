// x gets two values one after the other, then an if that does not run. GCC sets x only inside the if and stores a register that was never set.
using namespace sfpi;
void program() {
  int n = 0, m = 1;
  asm("" : "+r"(n), "+r"(m));
  vFloat x = 1.0f; x = 0.0f;
  if (n) {
    dst_reg[33] = x;
    if (m) x = 1.0f;
  }
  dst_reg[32] = x;
}
