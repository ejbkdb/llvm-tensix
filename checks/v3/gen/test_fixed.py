#!/usr/bin/env python3
"""Shows that random programs find a compiler that changes a register before an instruction with fixed registers has read it.

  test_fixed.py --cc <clang++ of LLVM c7fa02af7> [--count 500] [--seed 1]

LLVM c7fa02af7 has that fault in lookups: `y = x + c; z = lut(x)` looks up the changed value (found by B4, 1 program of 6,000 at that time).
run.py runs with this compiler three times: C++ without conditions, C++ with conditions, and LLVM IR. Each run must give wrong results. The test names the
programs with a wrong lane, and says for how many of them a changed value stands just before a lookup. Without the fault run.py would pass, so
with a repaired compiler this test fails. It is a check of the generator, not of a compiler. It is no step of checks/T1/run.sh, because it needs that
old compiler. The evidence names it.
"""
import argparse, os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, HERE + '/../../../tools/trace']
import cover, evidence, gen


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--cc', required=True)
    ap.add_argument('--count', type=int, default=500)
    ap.add_argument('--seed', type=int, default=1)
    a = ap.parse_args()
    evidence.start('v3.fixed_registers', target='simulator')
    bad, counts, failures = 0, {'programs of each kind': a.count}, []
    for what, args in (('C++', []), ('C++ with conditions', ['--conditions', '6']), ('LLVM IR', ['--ir'])):
        r = subprocess.run([f'{HERE}/run.py', '--cc', a.cc, '--count', str(a.count), '--seed', str(a.seed), '--shrink', '0', *args], capture_output=True,
                           text=True, env={**os.environ, 'EVIDENCE': 'off'})
        wrong = re.findall(r'^FAIL (\S+): test wrong: ', r.stdout, re.M)
        shape = [n for n in wrong if cover.early(gen.make(n)[0]) & {0, 1}]
        other = len(re.findall('^FAIL ', r.stdout, re.M)) - len(wrong)
        good = shape and r.returncode
        bad += not good
        counts |= {f'{what}: wrong': len(wrong), f'{what}: wrong, with the shape': len(shape), f'{what}: other failures': other}
        failures += [] if good else [f'{what}: no program with the shape is wrong']
        print(f'{"ok  " if good else "FAIL"} {what}: {len(wrong)} of {a.count} programs have a wrong lane, {len(shape)} of them with the shape; {other} other failures. {" ".join(wrong[:3])}')
        if not wrong:
            print(r.stdout[-600:] + r.stderr[-600:])
    evidence.write('v3.fixed_registers', target='simulator', seed=a.seed, failures=failures, counts=counts, compilers={'test': (a.cc, None)}, ids=['BLT-sfplut'])
    print(f'fixed registers {"FAIL" if bad else "PASS"}, seed {a.seed}')
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
