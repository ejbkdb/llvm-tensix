#include "v3.h"
void program() {
  vUInt a = as<vUInt>(in(0));
  vInt n = in(1) & 31;
  put(0, a << 7);
  put(1, a >> 9);
  put(2, shft(a, n));
  put(3, shft(a, -n));
  put(4, as<vInt>(a) >> 4);
}
