#include "v3.h"
void program() {
  vFloat a = small(0);
  put(0, a * 0.5f + 3.25f);
  put(1, a + 1048577.0f);
  put(2, vFloat(-0.3333333432674408f));
  put(3, a * -1.0f);
}
