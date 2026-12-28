#!/usr/bin/env python3
"""Shows that LLVM knows every intrinsic that the generator prints, and counts which kinds of programs it can already compile.

  llvm_ir.py [--count 500] [--seed 1] [--all]

$LLVM_BUILD/bin/opt -passes=verify reads each program. A wrong type or number of operands is an error. An unknown name is none for LLVM, but
then it knows no attributes for the declaration, and that is a failure here. All must pass. Three broken programs must not. Then llc compiles each one. Without --all a program that llc refuses is only counted, by
what is in it and by the message, because plain arithmetic comes with B3 and conditions with B4 (packages/). With --all it is a failure.
Programs of profile mask are also taken without their conditions, so that something is left that needs neither.
It says nothing about whether the compiled code is right. run.py --ir and checks/masks/run.py do that.
"""
import argparse, collections, os, re, subprocess, sys
from concurrent.futures import ProcessPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, HERE + '/../../../tools/trace']
import evidence, gen, ir

BIN = os.environ['LLVM_BUILD'] + '/bin/'


def kind(text):
    """What is in a program that a later package has to lower."""
    has = [('conditions', 'sfpxcond'), ('masked assignment', 'sfpassign.lv')]
    plain = re.search(r'= (?:f?(?:add|sub|mul)|and|or|xor|shl|ashr|lshr|fneg|sitofp)\b[^\n]*<32 x|@llvm\.(?:abs|ctlz)', text)
    return ', '.join([n for n, t in has if t in text] + ['plain arithmetic'] * bool(plain)) or 'only intrinsics'


def flat(body):
    """The program without its conditions. What is left uses only intrinsics that become one instruction."""
    out = []
    for q in body:
        if q[0] == 'for':
            q = [*q[:4], flat(q[4])]
        elif q[0] == 'when':
            q = [*q[:2], flat(q[2]), flat(q[3]), *q[4:]]
        out += [q] * (q[0] not in ('if', 'block', 'narrow'))
    return out


def invalid(text):
    r = subprocess.run([BIN + 'opt', '-passes=verify', '-S'], input=text, capture_output=True, text=True)
    if r.returncode:
        return 'not valid: ' + r.stderr.strip()[:300]
    unknown = re.findall(r'^declare .*@(llvm\.\S+?)\(.*\)$', r.stdout, re.M)  # a known one ends with the number of its attributes
    return f'no such intrinsic: {unknown}' if unknown else ''


def broken():
    """Programs that must be refused: (what is wrong, text)."""
    name = next(iter(gen.names('mask', 1, 1, (3, 3), 2)))
    text = ir.module(gen.make(name)[0], name, 'mask')
    yield 'an unknown name', text.replace('.sfpstore(', '.sfpstor(')
    yield 'no old value', text.replace('sfpload(ptr, <32 x i32>, ', 'sfpload(ptr, ').replace('sfpload(ptr null, <32 x i32> poison, ', 'sfpload(ptr null, ')
    yield 'a float as old value', text.replace('sfpload(ptr, <32 x i32>', 'sfpload(ptr, <32 x float>').replace('sfpload(ptr null, <32 x i32>', 'sfpload(ptr null, <32 x float>')


def one(job):
    name, how = job
    body = gen.make(name)[0]
    text = ir.module(flat(body) if how == 'flat' else body, name, name.split('_')[0])
    if wrong := invalid(text):
        return name, kind(text), wrong, ''
    r = subprocess.run([BIN + 'llc', '-mtriple=riscv32', '-mcpu=tt-bh-tensix', '-O2', '-verify-machineinstrs', '-o', '-'], input=text, capture_output=True,
                       text=True)
    m = re.search(r'(?:error|LLVM ERROR): (.*)|(Assertion .*? failed)', r.stderr)
    why = '' if not r.returncode else re.sub(r'%?\bt\d+\b|0x[0-9a-f]+|\d+', '#', next(filter(None, m.groups())) if m else f'llc ends with {r.returncode}')[:110]
    return name, kind(text), '', why


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--count', type=int, default=500)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--all', action='store_true')
    a = ap.parse_args()
    evidence.start('v3.llvm_ir', target='none')
    bad, kinds = 0, collections.defaultdict(collections.Counter)
    for what, text in broken():
        if not invalid(text):
            print('FAIL not refused:', what)
            bad += 1
    with ProcessPoolExecutor(int(os.environ.get('JOBS', 32))) as pool:
        for profile, how in (('ir', ''), ('mask', 'flat'), ('mask', ''), ('ircond', '')):
            for name, k, wrong, why in pool.map(one, [(n, how) for size, depth in (((1, 1), 1), ((1, 8), 6)) for n in gen.names(profile, a.count, a.seed, size, depth)],
                                                chunksize=4):
                kinds[profile, k][why or 'compiles'] += 1
                if wrong or a.all and why:
                    bad += 1
                    if bad <= 5:
                        print('FAIL', name, wrong or why)
                    if wrong:
                        kinds[profile, k][why or 'compiles'] -= 1
                        kinds[profile, k]['not valid'] += 1
    for (profile, k), n in sorted(kinds.items()):
        print(f'{profile}, {k}: {n["compiles"]} of {sum(n.values())} compile')
        for why, m in n.most_common(4):
            if why != 'compiles':
                print(f'    {m} times: {why}')
    evidence.write('v3.llvm_ir', target='none', seed=a.seed, failures=[f'{bad} programs, see the log'] if bad else [], ids=['ADR-014'],
                   counts={'programs': 8 * a.count, 'compile': sum(n['compiles'] for n in kinds.values())})
    print(f'LLVM reads the generated IR: {"FAIL" if bad else "PASS"}, {8 * a.count} programs, seed {a.seed}')
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
