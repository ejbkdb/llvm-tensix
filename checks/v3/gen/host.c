/* What the intrinsics in the generator's LLVM IR mean, on the host, so that test_ir.py can run a printed program without a Tensix
   compiler. Vectors come by pointer. Conditions are kept as numbers of 32-bit lane masks; sfpxcond applies one to the mask, which is what
   GCC's condition lowering does by spec/masks.md. Written from spec/builtins.yaml. Leaves out rounding and flushing: the caller asks
   lang.py for the same. */
#include <stdint.h>
typedef uint32_t u;
u dst[64][32];
static u on, stack[8], cond[4096];
static int top, conds;
#define EACH for (int l = 0; l < 32; l++)
void c_begin(void) { on = ~0u; top = 0; conds = 1; }
int c_end(void) { return on == ~0u && top == 0; }
void c_sfpload(u *r, void *p, u *o, u i, u m, u a) { EACH r[l] = dst[i / 2][l]; }
void c_sfpstore(void *p, u *x, u i, u m, u a) { EACH if (on >> l & 1) dst[i / 2][l] = x[l]; }
/* Mode 8 sets the high half and keeps the low one. The lanes that are off keep the old value, which is poison if nobody needs them. */
void c_sfploadi(u *r, void *p, u *o, u i, u m) { EACH r[l] = !(on >> l & 1) ? o[l] : m == 8 ? (o[l] & 0xffff) | i << 16 : m == 4 ? (u)(int16_t)i : i; }
void c_sfpassign_lv(u *r, u *o, u *a) { EACH r[l] = on >> l & 1 ? a[l] : o[l]; }
void c_sfpiadd_v(u *r, u *o, u *a, u *b, u m) { EACH r[l] = m & 2 ? b[l] - a[l] : a[l] + b[l]; }
void c_sfpand(u *r, u *o, u *a, u *b) { EACH r[l] = a[l] & b[l]; }
void c_sfpor(u *r, u *o, u *a, u *b) { EACH r[l] = a[l] | b[l]; }
void c_sfpxor(u *r, u *o, u *a, u *b) { EACH r[l] = a[l] ^ b[l]; }
void c_sfpnot(u *r, u *o, u *a) { EACH r[l] = ~a[l]; }
void c_sfpabs(u *r, u *o, u *a, u m) { EACH r[l] = a[l] >> 31 ? -a[l] : a[l]; }
void c_sfplz(u *r, u *o, u *a, u m) { EACH r[l] = a[l] ? __builtin_clz(a[l]) : 32; }
static u shift(u x, int n) { return n >= 0 ? x << (n & 31) : (u)((int)x >> (-n & 31)); }
void c_sfpshft_v(u *r, u *o, u *a, u *b, u m) { EACH r[l] = shift(a[l], (int)b[l]); }
void c_sfpshft_i(u *r, void *p, u *o, u *a, u i, u m) { EACH r[l] = shift(a[l], (int)i); }
void c_sfppushc(u m) { stack[top++] = on; }
void c_sfppopc(u m) { on = stack[--top]; }
void c_sfpcompc(void) { on = (top ? stack[top - 1] : ~0u) & ~on; }
/* A pushed instruction: SFPENCC turns all lanes on, SFPSETCC keeps lane 0 or the others of those that are on. */
void c_pushed(u w) { on = w == 0x8a00300a ? ~0u : on & (w == 0x7b000f06 ? 1 : ~1u); }
void c_ttinsn(void *p, u w, u m, u o, u i) { c_pushed(w); }
static u prgm[16][32];
void c_sfpwriteconfig_v(u *a, u m, u n) { EACH if (on >> l % 8 & 1) prgm[n][l] = a[l % 8]; }
void c_sfpreadlreg(u *r, u n) { EACH r[l] = prgm[n][l]; } /* L9 is never written: 0 */
void c_sfpswap(u *r, u *a, u *b, u m) { EACH { int go = on >> l & 1; r[l] = go ? b[l] : a[l]; r[32 + l] = go ? a[l] : b[l]; } }
void c_sfptransp(u *r, u *a, u *b, u *c, u *d, u *e, u *f, u *g, u *h) {
  u *x[8] = {a, b, c, d, e, f, g, h};
  for (int v = 0; v < 8; v++) EACH r[32 * v + l] = on >> l & 1 ? x[v & 4 | l / 8][8 * (v & 3) + l % 8] : x[v][l];
}
static float fl(u x) { float f; __builtin_memcpy(&f, &x, 4); return f; }
static u look(u x, u a, u b) { float f = fl(a) * fl(x & 0x7fffffff) + fl(b); u r; __builtin_memcpy(&r, &f, 4); return (r & 0x7fffffff) | (x & 0x80000000); }
static u fp8(u x) { return x == 0xff ? 0 : x >> 7 << 31 | (127 - (x >> 4 & 7)) << 23 | (x & 15) << 19; }
static u fp16(u x) { u e = x >> 10 & 31; return x >> 15 << 31 | (e == 31 ? 0 : e + 112) << 23 | (x & 1023) << 13; }
/* Both keep the sign of the operand: mode 4, and mode 6 of SFPLUTFP32, whose six pieces begin at 0, 0.5, 1, 1.5, 2 and 3. */
void c_sfplut(u *r, u *o, u *a, u *b, u *c, u *d, u m) {
  EACH { u x = d[l] & 0x7fffffff, k = (x < 0x3f800000 ? a : x < 0x40000000 ? b : c)[l]; r[l] = look(d[l], fp8(k >> 8 & 255), fp8(k & 255)); }
}
void c_sfplutfp32_6r(u *r, u *o, u *a, u *b, u *c, u *e, u *f, u *g, u *d, u m) {
  EACH {
    u x = d[l] & 0x7fffffff, n = x < 0x3f800000 ? 0 : x < 0x40000000 ? 1 : 2, *s[3] = {a, b, c}, *i[3] = {e, f, g};
    int high = n == 0 ? x >= 0x3f000000 : n == 1 ? x >= 0x3fc00000 : x >= 0x40400000;
    r[l] = m == 4 ? look(d[l], s[n][l], i[n][l]) : look(d[l], fp16(s[n][l] >> 16 * high & 0xffff), fp16(i[n][l] >> 16 * high & 0xffff));
  }
}
u c_sfpxpred(u m, u t) { return t; }
u c_sfpxcond(u m, u t, u c) { on &= cond[c]; return t; }
u c_sfpxlogic(u m, u a, u b) { cond[conds] = m == 0 ? cond[a] & cond[b] : m == 1 ? cond[a] | cond[b] : ~cond[b]; return conds++; }
u c_sfpxcmp(u *a, u *b, u m) {
  u r = 0, k = m & 15;
  EACH {
    /* Type 3 is float: -NaN < -inf < -0 < +0 < inf < NaN. The integer types compare by the sign of the difference. */
    int x = (int)a[l], y = (int)b[l], fl = m >> 4 == 3;
    x = fl && x < 0 ? (int)~(u)x ^ (int)0x80000000 : x, y = fl && y < 0 ? (int)~(u)y ^ (int)0x80000000 : y;
    int less = fl ? x < y : (int)(a[l] - b[l]) < 0, more = fl ? y < x : (int)(b[l] - a[l]) < 0, same = a[l] == b[l];
    r |= (u)(k == 0 ? less : k == 1 ? !less : k == 2 ? same : k == 3 ? !same : k == 4 ? more : !more) << l;
  }
  cond[conds] = r;
  return conds++;
}
