#!/usr/bin/env python3
"""The objdump wrapper of checks/cc judges tt-lab's banned instructions as SFPI's objdump does, and finds a planted one.

  objdump.py --cc <clang++>

tt-lab refuses firmware whose disassembly has fdiv, fsqrt or fcvt.w.s with rounding to zero. This check builds all its firmware
with GCC and asks both tools. Both must accept every program. Then it assembles one program for each banned instruction, with a
Tensix word in front, and both must refuse it. A program without a banned instruction must pass, and a file that is no program
must give an error on stderr, because tt-lab's step sees neither the exit code nor an empty output.

What it does not prove: that SFPI's objdump reads all of a program right. It does not, which is why the wrapper exists.
"""
import argparse, glob, os, re, subprocess, sys, tempfile
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--cc', required=True)
a = ap.parse_args()
SFPI = '/ref/models/ttlab/sfpi'
GXX = f'{SFPI}/compiler/bin/riscv-tt-elf-g++'
W = tempfile.mkdtemp(prefix='objdump-')
BANNED = re.compile(r'fdiv|fsqrt|fcvt\.w\.s.*rtz')      # the pattern of tt-lab's rules
if BANNED.pattern.replace('\\', '\\\\') not in open('/ref/models/ttlab/source/rules.py').read():
    sys.exit('objdump FAIL: tt-lab searches for another pattern now')
subprocess.run(['checks/cc/setup', f'{W}/tc', SFPI, a.cc, 'test'], check=True)
subprocess.run(['checks/v5/run.py', '--cc', GXX, '--quick', '--sets', 'ttlab', '--keep', f'{W}/k'], check=True,
               stdout=subprocess.DEVNULL, env={**os.environ, 'EVIDENCE': 'off'})
TOOLS = {'SFPI': f'{SFPI}/compiler/bin/riscv-tt-elf-objdump', 'wrapper': f'{W}/tc/compiler/bin/riscv-tt-elf-objdump'}
bad, done = [], 0


def judge(elf, want):
    global done
    for tool, path in TOOLS.items():
        r = subprocess.run([path, '-d', elf], capture_output=True, text=True)
        got = 'error' if r.returncode or r.stderr else 'banned' if BANNED.search(r.stdout) else 'passes'
        done += 1
        if got != want:
            bad.append(f'{tool}: {os.path.basename(elf)}: {got}, expected {want} {r.stderr[:200]}')


programs = sorted(glob.glob(f'{W}/k/ttlab/*.elf'))
for elf in programs:
    judge(elf, 'passes')
PLANTED = {'none': 'fmul.s fa0, fa0, fa1', 'fdiv': 'fdiv.s fa0, fa0, fa1', 'fsqrt': 'fsqrt.s fa0, fa0', 'rtz': 'fcvt.w.s a0, fa0, rtz'}
for name, op in PLANTED.items():
    # Three nops: SFPI's objdump reads up to 8 bytes too many after the Tensix word.
    open(f'{W}/{name}.s', 'w').write(f'.globl _start\n_start:\n.ttinsn 0x02000000\nnop\nnop\nnop\n{op}\nret\n')
    subprocess.run([GXX, '-mcpu=tt-bh', '-march=rv32imf_zicsr', '-mabi=ilp32f', '-nostdlib', f'{W}/{name}.s', '-o', f'{W}/{name}.elf'],
                   check=True)
    judge(f'{W}/{name}.elf', 'passes' if name == 'none' else 'banned')
open(f'{W}/broken.elf', 'w').write('no program')
judge(f'{W}/broken.elf', 'error')
for b in bad:
    print('FAIL', b)
ok = not bad and len(programs) == 17
print(f'objdump {"PASS" if ok else "FAIL"}: {len(programs)} programs built by GCC and {len(PLANTED) + 1} written ones, {done} verdicts, {len(bad)} wrong')
sys.exit(not ok)
