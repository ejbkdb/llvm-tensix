#!/usr/bin/env python3
"""The gate before a program built by LLVM goes on the card: does it miss a wait? LLVM inserts none until B6 is in.

  waits.py <programs folder> --cc <clang> [--opt -O2] [--test-args '...']      a few seconds, no card

Builds the programs exactly as `checks/v3/run.py --card` with the same options does, by a copy of that script that ends before it would run anything.
Every object is built twice and must come out with the same bytes, so what is judged here is what V3 will run. S1's checker (checks/hazards/check.py)
then lists the missing waits, the possible ones included, for the compiler under test and beside it for GCC.
It passes if no object of the compiler under test has a finding. Run V3 on the card only then, with the same options.
What a pass proves: nothing beyond what check.py proves. Not covered: the step from V3's driver into the program and back.
"""
import argparse, glob, hashlib, os, re, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../..')
sys.path[:0] = [HERE, f'{ROOT}/tools/trace']
import compiler, evidence, results

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('programs'); ap.add_argument('--cc', required=True); ap.add_argument('--opt', default='-O2'); ap.add_argument('--test-args', default='')
a = ap.parse_args()
compiler.adopt(a.cc)
evidence.start('hw_waits', target='none')
W = tempfile.mkdtemp(prefix='waits-', dir=os.environ['OUT'])
STOP = f'''for s in ('ref', 'test'):
    for n in names:
        if n in status[s]:
            sys.exit(f'{{s}} {{n}}: {{status[s][n]}}')
        shutil.copy(f'{{W}}/{{s}}/{{n}}.raw.o', os.environ['KEEP'] + f'/{{n}}.{{s}}.o')
sys.exit(0)
'''
v3 = results.mirror(W, {}, runner={'    cardstate.refuse_if_held()\n': '    pass     # nothing runs\n', 'tb = time.time()\n': STOP})
sums = []
for i in (0, 1):
    keep = f'{W}/{i}'
    os.mkdir(keep)
    r = subprocess.run([sys.executable, v3, a.programs, '--cc', a.cc, f'--opt={a.opt}', f'--test-args={a.test_args}', '--card'], capture_output=True, text=True,
                       env=dict(os.environ, KEEP=keep, EVIDENCE='off'))
    if r.returncode:
        sys.exit(f'FAIL: does not build: {(r.stdout + r.stderr)[-1500:]}')
    sums.append({os.path.basename(p): hashlib.sha256(open(p, 'rb').read()).hexdigest() for p in glob.glob(f'{keep}/*.o')})
fail = [] if sums[0] == sums[1] and sums[0] else ['two builds differ, or nothing was built']
for n in sorted(sums[0]):
    r = subprocess.run([sys.executable, f'{ROOT}/checks/hazards/check.py', f'{W}/0/{n}'], capture_output=True, text=True)
    found = [l.strip() for l in r.stdout.splitlines() if re.match(r'\s*HAZ-', l)]
    if r.returncode not in (0, 1) or bool(found) != bool(r.returncode):
        fail.append(f'{n}: the checker ended with {r.returncode}: {(r.stdout + r.stderr)[-300:]}')
    print(f'{n}, sha256 {sums[0][n][:16]}: {len(found)} missing waits' + ''.join(f'\n    {x}' for x in found))
    print(''.join(f'    {l}\n' for l in r.stdout.splitlines() if l.strip().startswith('limit')), end='')
    if n.endswith('.test.o'):
        fail += [f'{n}: {x}' for x in found]
print(f'Waits {"FAIL: do not run these on the card" if fail else "PASS"}: {len(sums[0]) // 2} programs, {a.cc}')
evidence.write('hw_waits', target='none', counts={'programs': len(sums[0]) // 2}, failures=fail, ids=[], notes='objects under test: ' + ', '.join(f'{n} {h}' for n, h in sorted(sums[0].items()) if '.test.' in n),
               compilers={'reference': ('/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++', glob.glob(f'{W}/0/*.ref.o')), 'test': (a.cc, glob.glob(f'{W}/0/*.test.o'))})
shutil.rmtree(W)
sys.exit(bool(fail))
