#!/usr/bin/env python3
"""Say which compiler built each ELF. A leftover GCC binary makes an LLVM run look correct, so every check asks this.

  binaries.py <gcc|clang> <folder or file>...   fails if any ELF was not built by that compiler, or if there is none

An LLVM-built program may still contain Tenstorrent's libgcc, so GCC's name alone is not a fault. A GCC compile unit
holding C++ is: every kernel is C++ and libgcc is C.
"""
import os, struct, sys


def sections(path):
    b = open(path, 'rb').read()
    if b[:4] != b'\x7fELF' or b[4] != 1:
        return {}
    shoff, = struct.unpack_from('<I', b, 32)
    size, n, stri = struct.unpack_from('<HHH', b, 46)
    hdr = [struct.unpack_from('<10I', b, shoff + i * size) for i in range(n)]
    names = b[hdr[stri][4]:hdr[stri][4] + hdr[stri][5]]
    return {names[h[0]:names.index(b'\0', h[0])].decode(): b[h[4]:h[4] + h[5]] for h in hdr if h[1] != 8}


def built_by(path):
    """('gcc', version) or ('clang', version) or ('', why)."""
    s = sections(path)
    c = [x.decode(errors='replace') for x in s.get('.comment', b'').split(b'\0') if x]
    clang = [x for x in c if 'clang version' in x]
    gcc = [x for x in c if x.startswith('GCC:')]
    if clang:
        text = b''.join(s.get(n, b'') for n in ('.debug_str', '.debug_line_str', '.debug_info'))
        if b'GNU C++' in text or b'GNU GIMPLE' in text:
            return '', 'mixes clang and GCC C++ code'
        return 'clang', clang[0]
    return ('gcc', gcc[0]) if gcc else ('', 'names no compiler')


def elfs(paths):
    for p in paths:
        if os.path.isfile(p):
            yield p
        for d, _, fs in os.walk(p):
            yield from (f'{d}/{f}' for f in fs if f.endswith('.elf'))


def check(want, paths):
    seen, bad = {}, []
    for f in elfs(paths):
        who, what = built_by(f)
        seen[what] = seen.get(what, 0) + 1
        if who != want:
            bad.append((f, what))
    return seen, bad


if __name__ == '__main__':
    seen, bad = check(sys.argv[1], sys.argv[2:])
    print('; '.join(f'{n} by {w}' for w, n in seen.items()) or 'no ELF found')
    for f, w in bad[:20]:
        print(f'NOT {sys.argv[1]}: {f}: {w}')
    sys.exit(bool(bad) or not seen)
