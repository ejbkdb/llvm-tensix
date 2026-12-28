#include "v3.h"
void program() {
  vFloat a = small(0), b = small(1), c = small(2);
  put(0, a * b + c);
  put(1, a * b - c);
  put(2, c - a * b);
}
