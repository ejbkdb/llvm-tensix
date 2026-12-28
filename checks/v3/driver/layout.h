// Addresses in the core's memory. checks/v3/run.py reads them from here, and so can a probe.
#pragma once
#define V3_GO 0x30000       // host: step number, 1 and up, or V3_STOP
#define V3_PROGRAM 0x30010  // host: index of the program for this step
#define V3_NOW 0x30020      // core: index of the program it is running
#define V3_DONE 0x30030     // core: last step finished
#define V3_IN 0x31000       // host: three tiles in
#define V3_OUT 0x35000      // core: three tiles out
#define V3_STOP 0xffffffff
