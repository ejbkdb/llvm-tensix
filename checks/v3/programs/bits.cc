#include "v3.h"
void program() {
  vUInt a = as<vUInt>(in(0)), b = as<vUInt>(in(1));
  put(0, a & b);
  put(1, a | b);
  put(2, a ^ b);
  put(3, ~a);
  put(4, (a & 0xff00ff00) | (b & 0x00ff00ff));
}
