#!/usr/bin/env python3
"""MRG-027 on the simulator: a register with -1.0, -0.0 or -0.8373 as an operand of SFPMAD or SFPADD gives the same bits as L10, L9 or L8 with a sign bit.

Both builds of a program are GCC's, with builtins, which name the mode. The reference reads the constant from memory when it runs, so no compiler can
replace it. The other one, with -DSIGN, reads the constant register. The inputs are all pairs of 16 special values and of random ones. V3 compares all lanes.

The control is the same with x * -1.0 against a change of the sign (MRG-007). That one has to differ, or the special values did not get there.
"""
import itertools, os, re, subprocess, sys, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(f'{HERE}/../..')
sys.path.insert(0, f'{ROOT}/tools/trace')
import evidence

VALUES = [0, 0x80000000, 0x100, 0x80400000, 0x00c00000, 0x80c00000, 0x3f000000, 0xbf000000,
          0x3f800000, 0xbf800000, 0x7e000000, 0xfe000000, 0x7f800000, 0xff800000, 0x7fc00001, 0xffc12345]
RANDOM = 200
HEAD = '''#include "v3.h"
// Covers: MRG-027
#define MAD(x, y, z, mode) vFloat(__builtin_rvtt_sfpmad((x).get(), (y).get(), (z).get(), mode))
#define ADD(x, y, mode) vFloat(__builtin_rvtt_sfpadd((x).get(), (y).get(), mode))
void program() {
  vFloat a = as<vFloat>(in(0)), b = as<vFloat>(in(1));
'''
# The constant, the word that V3 puts into in(2) to in(4), its register.
CONSTANTS = [(2, 0xbf800000, 10), (3, 0x80000000, 9), (4, 0xbf56594b, 8)]


def same():
    body, n = '', 0
    for word, _, reg in CONSTANTS:
        body += f'  {{ vFloat m = as<vFloat>(in({word})), k = vFloat(__builtin_rvtt_sfpreadlreg({reg}));\n#ifdef SIGN\n    m = k;\n#endif\n'
        for text in ('MAD(a, b, m, S(2))', 'MAD(a, m, b, S(1))', 'MAD(m, a, b, S(1))', 'ADD(a, m, S(2))', 'ADD(m, a, S(1))'):
            body += f'    put({n}, {text});\n'
            n += 1
        body += '  }\n'
    return HEAD + '#ifdef SIGN\n#define S(m) m\n#else\n#define S(m) 0\n#endif\n' + body + '}\n'


CONTROL = HEAD + '''#ifdef SIGN
  put(0, vFloat(__builtin_rvtt_sfpmov(a.get(), 1)));
#else
  put(0, vFloat(__builtin_rvtt_sfpmul(a.get(), as<vFloat>(in(2)).get(), 0)));
#endif
}
'''


def run(src, name):
    with tempfile.TemporaryDirectory(dir=os.environ.get('OUT')) as d:
        with open(f'{d}/v3.h', 'w') as f:
            f.write(open(f'{ROOT}/checks/S2/sim/merge/v3.h').read())
        pairs = np.array(list(itertools.product(VALUES, repeat=2)), np.uint32)
        for k in range(8 + RANDOM):
            x = np.random.default_rng(k).integers(0, 1 << 32, (32, 32), dtype=np.uint32)
            if k < 8:
                x[:2] = pairs[k * 32:k * 32 + 32].T
            elif k % 2:                                    # exponents close to each other, so that sums cancel and round
                x[:2] = x[:2] & 0x80ffffff | 0x3f000000
            for word, bits, _ in CONSTANTS:
                x[word] = bits
            x.tofile(f'{d}/{name}{k}.in')
            with open(f'{d}/{name}{k}.cc', 'w') as f:
                f.write(src)
        r = subprocess.run([sys.executable, f'{ROOT}/checks/v3/run.py', d, '--seed', '1', '--ref-args=-fdisable-tree-rvtt_combine',
                            '--test-args=-fdisable-tree-rvtt_combine -DSIGN'], capture_output=True, text=True, env={**os.environ, 'EVIDENCE': 'off'})
    done = re.search(r'^V3: (\d+) of (\d+) programs agree', r.stdout, re.M)
    if not done or 'does not build' in r.stdout:
        sys.exit(f'{r.stdout[-3000:]}{r.stderr[-3000:]}\nV3 did not run all programs')
    return int(done[1]), int(done[2]), r.stdout


def main():
    evidence.start('c1.minus_one', target='simulator')
    good, all_, out = run(same(), 'same')
    print(f'constant with a sign bit: {good} of {all_} programs give the same bits')
    if good != all_:
        print(out[-3000:])
    differ, of, _ = run(CONTROL, 'control')
    print(f'control, x * -1.0 as a change of the sign: {of - differ} of {of} programs differ')
    ok = good == all_ and differ < of
    evidence.write('c1.minus_one', target='simulator', seed='1', counts={'programs': all_, 'the same bits': good, 'control differs': of - differ},
                   failures=[] if ok else ['see the output'], ids={'MRG-027'} if ok else set())
    print('PASS' if ok else 'FAIL')
    sys.exit(not ok)


if __name__ == '__main__':
    main()
