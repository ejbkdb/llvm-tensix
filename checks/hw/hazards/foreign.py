#!/usr/bin/env python3
"""A vector instruction of the unpack thread moves the schedule of the math thread's SFPLOADMACRO on (FND-043). Does the compiler keep clear of it?

  foreign.py [--cc <clang++>] [--times 20]        on the card only: the simulator has no SFPLOADMACRO, so V4b's build for it leaves that code out

The three Tensix threads share the vector unit. A delay that waits for elapsed instructions counts down each time a thread issues an instruction to that unit
(SFPLOADMACRO.md:157). The library's ttnn.where uses such delays. Each case runs V4b's `where` --times times and compares every bit with GCC's result:
  gcc        every kernel from Tenstorrent's GCC. Must be right each time
  gcc+nop    the same, but each unpack program ends with one TTI_SFPNOP. The planted fault: must be wrong, or this check could not see anything
  gcc+ttnop  the same with one Tensix NOP, TTI_NOP, in its place. That one does not go to the vector unit, so it must be right each time
  llvm       with --cc: the unpack program from that compiler. Must be right each time
  llvm-nop   only if that program has an SFPNOP: the same file with each SFPNOP replaced by a RISC-V nop. Must be right, which shows that nothing else is wrong
What a pass proves: `where` is right with this compiler's unpack program, on a card where one SFPNOP at the end of that program makes it wrong.
What it does not prove: the same for other kernels. checks/hw/gate_compare.py refuses each unpack or pack program with a vector instruction that GCC's lacks.
"""
import argparse, os, re, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../../..')
sys.path[:0] = [f'{ROOT}/tools/trace', f'{ROOT}/checks/hw']
import compiler, evidence
WHEEL = '/opt/venv/lib/python3.10/site-packages/ttnn'
GXX = '/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++'
CALL, TABLE = 'run_kernel();', "    return {\n        'add': lambda"
WHERE = 'ttnn.where(t((rand(*s) > 0).float()), t(rand(*s)), t(rand(*s)))'


def change(path, old, new):
    with open(path) as f:
        t = f.read()
    if t.count(old) != 1:
        sys.exit(f'{path} changed: {t.count(old)} times {old!r}')
    with open(path, 'w') as f:
        f.write(t.replace(old, new))


def ttnn_ending_in(instruction, d):
    os.makedirs(d)
    for f in os.listdir(WHEEL):
        if f != 'tt_metal':
            os.symlink(f'{WHEEL}/{f}', f'{d}/{f}')
    shutil.copytree(f'{WHEEL}/tt_metal', f'{d}/tt_metal', symlinks=True)
    change(f'{d}/tt_metal/hw/firmware/src/tt-1xx/trisck.cc', CALL, f'{CALL}\n#if COMPILE_FOR_TRISC == 0\n    {instruction};\n#endif')
    return d


def counting(d, cc, replace):
    """A front of the compiler that counts the SFPNOP of each unpack program it links, and replaces them if asked to."""
    os.makedirs(d)
    for x in os.listdir(os.path.dirname(cc)):       # checks/cc looks for the compiler's other tools beside it
        if x != 'clang++':
            os.symlink(f'{os.path.dirname(cc)}/{x}', f'{d}/{x}')
    with open(f'{d}/clang++', 'w') as f:
        f.write(f'''#!/usr/bin/env bash
"{cc}" "$@" || exit
prev= out=; for a in "$@"; do [ "$prev" = -o ] && out=$a; prev=$a; done
case "$out" in */trisc0/*.elf) exec python3 "{d}/count.py" "$out" ;; esac
''')
    os.chmod(f'{d}/clang++', 0o755)
    with open(f'{d}/count.py', 'w') as f:
        f.write(f'''import subprocess, sys
p = sys.argv[1]
dis = subprocess.run(['{os.path.dirname(GXX)}/riscv-tt-elf-objdump', '-d', p], capture_output=True, text=True, check=True).stdout
n = sum(l.split()[1:2] == ['3c000002'] for l in dis.split('\\n'))
open('{d}/count', 'a').write(f'{{n}}\\n')
b = open(p, 'rb').read()
if {replace}:
    assert b.count((0x3c000002).to_bytes(4, 'little')) == n
    open(p, 'wb').write(b.replace((0x3c000002).to_bytes(4, 'little'), (0x13).to_bytes(4, 'little')))
''')
    return f'{d}/clang++'


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--cc')
ap.add_argument('--times', type=int, default=20)
a = ap.parse_args()
if a.cc:
    compiler.adopt(a.cc)
