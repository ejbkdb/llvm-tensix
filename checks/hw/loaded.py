#!/usr/bin/env python3
"""A digest of what a program puts on the card: its sections with the flag ALLOC, by type, address, size and bytes. The rest of the file names folders of the build and differs.

  loaded.py <program>       prints the digest. Needs nothing but Python, since it also runs inside a model's image (only_judged.sh)

checks/v7/kernels.py compares two caches in the same way.
"""
import hashlib, struct, sys


def loaded(path):
    with open(path, 'rb') as f:
        b = f.read()
    at, (size, n) = struct.unpack_from('<I', b, 32)[0], struct.unpack_from('<HH', b, 46)
    h = hashlib.sha256()
    for _, kind, flags, addr, o, length in (struct.unpack_from('<6I', b, at + i * size) for i in range(n)):
        if flags & 2:
            h.update(struct.pack('<3I', kind, addr, length) + (b'' if kind == 8 else b[o:o + length]))      # 8: no bytes in the file
    return h.hexdigest()


if __name__ == '__main__':
    print(loaded(sys.argv[1]))
