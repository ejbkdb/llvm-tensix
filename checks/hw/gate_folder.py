#!/usr/bin/env python3
"""Reads finished programs for the gate, when they are not linked behind gate.sh: the firmware of the user's engine.

  gate_folder.py <new gate folder> <elf>...        in our container. Then gate_compare.py [--table] <this folder> <the same of GCC's build>

Debug information says who chose an instruction, so build with -g. Without it every vector instruction counts as the compiler's, which refuses more and not less.
"""
import concurrent.futures, hashlib, os, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
d, files = sys.argv[1], sys.argv[2:]
os.makedirs(f'{d}/found')


def one(path):
    with open(path, 'rb') as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    shutil.copy(path, f'{d}/found/{digest}.elf')
    r = subprocess.run([f'{HERE}/gate_read.py', path, f'{d}/found/{digest}'], capture_output=True, text=True)
    certain, possible = r.stdout.split() if r.returncode == 0 else ('error', '0')
    return certain, possible, digest, os.path.abspath(path)


with concurrent.futures.ThreadPoolExecutor(int(os.environ.get('CPUS', 4))) as ex, open(f'{d}/log', 'w') as log:
    for row in ex.map(one, files):
        print(*row, sep='\t', file=log)
        print(row[0], 'certain,', row[1], 'possible:', os.path.basename(row[3]))
