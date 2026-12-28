#!/usr/bin/env python3
"""V2 must fail when it should. Each case runs V2 with GCC plus one planted fault (bad/g++) and wants the right part to fail, in the right
test, with the right words. A check that fails for another reason does not count.

  test.py [--sensitivity]

--sensitivity plants a wrong operand in every function of every test at once, and says in how many of them the lanes show it.
"""
import os, re, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.environ['OUT']
t0 = time.time()
# name, fault, test it hits, mode, parts, tests to run, what V2 must say, what it must not say
CASES = [
    ('no fault', 'none', 'sfpi/if-smag-bh', 'both', 'accept,counts,lanes', ['sfpi/if-smag-bh', 'sfpi/vif-chain-53164-bh-01', 'rv/divp2-bh', 'tensix/dce'],
     r'^V2 PASS', r'FAIL'),
    ('an operand is changed', 'operand', 'sfpi/if-smag-bh', 'llvm', 'accept,counts,lanes', ['sfpi/if-smag-bh', 'tensix/dce'],
     r'^FAIL lanes: .*\n +sfpi/if-smag-bh: .*lanes differ', r'^FAIL (accept|counts|reference)'),
    # Last in a large group: programs of a group follow each other on one core, and an earlier one must not hide what a later one does.
    ('an operand is changed in the last of many tests', 'operand', 'sfpi/vint-bh', 'llvm', 'accept,lanes', ['sfpi/*'],
     r'^FAIL lanes: .*in 1 tests.*\n +sfpi/vint-bh: .*lanes differ', r'^FAIL (accept|reference)'),
    ('an operand is changed, exact text', 'operand', 'sfpi/if-smag-bh', 'gcc', '', ['sfpi/if-smag-bh', 'tensix/dce'],
     r'^FAIL as GCC meant it: 1 in 1 tests.*\n +sfpi/if-smag-bh: FAIL: .*check-function-bodies', r'dce: '),
    ('a constant is changed in scalar code', 'scalar', 'rv/div-25192-bh', 'llvm', 'accept,counts,lanes', ['rv/div-25192-bh', 'tensix/dce'],
     r'^FAIL lanes: .*\n +rv/div-25192-bh: .*lanes differ', r'^FAIL (accept|counts|reference)'),
    ('a test is wrongly accepted', 'accept', 'tensix/ttinsn-bh-bad', 'llvm', 'accept', ['tensix/*'],
     r'^FAIL accept: 1 in 1 tests.*\n +tensix/ttinsn-bh-bad: wrongly accepted', r'^FAIL (counts|lanes|reference)'),
    ('a test is wrongly accepted, exact text', 'accept', 'tensix/ttinsn-bh-bad', 'gcc', '', ['tensix/ttinsn*'],
     r'^FAIL as GCC meant it: 1 in 1 tests.*\n +tensix/ttinsn-bh-bad: FAIL: .*test for errors', r'^V2 PASS'),
    ('a test is wrongly rejected', 'reject', 'sfpi/if-smag-bh', 'llvm', 'accept', ['sfpi/*'],
     r'^FAIL accept: 1 in 1 tests.*\n +sfpi/if-smag-bh: wrongly rejected', r'^FAIL (counts|lanes|reference)'),
    ('a test is wrongly rejected, exact text', 'reject', 'sfpi/if-smag-bh', 'gcc', '', ['sfpi/if*'],
     r'^FAIL as GCC meant it: .*\n +sfpi/if-smag-bh: ', r'^V2 PASS'),
    ('an instruction is added', 'extra', 'sfpi/if-smag-bh', 'llvm', 'accept,counts,lanes', ['sfpi/if-smag-bh', 'tensix/dce'],
     r'^FAIL counts: 1 in 1 tests.*\n +sfpi/if-smag-bh: .*: sfpnop: GCC 0, under test 1', r'^FAIL (accept|lanes|reference)'),
    ('an instruction is added, exact text', 'extra', 'sfpi/if-smag-bh', 'gcc', '', ['sfpi/if-smag-bh'],
     r'^FAIL as GCC meant it: 1 in 1 tests', r'^V2 PASS'),
    ('lanes stay off at the end', 'mask', 'sfpi/if-smag-bh', 'llvm', 'accept,lanes', ['sfpi/if-smag-bh'],
     r'^FAIL lanes: .*\n +sfpi/if-smag-bh: .*lanes differ', r'^FAIL (accept|reference)'),
    ('a register is not kept', 'saved', 'sfpi/if-smag-bh', 'llvm', 'accept,counts,lanes', ['sfpi/if-smag-bh'],
     r'^FAIL lanes: .*\n +sfpi/if-smag-bh: .*dst_reg\[51\]', r'^FAIL (accept|counts|reference)'),
    ('the compiler crashes on a test it must reject', 'crash', 'sfpi/vif-chain-53164-bh-01', 'llvm', 'accept', ['sfpi/vif*'],
     r'^FAIL accept: 1 in 1 tests.*\n +sfpi/vif-chain-53164-bh-01: the compiler crashed', r'^FAIL reference'),
    ('the wrong line is blamed', 'line', 'tensix/read-write-uninit', 'llvm', 'accept', ['tensix/*'],
     r'^FAIL accept: 1 in 1 tests.*\n +tensix/read-write-uninit: rejected, but with errors on lines', r'^FAIL reference'),
    # --ir leaves errors that have not come to the run without it (the case 'a test is wrongly accepted'), and nothing else.
    ('an error that comes behind LLVM IR', 'accept', 'tensix/ttinsn-bh-bad', 'llvm', 'accept --ir', ['tensix/ttinsn*'], r'^V2 PASS', r'FAIL'),
    ('the wrong line is blamed, to LLVM IR', 'line', 'tensix/read-write-uninit', 'llvm', 'accept --ir', ['tensix/read*'],
     r'^FAIL accept: 1 in 1 tests.*\n +tensix/read-write-uninit: rejected, but with errors on lines', r'^V2 PASS'),
    ('a test is wrongly rejected, to LLVM IR', 'reject', 'sfpi/if-smag-bh', 'llvm', 'accept --ir', ['sfpi/if*'],
     r'^FAIL accept: 1 in 1 tests.*\n +sfpi/if-smag-bh: wrongly rejected', r'^V2 PASS'),
    ('the compiler crashes on a test it must reject, to LLVM IR', 'crash', 'sfpi/vif-chain-53164-bh-01', 'llvm', 'accept --ir', ['sfpi/vif*'],
     r'^FAIL accept: 1 in 1 tests.*\n +sfpi/vif-chain-53164-bh-01: the compiler crashed', r'^V2 PASS'),
    ('GCC code from a compiler that says it is clang', 'disguise', '*', 'llvm', 'accept,counts', ['tensix/dce'],
     r'built by the wrong compiler', r'^V2 PASS'),
]


