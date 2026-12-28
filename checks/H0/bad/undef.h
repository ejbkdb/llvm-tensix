// Every program calls a function that does not exist. `retain` keeps the call through the linker's removal of unused sections.
#ifndef __ASSEMBLER__
__attribute__((used, retain)) static void planted() { extern void planted_missing(); planted_missing(); }
#endif
