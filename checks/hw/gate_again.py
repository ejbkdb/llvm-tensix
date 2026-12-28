#!/usr/bin/env python3
"""Judges the programs of an earlier V4a, V4b or V6 run once more with the checker of today, without the card.

  gate_again.py <gate folder> <new folder>       in our container. The new folder has the same programs, for gate_compare.py

gate.sh keeps each program. For V4a the tree that llk.py made has to be there still. It is left in OUT/v4-llk-* if a test failed.
The sources that V4b's and V6's debug information names stood in a temporary tree, /tmp/v4b-*/test/root or /tmp/v6-*/test, of links to the installed ttnn. This makes
the links again, so that the checker sees who wrote an instruction. A program that gate.sh did not keep had no finding of any kind (before 2026-12-28, 02:27Z) and has none here.
V6 needs recursive_tbd's sources at /tbd too, which dev.sh does not mount:
  docker run --rm --init --network none --cpus 8 --memory 6g --memory-swap 6g --oom-score-adj 800 --user "$(id -u):$(id -g)" -v "$PWD:$PWD:ro" -v "$OUT:$OUT" \
    -v "$HOME/projects/tenstorrent/recursive_tbd/tt:/tbd:ro" -w "$PWD" tt-llvm-dev:latest checks/hw/gate_again.py <gate folder> <new folder>
JOBS (8) programs at a time. A program without a verdict is written as "error 0", as gate.sh does it, and counted.
"""
import json, os, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
WHEEL = '/opt/venv/lib/python3.10/site-packages/ttnn'
old, new = sys.argv[1:]
os.makedirs(f'{new}/found')
lines = [l.rstrip('\n').split('\t') for l in open(f'{old}/log')]
kept = {}
for certain, possible, digest, path in lines:
    if not os.path.exists(f'{old}/found/{digest}.elf'):
        if (certain, possible) != ('0', '0'):
            sys.exit(f'{path} had findings and was not kept')
        kept[digest] = '0', '0'
        with open(f'{new}/found/{digest}.json', 'w') as b:
            json.dump(dict(found=[], words=[], vector=[], macro=False), b)


def judge(digest):
    elf = f'{old}/found/{digest}.elf'
    with open(elf, 'rb') as b:
        roots = set(re.findall(rb'/tmp/v4b-\w+/test/root|/tmp/v6-\w+/test(?=/tt_metal)', b.read()))
    for r in map(bytes.decode, roots):
        os.makedirs(os.path.dirname(r), exist_ok=True)
        try:
            os.symlink(WHEEL, r)
        except FileExistsError:
            pass
    shutil.copy(elf, f'{new}/found/{digest}.elf')
    return tuple(subprocess.run([f'{HERE}/gate_read.py', elf, f'{new}/found/{digest}'], capture_output=True, text=True, check=True).stdout.split())


todo = list(dict.fromkeys(d for _, _, d, _ in lines if d not in kept))
with ThreadPoolExecutor(int(os.environ.get('JOBS', 8))) as ex:
    result = dict(zip(todo, ex.map(judge, todo))) | kept
with open(f'{new}/log', 'w') as log:
    for _, _, digest, path in lines:
        print(*result[digest], digest, path, sep='\t', file=log)
print(f'{len(todo)} programs judged again, {sum(result[d][0] == "error" for d in todo)} of them without a verdict, {len(kept)} without findings taken over, {len(lines)} lines')
