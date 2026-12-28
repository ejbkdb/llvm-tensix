#include "v3.h"
void program() {
  vInt a = in(0), b = in(1), c = in(2), d = in(3), e = in(4), f = in(5), g = in(6), h = in(7);
  a = a + b; b = b ^ c; c = c + d; d = d ^ e; e = e + f; f = f ^ g; g = g + h; h = h ^ a;
  put(0, a); put(1, b); put(2, c); put(3, d); put(4, e); put(5, f); put(6, g); put(7, h);
}
