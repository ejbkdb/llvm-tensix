#!/usr/bin/env python3
"""Do two kernel caches of tt-metal put the same bytes on the card?

  kernels.py <cache> <other cache>      a minute, host only, reads both. <cache> is a folder tt-metal-cache<number>

Compares the sections of every ELF file that are loaded (flag ALLOC): type, address, size and bytes. The rest of a file names folders of the build and
differs. Passes if both caches hold the same files and all are equal.
What a pass proves: a model started with either cache runs the same code. What it does not prove: anything about a cache that tt-metal later adds to.
"""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, f'{HERE}/../../tools/trace')
import evidence


def loaded(path):
    with open(path, 'rb') as f:
        b = f.read()
    at, (size, n) = struct.unpack_from('<I', b, 32)[0], struct.unpack_from('<HH', b, 46)
    rows = [struct.unpack_from('<6I', b, at + i * size) for i in range(n)]
    return [(kind, addr, length, b'' if kind == 8 else b[o:o + length]) for _, kind, flags, addr, o, length in rows if flags & 2]      # 8: no bytes in the file


def files(top):
    return {os.path.relpath(f'{d}/{f}', top) for d, _, fs in os.walk(top) for f in fs if f.endswith('.elf')}


if len(sys.argv) != 3:
    sys.exit(__doc__)
evidence.start('v7_kernels', target='none')
one, two = [files(x) for x in sys.argv[1:]]
fail = [f'only in one of the two: {p}' for p in sorted(one ^ two)] + ['the first cache holds no kernels'] * (not one)
sections = 0
for p in sorted(one & two):
    a, b = [loaded(f'{x}/{p}') for x in sys.argv[1:]]
    sections += len(a)
    if a != b or not a:
        fail.append(f'{p}: {"differs" if a else "nothing is loaded"}')
for f in fail[:20]:
    print('FAIL', f)
counts = {'files': len(one & two), 'loaded_sections': sections, 'files_that_differ': len(fail)}
print(f'V7 kernels {"FAIL" if fail else "PASS"}: {counts}')
evidence.write('v7_kernels', target='none', counts=counts, failures=fail)
sys.exit(bool(fail))
