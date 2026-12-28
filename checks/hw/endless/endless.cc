// A planted stall for the probe and the card runner: the math processor never comes back.
#include "v3.h"
void program() {
    for (;;) {
        asm volatile("nop");
    }
}
