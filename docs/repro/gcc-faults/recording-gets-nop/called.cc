// FND-063: as inlined.cc, but the recorded function is called.
using namespace sfpi;
[[gnu::noinline]] static void body() {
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
