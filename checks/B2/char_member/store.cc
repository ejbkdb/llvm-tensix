// Stores a byte of a record and then reads the record as words, as tt-metal's DEVICE_PRINT does for a tile.
// The record has the size of the real one. A small one stays in registers, and then the store is never dropped.
struct Record {
  unsigned address;
  unsigned char format, count, code, size;
  unsigned char data[72];
};
volatile unsigned sent[20];
__attribute__((noinline)) void send(volatile unsigned *out, Record r) {
  r.size = 64;
  unsigned *words = reinterpret_cast<unsigned *>(&r);
  for (unsigned i = 0; i < sizeof(Record) / 4; ++i) out[i] = words[i];
}
unsigned answer() {
  Record r = {};
  r.format = 5;
  r.count = 16;
  r.code = 2;
  r.size = 1;
  send(sent, r);
  return sent[1];
}
#ifndef SCALAR
#include "../../v3/programs/v3.h"
void program() { put(0, vInt(int(answer()))); }
#endif
