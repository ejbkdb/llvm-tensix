// Included before every V3 program. SFPI's headers need the ckernel namespace, and the driver calls the program by its plain name.
#include "ckernel.h"
#include "sfpi.h"
extern "C" void program();
