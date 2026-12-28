#include "v3.h"
void program() {
  vInt a = in(0), b = in(1);
  put(0, a + b);
  put(1, a - b);
  put(2, a + 1000);
  put(3, a - 5);
  put(4, a + 123456789);
}
