#include "v3.h"
void program() {
  vFloat a = small(0), b = small(1);
  put(0, a + b);
  put(1, a * b);
  put(2, a - b);
  put(3, -a);
}
