#include "v3.h"
void program() {
  vInt a = in(0), r = 0;
  v_if ((a & 1) != 0) { r = r + 1;
    v_if ((a & 2) != 0) { r = r + 2;
      v_if ((a & 4) != 0) { r = r + 4;
        v_if ((a & 8) != 0) { r = r + 8;
          v_if ((a & 16) != 0) { r = r + 16;
            v_if ((a & 32) != 0) { r = r + 32; } v_else { r = r + 64; } v_endif;
          } v_endif;
        } v_else { r = r + 128; } v_endif;
      } v_endif;
    } v_endif;
  } v_endif;
  put(0, r);
}
