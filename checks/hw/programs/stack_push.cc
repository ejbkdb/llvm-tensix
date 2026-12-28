// The stack pointer: three saves at one address and three restores at the same address, last in first out, with lanes off. FND-017.
// Covers: INS-SFPSTORE INS-SFPLOAD FND-017
#include "v3.h"
void program() {
    LOAD(0, RAW, ROW_IN(0));
    LOAD(1, RAW, ROW_IN(1));
    LOAD(2, RAW, ROW_IN(2));
    LOAD(3, RAW, ROW_IN(3));
    SETTLE;
    TTI_SETC16(SFPU_STACK_Incr_ADDR32, 2);
    SETTLE;
    ONLY_NEGATIVE(3);
    STORE(0, ALL_LANES, ROW_OUT(0));
    STORE(1, ALL_LANES, ROW_OUT(0));
    STORE(2, ALL_LANES, ROW_OUT(0));
    LOAD(4, ALL_LANES, ROW_OUT(0));
    LOAD(5, ALL_LANES, ROW_OUT(0));
    LOAD(6, ALL_LANES, ROW_OUT(0));
    ALL_ON;
    SETTLE;
    TTI_SETC16(SFPU_STACK_Incr_ADDR32, 0);
    SETTLE;
    STORE(4, RAW, ROW_OUT(4));
    STORE(5, RAW, ROW_OUT(5));
    STORE(6, RAW, ROW_OUT(6));
}
