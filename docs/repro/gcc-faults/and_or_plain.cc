#include "v3.h"
void program() {
  vInt speed = in(3), height = in(4), out = 7;
  v_if (speed < 0) { v_if (height < 0 || speed == -9) { out = 100; } v_endif; } v_endif;
  put(0, out);
}
