// Stores a value, calls a function that stores there too, and loads again. GCC does not load again: FND-055.
using namespace sfpi;
__attribute__((noinline)) static void change() { dst_reg[1] = vInt(0); }
void program() {
  vInt a = vInt(dst_reg[0]);
  dst_reg[1] = a;
  change();
  dst_reg[32] = vInt(dst_reg[1]);  // 0, which change() has stored
}
