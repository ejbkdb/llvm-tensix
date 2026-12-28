// One value kept through a condition: in lanes that are off, `b` must still be what it was. The mask is changed with the builtins that
// SFPI's v_if and v_endif come down to, because the lowering of whole conditions is B4's work.
//
// `b` lives on after the condition in a second register too (`kept`), so the compiler has to copy it. If it made that copy or the
// assignment without regard to the mask, or moved either across a change of the mask, some lane would differ.
// Covers: MSK-001, MSK-047, BLT-sfppushc, BLT-sfpsetcc, BLT-sfpassign_lv, BLT-sfppopc, INS-SFPSETCC, INS-SFPPUSHC, INS-SFPPOPC
using namespace sfpi;
void program() {
  auto in = [](int i) { return (__builtin_rvtt_sfpload)(ckernel::instrn_buffer, 2 * i, 0, 0, 4, 7); };
  auto out = [](int i, __xtt_vector v) { (__builtin_rvtt_sfpstore)(ckernel::instrn_buffer, v, 64 + 2 * i, 0, 0, 4, 7); };
  __xtt_vector a = in(0), b = in(1), c = in(2), kept = b;
  __builtin_rvtt_sfppushc(0);
  __builtin_rvtt_sfpsetcc(a, 0);  // lanes where a < 0
  b = __builtin_rvtt_sfpassign_lv(b, c);
  b = __builtin_rvtt_sfpxor_lv(b, b, a);
  __builtin_rvtt_sfppopc(0);
  out(0, b);
  out(1, kept);
  out(2, __builtin_rvtt_sfpxor(b, kept));
}
