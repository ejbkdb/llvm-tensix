"""What asmcmp.py, distest.py and inline.py share: Tenstorrent's tools, LLVM's tools, and what the bytes of an object are.

An object is judged by its linked image, not by its relocations: two assemblers may leave different work to the linker for the same program.
Both objects are linked by Tenstorrent's linker, at the same place and with the same address for every symbol that is not defined.
It does not say what is right. That is always what Tenstorrent's tool does.
"""
import argparse, os, struct, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append('/opt/llk-venv/lib/python3.10/site-packages')
sys.path.insert(0, f'{HERE}/../../tools/trace')
import evidence

SFPI = '/opt/tenstorrent/sfpi'
T = SFPI + '/compiler/bin/riscv-tt-elf-'
JOBS = int(os.environ.get('JOBS', 32))


def options(doc):
    ap = argparse.ArgumentParser(description=doc, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--cc', default=os.environ.get('LLVM_BUILD', '/none') + '/bin/clang++')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--all', action='store_true')
    return ap


def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, errors='replace', **kw)


def llvm(cc, cpu, *args):
    return [cc, '--target=riscv32-unknown-elf', f'-mcpu={cpu}', *args]


def compilers(cc, tmp):
    """For the evidence file: each compiler, and the name it writes into an object. An assembled object names none."""
    out = {}
    for role, exe, cmd in (('reference', T + 'g++', [T + 'g++', '-mcpu=tt-bh-tensix']), ('test', cc, llvm(cc, 'tt-bh-tensix'))):
        r = sh([*cmd, '-x', 'c++', '-c', '-o', f'{tmp}/who-{role}.o', '-'], input='int x;')
        if r.returncode:
            sys.exit(f'FAIL: {role}: the compiler does not build one variable: {r.stderr[-500:]}')
        out[role] = exe, evidence._built_by(f'{tmp}/who-{role}.o')
    return out


def errors(stderr):
    return [l.split('rror: ', 1)[1] for l in stderr.splitlines() if 'rror: ' in l] or stderr.splitlines()[-3:]


def undefined(obj):
    return sorted({l.split()[-1] for l in sh([T + 'nm', '-u', obj]).stdout.splitlines() if l.strip()})


def image(obj, symbols):
    """{section: (address, size, bytes)} of everything that is loaded, after linking. A string says why it cannot be linked."""
    # The addresses are arbitrary but close, so that short relocations reach them, and not all multiples of the same power of two.
    at = [f'--defsym={s}={0x20000 + 0x140 * i + 4 * (i % 5):#x}' for i, s in enumerate(symbols)]
    r = sh([T + 'ld', '--no-relax', *at, '-e', '0', '-o', obj + '.elf', obj])
    if r.returncode:
        return ' '.join(r.stderr.split())[:300]
    with open(obj + '.elf', 'rb') as f:
        b = f.read()
    os.remove(obj + '.elf')
    off, = struct.unpack_from('<I', b, 32)
    size, n, names = struct.unpack_from('<HHH', b, 46)
    s = [struct.unpack_from('<10I', b, off + i * size) for i in range(n)]
    out = {}
    for name, kind, flags, addr, at, length, *_ in s:
        if flags & 2 and kind != 7:                             # loaded, and not a note
            name = b[s[names][4] + name:].split(b'\0', 1)[0].decode()
            out[name] = addr, length, None if kind == 8 else b[at:at + length]
    return out


def differences(x, y):
    """One line for each section that is not the same in two images."""
    if isinstance(x, str) or isinstance(y, str):
        return [] if x == y else [f'linking: Tenstorrent {x if isinstance(x, str) else "ok"}, under test {y if isinstance(y, str) else "ok"}']
    out = []
    for s in sorted(set(x) | set(y)):
        if x.get(s) == y.get(s):
            continue
        if s not in x or s not in y:
            out.append(f'{s}: only {"Tenstorrent" if s in x else "the assembler under test"} makes it')
            continue
        (p, n, v), (q, m, w) = x[s], y[s]
        k = next((k for k in range(0, max(n, m), 4) if (v or b'')[k:k + 4] != (w or b'')[k:k + 4]), 0)
        out.append(f'{s}: Tenstorrent {n} bytes at {p:#x}, under test {m} at {q:#x}; first difference at {p + k:#x}: '
                   f'{(v or b"")[k:k + 4][::-1].hex()}, under test {(w or b"")[k:k + 4][::-1].hex()}')
    return out


def bytes_in(x):
    return 0 if isinstance(x, str) else sum(len(b or b'') for _, _, b in x.values())