evidence.start('hazards_foreign', target='card')
W, fail, right = tempfile.mkdtemp(prefix='foreign-', dir='/tmp'), [], {}
# V4b as it is, with `where` many times in its table of programs
os.makedirs(f'{W}/checks')
for x in ('checks/cc', 'checks/lib', 'tools'):
    os.symlink(f'{ROOT}/{x}', f'{W}/{x}')
shutil.copytree(f'{ROOT}/checks/v4', f'{W}/checks/v4')
change(f'{W}/checks/v4/programs.py', TABLE, TABLE.replace('return {', f"return {{\n        **{{f'where{{i}}': lambda: {WHERE} for i in range({a.times})}},"))
ONLY = ','.join(f'where{i}' for i in range(a.times))


def case(name, cc, want, *args):
    # A wrong result is expected in some cases, so these parts write no record of their own
    r = subprocess.run([f'{W}/checks/v4/metal.py', '--card', '--only', ONLY, '--cc', cc, *args], capture_output=True, text=True, env=dict(os.environ, EVIDENCE='off'))
    end = re.search(r'^V4b \w+: (\d+) of (\d+) programs equal', r.stdout, re.M)
    if not end or int(end[2]) != a.times or 'only one side' in r.stdout:
        fail.append(f'{name}: no result: {(r.stdout + r.stderr)[-500:]}')
        return
    right[name] = int(end[1])
    print(f'{name}: {end[1]} of {end[2]} right', flush=True)
    if want == 'right' and right[name] != a.times or want == 'wrong' and right[name] > a.times // 2:
        fail.append(f'{name}: {end[1]} of {end[2]} right, should be {want}')


case('gcc', GXX, 'right', '--procs', 'trisc0')
case('gcc+nop', GXX, 'wrong', '--tree', ttnn_ending_in('TTI_SFPNOP', f'{W}/ttnn'))
case('gcc+ttnop', GXX, 'right', '--tree', ttnn_ending_in('TTI_NOP', f'{W}/ttnn-ttnop'))
nops = None
if a.cc:
    case('llvm', counting(f'{W}/count', a.cc, False), 'right', '--procs', 'trisc0')
    if not os.path.exists(f'{W}/count/count'):
        sys.exit('\n'.join(['FAIL ' + x for x in fail] + ['no unpack program was linked']))
    with open(f'{W}/count/count') as f:
        nops = max(map(int, f))
    print(f'llvm: {nops} SFPNOP in the unpack program')
    if nops:
        fail.append(f'llvm: the unpack program has {nops} SFPNOP')
        case('llvm-nop', counting(f'{W}/replace', a.cc, True), 'right', '--procs', 'trisc0')
shutil.rmtree(W, ignore_errors=True)
for f in fail:
    print('FAIL', f)
print(f'Foreign vector instruction {"FAIL" if fail else "PASS"}: right of {a.times}: {right}, card')
evidence.write('hazards_foreign', target='card', counts=dict({f'right_{k}': v for k, v in right.items()}, runs_each=a.times, **({} if nops is None else {'sfpnop_in_llvms_unpack_program': nops})),
               failures=fail, ids=[], compilers={'test': (a.cc, None)} if a.cc else None)
sys.exit(bool(fail))