# GCC's listed fault (ADR-012): GCC as it is must fail against the spec, and GCC with the fault repaired must pass.
CASES += [
    ('another configuration register is written', 'config', 'tensix/writeconfig-58308-bh', 'llvm', 'accept,counts', ['tensix/writeconfig*'],
     r'^FAIL counts: 2 in 1 tests.*\n +tensix/writeconfig-58308-bh: _Z3foov: sfpconfig->0: GCC 1, under test 0', r'^V2 PASS'),
    ('a listed fault of GCC is copied', 'none', 'tensix/writeconfig-58308-bh', 'llvm', 'accept,counts,lanes --gcc-faults correct', ['tensix/writeconfig*'],
     r'^FAIL counts: 2 in 1 tests.*\n +tensix/writeconfig-58308-bh: _Z3foov: sfpconfig->0: spec 0, under test 1', r'^V2 PASS'),
    ('a listed fault of GCC is repaired', 'config', 'tensix/writeconfig-58308-bh', 'llvm', 'accept,counts --gcc-faults correct', ['tensix/writeconfig*'],
     r'^V2 PASS', r'FAIL'),
    # The same for lanes (FND-035). The simulator lacks GCC's instruction, so the copy cannot run there. On the card it gives other lanes.
    ('a listed wrong result of GCC is copied', 'none', 'tensix/setexpmansgn-bh', 'llvm', 'accept,lanes --gcc-faults correct', ['tensix/setexpmansgn-bh'],
     r'^FAIL lanes: 2 in 1 tests.*\n +tensix/setexpmansgn-bh: _ZN6setman5set_iEv: .*GCC: ok; under test: .*tensix_sfpsetman', r'^V2 PASS'),
    # Not a fault: what ran before a program must not change the random numbers it gets. Without the seed in lanes.py this case fails.
    ('earlier programs take more random numbers', 'draw', 'sfpi/rand-14597-bh', 'llvm', 'accept,lanes', ['sfpi/rand-14597-bh'],
     r'^V2 PASS', r'FAIL'),
]


def v2(fault, hit, *args):
    out = tempfile.mkdtemp(prefix='v2-fault-', dir=OUT)      # failures of planted faults are not kept
    r = subprocess.run([sys.executable, f'{HERE}/run.py', '--cc', f'{HERE}/bad/g++', '--jobs', '8', *args], capture_output=True, text=True,
                       errors='replace', env=dict(os.environ, FAULT=fault, FAULT_IN=hit, OUT=out, EVIDENCE='off'))
    text = open(f'{out}/v2-failures.txt').read() if os.path.exists(f'{out}/v2-failures.txt') else ''
    shutil.rmtree(out, ignore_errors=True)
    return r.returncode, r.stdout + r.stderr, text


