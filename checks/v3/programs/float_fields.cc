#include "v3.h"
void program() {
  vFloat a = small(0) + 1000.0f;
  put(0, exexp(a));
  put(1, setexp(a, 127));
  put(2, setsgn(a, 1));
  put(3, abs(small(1)));
  put(4, as<vInt>(exman(a)));
}
