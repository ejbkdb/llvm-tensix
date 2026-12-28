"""Flip the lowest operand bit of the last vector instruction of an object that is not a wait."""
import struct, sys
sys.path.insert(0, __file__.rsplit('/', 3)[0] + '/lib')
b = bytearray(open(sys.argv[1], 'rb').read())
shoff, = struct.unpack_from('<I', b, 32)
size, n, _ = struct.unpack_from('<HHH', b, 46)
at = None
for i in range(n):
    h = struct.unpack_from('<10I', b, shoff + i * size)
    if h[1] == 1 and h[2] & 4:
        for o in range(h[4], h[4] + h[5] - 3, 4):
            w, = struct.unpack_from('<I', b, o)
            op = (w >> 2 | w << 30 & 0xffffffff) >> 24
            if w & 3 != 3 and 0x70 <= op <= 0x99 and op != 0x8f:
                at = o
if at:
    w, = struct.unpack_from('<I', b, at)
    struct.pack_into('<I', b, at, w ^ 1 << 2 + 4)
    open(sys.argv[1], 'wb').write(b)
