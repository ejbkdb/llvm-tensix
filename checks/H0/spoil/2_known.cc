// Loads through address modes 0 to 7, which must add nothing, then writes sums whose values expect.py knows.
// With -DPLANTED the compiler under test gets another program: one wrong value in the last place.
#include "../../v3/programs/v3.h"
#define THROUGH(m) TTI_SFPLOAD(0, 4, m, 2 * (m));
void program() {
  THROUGH(0) THROUGH(1) THROUGH(2) THROUGH(3) THROUGH(4) THROUGH(5) THROUGH(6) THROUGH(7)
  put(0, in(0) + in(1));
#ifdef PLANTED
  put(31, in(2) + 1);
#else
  put(31, in(2));
#endif
}
