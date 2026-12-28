// FND-063, second part: GCC 7.94.0 does not see a REPLAY that is written as a TTI_ macro. It finds body() twice and puts a recording of its own into the hand-written one.
// The simulator stops: "nested REPLAY instruction loaded inside a REPLAY buffer". LLVM is right. Without the second body() GCC is right too.
using namespace sfpi;
[[gnu::always_inline]] static void body() {
  vFloat a = dst_reg[0];
  vFloat s = a * a + a;
  dst_reg[32] = s;
  dst_reg[33] = a;
}
void program() {
  TTI_REPLAY(0, 4, 0, 1);
  body();
  TTI_REPLAY(0, 4, 0, 0);
  body();
}
