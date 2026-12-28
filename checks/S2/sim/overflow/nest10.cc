#include "v3.h"
// Covers: MSK-061
// MSK-061: 10 nested v_if use 9 stack entries, as the outermost one uses none.
void program() {
  vInt a = in(0) & 1023, r = 0;
  v_if ((a & 1) == 0) { r = r + 1;
  v_if ((a & 2) == 0) { r = r + 1;
  v_if ((a & 4) == 0) { r = r + 1;
  v_if ((a & 8) == 0) { r = r + 1;
  v_if ((a & 16) == 0) { r = r + 1;
  v_if ((a & 32) == 0) { r = r + 1;
  v_if ((a & 64) == 0) { r = r + 1;
  v_if ((a & 128) == 0) { r = r + 1;
  v_if ((a & 256) == 0) { r = r + 1;
  v_if ((a & 512) == 0) { r = r + 1;
  r = r + 16; } v_else { r = r + 256; } v_endif;
  r = r + 16; } v_else { r = r + 256; } v_endif;
  r = r + 16; } v_else { r = r + 256; } v_endif;
  r = r + 16; } v_else { r = r + 256; } v_endif;
  r = r + 16; } v_else { r = r + 256; } v_endif;
  r = r + 16; } v_else { r = r + 256; } v_endif;
  r = r + 16; } v_else { r = r + 256; } v_endif;
  r = r + 16; } v_else { r = r + 256; } v_endif;
  r = r + 16; } v_else { r = r + 256; } v_endif;
  r = r + 16; } v_else { r = r + 256; } v_endif;
  put(0, r);
}
