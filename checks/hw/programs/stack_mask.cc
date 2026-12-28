// Does the all-lanes mode save and restore every lane while some lanes are off? FND-017.
// Covers: INS-SFPSTORE INS-SFPLOAD FND-017
#include "v3.h"
void program() {
    LOAD(0, RAW, ROW_IN(0));
    LOAD(1, RAW, ROW_IN(1));
    LOAD(2, RAW, ROW_IN(3));
    LOAD(3, RAW, ROW_IN(3));
    ONLY_NEGATIVE(1);
    STORE(0, ALL_LANES, ROW_OUT(0));  // every lane
    STORE(0, RAW, ROW_OUT(1));        // only the lanes that are on
    LOAD(2, ALL_LANES, ROW_IN(2));    // every lane
    LOAD(3, RAW, ROW_IN(2));          // only the lanes that are on
    ALL_ON;
    STORE(2, RAW, ROW_OUT(2));
    STORE(3, RAW, ROW_OUT(3));
}
