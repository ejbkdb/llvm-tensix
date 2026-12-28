#!/usr/bin/env python3
"""-g changes no byte that is loaded.

  debug.py --cc <clang++> [--quick|--full] [--sets inkling,qwen,recursive_tbd,ttlab]

Builds the kernels of V5 twice, with -g0 and with -g, and compares entry, addresses, rights and bytes of all loaded segments. Each program that differs is named.
It also fails if the two builds do not have the same programs, or if a program built with -g has no line table: then nothing was compared.

What a pass proves: debug information changed nothing in these programs, so a line table made with -g is true for the code that is built without it.
What it does not prove: that -g never changes code. LLVM's tests tensix/vector/debug-value.ll, debug-value.mir and LoopStrengthReduce/RISCV/debug-value-same-code.ll
hold the causes that were found. It says nothing about what the debugger shows.
Control: LLVM d475164af fails here. --quick names brisc_qwen38_batch_mtp and brisc_qwen38_batch_mtp_vc of tt-lab, --full also a glue_step of Inkling.
"""
import argparse, glob, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, f'{HERE}/../B6')
from lines import loaded

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--cc', required=True)
size = ap.add_mutually_exclusive_group()
size.add_argument('--quick', dest='size', action='store_const', const='--quick', default='--quick')
size.add_argument('--full', dest='size', action='store_const', const='--full')
ap.add_argument('--sets', default='inkling,qwen,recursive_tbd,ttlab')
a = ap.parse_args()


def build(level, folder):
    env = {**os.environ, 'CC_LAST_ARGS': f'{os.environ.get("CC_LAST_ARGS", "")} -{level}'.strip(), 'EVIDENCE': 'off'}
    r = subprocess.run([sys.executable, f'{HERE}/../v5/run.py', '--cc', a.cc, a.size, '--sets', a.sets, '--keep', folder], env=env, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f'V5 fails with -{level}:\n{r.stdout[-3000:]}{r.stderr[-3000:]}')
    return {os.path.relpath(p, folder): p for p in glob.glob(f'{folder}/**/*.elf', recursive=True)}


def lines(path):
    return b'.debug_line\0' in open(path, 'rb').read()


with tempfile.TemporaryDirectory() as t:
    plain, debug = build('g0', f'{t}/g0'), build('g', f'{t}/g')
    fail = []
    if not plain or plain.keys() != debug.keys():
        fail.append(f'{len(plain)} programs without -g, {len(debug)} with it: not the same ones')
    for name in sorted(plain.keys() & debug.keys()):
        if not lines(debug[name]):
            fail.append(f'{name}: built with -g, but it has no line table')
        one, two = loaded(plain[name]), loaded(debug[name])
        if one != two:
            fail.append(f'{name}: other code with -g, {sum(len(s[4]) for s in one[1])} bytes without and {sum(len(s[4]) for s in two[1])} with')
    with_lines = sum(map(lines, plain.values()))
print(*fail, sep='\n')
print(f'{len(plain)} programs, {len(fail)} failures; {with_lines} have a line table without -g')
print('FAIL' if fail else 'PASS')
sys.exit(bool(fail))