def case(c):
    name, fault, hit, mode, part, tests, want, never = c
    code, log, _ = v2(fault, hit, '--mode', mode, *(['--part', *part.split()] if part else []), '--tests', *tests)
    ok = (code == 0) == (want == r'^V2 PASS') and re.search(want, log, re.M) and not re.search(never, log, re.M)
    m = re.search(want, log, re.M)
    return name, ok, (m[0].split('\n')[-1].strip()[:170] if ok else log[-1500:])


# lanes.mantissa: GCC's text, and what must become of it. None: the function does not have the fault, and V2 then says that its list is out of date.
REPAIR = [('\tSFPSETMAN\tL0, L0, 4, 1\n\tret\n', '\tSFPLOADI\tL7, 4, 2\n\tSFPSETMAN\tL7, L0, 0, 0\n\tSFPMOV\tL0, L7, 0\n\tret\n'),
          ('\tSFPSETMAN\tL6, L7, 4095, 1\t# x\n', '\tSFPLOADI\tL5, 4095, 2\n\tSFPSETMAN\tL5, L7, 0, 0\n\tSFPMOV\tL6, L5, 0\n'),
          ('\tSFPSETMAN\tL0, L0, 0, 1\n', None),           # 0 is right
          ('\tSFPSETMAN\tL1, L0, 0, 0\n', None),           # by a register: right
          ('\tSFPSETMAN\tL0, L0, 4, 1\n' + ''.join(f'\tSFPABS\tL{i}, L0, 0\n' for i in range(8)), None)]      # no register is free


RELOAD = [('\tSFPSTORE\tL0, 4, 3, 7\n\tret\n', '\tSFPSTORE\tL0, 4, 3, 7\n\tSFPLOAD\tL0, 4, 3, 7\n\tret\n'),
          ('\tcall\ta\n\tSFPSTORE\tL2, 6, 3, 7\t# x\n\tcall\tb\n\tSFPNOP\n', '\tcall\ta\n\tSFPSTORE\tL2, 6, 3, 7\t# x\n\tSFPLOAD\tL2, 6, 3, 7\n\tcall\tb\n\tSFPLOAD\tL2, 6, 3, 7\n\tSFPNOP\n'),
          ('\tSFPSTORE\tL0, 4, 4, 7\n\tret\n', None),          # U32: an exact copy
          ('\tSFPSTORE\tL0, 4, 3, 7\n\tSFPLOAD\tL0, 4, 0, 7\n', None),          # it loads
          ('\tSFPSTORE\tL0, 4, 3, 7\n\tSFPSTORE\tL0, 6, 3, 7\n', None)]          # which of them is meant


if '--sensitivity' in sys.argv:
    os.environ['FAULT_LOG'] = f'{OUT}/v2-changed.txt'
    open(os.environ['FAULT_LOG'], 'w').close()
    code, log, text = v2('operand', '*', '--mode', 'llvm', '--part', 'accept,lanes', '--list')
    changed = {' '.join(l.split()[:2]): l.strip() for l in open(os.environ['FAULT_LOG'])}
    not_run = {' '.join(l.split()[:2]) for l in re.findall(r'^ {6}(\S+: \S+)', log[:log.index('V2: leave nothing')], re.M)}
    not_run = {x if x.endswith(':') else x + ':' for x in not_run}
    shown = {' '.join(l.split()[1:3]) for l in text.splitlines() if l.startswith('lanes: ')}
    ran = set(changed) - not_run
    print(f'V2: one wrong operand in each of {len(ran)} functions that run: the lanes show it in {len(ran & shown)}')
    print(*[f'  not shown: {changed[x]}' for x in sorted(ran - shown)], sep='\n')
    sys.exit(not ran & shown)
import lanes
bad = sum(lanes.mantissa(x) != want for x, want in REPAIR)
print(f'{"passes" if not bad else "FAILS"}: the repair of FND-035: {len(REPAIR)} texts, {bad} wrong')
more = sum(lanes.reload(x) != want for x, want in RELOAD)
print(f'{"passes" if not more else "FAILS"}: the repair of FND-041 and FND-055: {len(RELOAD)} texts, {more} wrong')
bad += more
GOOD = [c[0] for c in CASES if c[6] == r'^V2 PASS']
with ThreadPoolExecutor(4) as ex:
    for name, ok, what in ex.map(case, CASES):
        bad += not ok
        print(f'{"found" if ok else "NOT FOUND"}: {name}: {what}' if name not in GOOD else f'{"passes" if ok else "FAILS"}: {name}: {what}')
print(f'V2 test {"FAIL" if bad else "PASS"}: {len(CASES) - len(GOOD)} faults, {bad} cases wrong, {time.time() - t0:.0f} s')
sys.exit(bool(bad))
