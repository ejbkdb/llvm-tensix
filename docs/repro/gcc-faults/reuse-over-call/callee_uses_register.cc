// The same, but the function stores elsewhere. GCC keeps the value in a register instead of loading it, and the function uses that register: FND-055.
using namespace sfpi;
__attribute__((noinline)) static void other() { dst_reg[33] = vInt(dst_reg[2]); }
void program() {
  vInt a = vInt(dst_reg[0]);
  dst_reg[1] = a;
  other();
  dst_reg[32] = vInt(dst_reg[1]);  // still dst_reg[0]
}
