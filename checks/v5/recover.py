#!/usr/bin/env python3
"""Recover the build inputs that tt-metal does not store next to a cached kernel.

The cache keeps the generated sources but not the command line. The compile-time arguments, the NOC and the
optimisation level are still in the ELF (debug information and GCC's own option record). This writes them to
corpus/<model>.jsonl, one line per program. V5 then proves the result: GCC must rebuild every cached ELF bit for bit.

Run once by H0. Usage: recover.py <model> <kernels-dir> <out.jsonl>
"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

READELF = '/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-readelf'
PROCS = ('brisc', 'ncrisc', 'trisc0', 'trisc1', 'trisc2')
VARS = ('kernel_compile_time_args', 'noc_index', 'noc_mode', 'named_args_map')


def from_data(elf):
    """The arguments of a kernel that indexes them at run time: GCC then keeps the array in .data."""
    syms = subprocess.run([READELF, '-sW', elf], capture_output=True, text=True).stdout
    addr, size, sec = re.search(r': ([0-9a-f]+) +(\d+) OBJECT +LOCAL +DEFAULT +(\d+) _ZL24kernel_compile_time_args', syms).groups()
    secs = subprocess.run([READELF, '-SW', elf], capture_output=True, text=True).stdout
    base, off = re.search(r'\[ *' + sec + r'\] \S+ +PROGBITS +([0-9a-f]+) ([0-9a-f]+)', secs).groups()
    start = int(off, 16) + int(addr, 16) - int(base, 16)
    b = open(elf, 'rb').read()[start:start + int(size)]
    return [int.from_bytes(b[i:i + 4], 'little') for i in range(0, len(b), 4)]


def program(job):
    root, k, h, p = job
    d = f'{root}/{k}/{h}/{p}'
    elf = f'{d}/{p}.elf'
    out = subprocess.run([READELF, '-W', '--debug-dump=info', elf], capture_output=True, text=True, errors='replace').stdout
    rec = {'k': k, 'h': h, 'p': p}
    for v in VARS:
        m = re.search(r'DW_AT_name[^\n]*: ' + v + r' *\n(?:(?! <\d+><).*\n)*?.*DW_AT_const_value *: ([^\n]*)', out)
        if m:
            rec[v] = re.sub(r'^\(\w+\) ', '', m.group(1).strip())
        elif re.search(r': ' + v + r' *\n', out):
            rec[v] = None
    if rec.get('kernel_compile_time_args'):
        m = re.fullmatch(r'(\d+) byte block: ([0-9a-f ]+)', rec['kernel_compile_time_args'])
        if m:
            b = bytes(int(x, 16) for x in m.group(2).split())
            # An array of no elements is recorded as one zero byte.
            assert len(b) == int(m.group(1)) and (len(b) % 4 == 0 or b == b'\0'), job
            rec['ct'] = [] if b == b'\0' else [int.from_bytes(b[i:i + 4], 'little') for i in range(0, len(b), 4)]
        else:
            rec['ct_raw'] = rec['kernel_compile_time_args']
    if 'kernel_compile_time_args' in rec and rec['kernel_compile_time_args'] is None:
        rec['ct'] = from_data(elf)
    rec.pop('kernel_compile_time_args', None)
    obj = f'{d}/{"trisck" if p.startswith("trisc") else p + "k"}.o'
    o = subprocess.run([READELF, '-p', '.gnu.lto_.opts', obj], capture_output=True, text=True).stdout
    rec['O'] = re.search(r"'-O(\w*)'", o).group(1)
    return rec


def main():
    _, model, root, dst = sys.argv
    jobs = [(root, k, h, p) for k in sorted(os.listdir(root)) for h in sorted(os.listdir(f'{root}/{k}'))
            for p in PROCS if os.path.exists(f'{root}/{k}/{h}/{p}/{p}.elf')]
    with ThreadPoolExecutor(int(os.environ.get('JOBS', 32))) as ex:
        recs = list(ex.map(program, jobs))
    with open(dst, 'w') as f:
        for r in recs:
            f.write(json.dumps(r) + '\n')
    print(model, len(recs), 'programs;', sum('ct' in r for r in recs), 'with recovered arguments')


if __name__ == '__main__':
    main()
