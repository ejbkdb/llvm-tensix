// Writes a record as words and then reads bytes of it.
struct Record {
  unsigned address;
  unsigned char format, count, code, size;
  unsigned char data[24];
};
volatile unsigned word = 0x40021005;
Record record;
__attribute__((noinline)) unsigned receive(Record *r, unsigned *words, unsigned w) {
  r->size = 1;
  r->count = 2;
  words[1] = w;
  return r->size + 256 * r->count;
}
unsigned answer() { return receive(&record, reinterpret_cast<unsigned *>(&record), word); }
#ifndef SCALAR
#include "../../v3/programs/v3.h"
void program() { put(0, vInt(int(answer()))); }
#endif
