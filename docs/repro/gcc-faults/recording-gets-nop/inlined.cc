// FND-063: the recording asks for the four words that the source has. GCC 7.94.0 puts an SFPNOP before the rotation and one before the store, both inside the
// recording. So the recording ends before the store: the store runs once, too early, and the replay has none. No message. LLVM refuses the program.
using namespace sfpi;
[[gnu::always_inline]] static void body() {
  vFloat a = dst_reg[0];
  vFloat s = a * a + a;
  s = subvec_shflror1(s);
  dst_reg[32] = s;
}
void program() {
  TTI_SFPLOADI(0, 10, 7);          // the register that body() uses. Without this the early store can write the right value, left there by the program before
  lltt::record(0, 4);
  body();
  lltt::replay(0, 4);
}
