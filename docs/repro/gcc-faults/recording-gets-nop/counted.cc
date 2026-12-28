// FND-063: as inlined.cc, but the recording asks for the two words more that GCC adds. Right with GCC. LLVM refuses it, because the source has only four words.
using namespace sfpi;
[[gnu::always_inline]] static void body() {
  vFloat a = dst_reg[0];
  vFloat s = a * a + a;
  s = subvec_shflror1(s);
  dst_reg[32] = s;
}
void program() {
  TTI_SFPLOADI(0, 10, 7);          // the register that body() uses. Without this the early store can write the right value, left there by the program before
  lltt::record(0, 6);
  body();
  lltt::replay(0, 6);
}
