// FND-063: the source names both waits and counts them. Right with LLVM. GCC does not see them and adds its own two, so its recording needs eight.
using namespace sfpi;
[[gnu::always_inline]] static void body() {
  vFloat a = dst_reg[0];
  vFloat s = a * a + a;
  TTI_SFPNOP;
  s = subvec_shflror1(s);
  TTI_SFPNOP;
  dst_reg[32] = s;
}
void program() {
  TTI_SFPLOADI(0, 10, 7);          // the register that body() uses. Without this the early store can write the right value, left there by the program before
  lltt::record(0, 6);
  body();
  lltt::replay(0, 6);
}
