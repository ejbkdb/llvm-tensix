// A vector program for checks/v3/run.py, used by docs/user-guide.md. The driver calls program() once, with 32 input vectors in Dst.
#include "../../../checks/v3/programs/v3.h"

// Doubles the values that are at least zero and adds a half. Sets all others to 1.
void program() {
  vFloat a = small(0), r;
  v_if (a >= 0.0f) { r = a * 2.0f + 0.5f; } v_else { r = 1.0f; } v_endif;
  put(0, r);
}
