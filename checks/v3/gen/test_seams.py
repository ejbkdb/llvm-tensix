#!/usr/bin/env python3
"""seams.py finds each form where it is planted, and none in a program of SFPI alone. Run by checks/T1/run.sh.

The programs are LLVM IR written here, so what they hold is known without the tool.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import seams

V = '<32 x i32>'
LOAD, USE = f'%a = call {V} @llvm.riscv.tt.sfpload(ptr null, {V} poison, i32 0)', f'call void @llvm.riscv.tt.sfpstore(ptr null, {V} %a, i32 0)'
word = lambda op, bits=0: f'call void asm sideeffect ".ttinsn $0", "n"(i32 {op << 24 | bits})'
READ = lambda n: f'%r{n} = call {V} @llvm.riscv.tt.sfpreadlreg(i32 {n})'
GIVE = lambda n, v='%a': f'call void @llvm.riscv.tt.sfpwritelreg({V} {v}, i32 {n})'
PLAY = lambda n, record: f'call void @llvm.riscv.tt.ttreplay(ptr null, i32 {n}, i32 0, i32 0, i32 {record})'
OP = {i.name: o for o, i in seams.INSN.items()}
LOADI = word(OP['SFPLOADI'], 2 << 20)  # writes L2

# (name, lines, forms that must be found, words that no form may have)
CASES = [
    ('SFPI alone', [LOAD, USE], [], ['']),
    ('a vector across a raw write', [LOAD, LOADI, USE], ['L0-L7 written between, a vector across'], []),
    ('no vector across it', [LOAD, USE, LOADI, LOAD.replace('%a', '%b'), USE.replace('%a', '%b')], ['L0-L7 written between, beside'], ['across']),
    ('a raw write in front', [LOADI, READ(2), USE.replace('%a', '%r2')], ['L0-L7 written before SFPI, beside', 'reads L0-L7 (sfpreadlreg), written by a pushed instruction of the function'], ['between']),
    ('given and overwritten', [LOAD, GIVE(2), LOADI], ['a pushed instruction writes a register that sfpwritelreg gave'], ['reserved', 'across']),
    ('reserved', [READ(2), GIVE(2, '%r2')], ['a register reserved: read and written back (in_use)', 'reads L0-L7 (sfpreadlreg), written elsewhere'], ['given']),
    ('given, an SFPI operation, read by hand', [LOAD, GIVE(0), USE, word(OP['SFPSTORE'])], ['a pushed instruction reads a register given before an SFPI operation'], ['used after']),
    ('given and read at once', [LOAD, GIVE(0), READ(3), word(OP['SFPSTORE'])], ['a pushed instruction reads a register that sfpwritelreg gave'], ['given before']),
    ('given, overwritten, used', [LOAD, GIVE(2), LOADI, USE], ['a value used after a pushed instruction overwrote the register it was given to'], ['given before']),
    ('reserved in a loop, a new value each time', ['br label %l', 'l:', READ(2), GIVE(2, '%r2'), LOADI, LOAD, USE, 'br i1 undef, label %l, label %e', 'e:'],
     ['a register reserved: read and written back (in_use)'], ['used after']),
    ('a lookup by hand reads L0 to L3', [LOAD, GIVE(1), word(OP['SFPLUT'])], ['a pushed instruction reads a register that sfpwritelreg gave'], []),
    ('a recording of pushed words', [LOAD, PLAY(2, 1), LOADI, LOADI, USE], ['lltt::record of pushed instructions between'], ['inside']),
    ('a recording with SFPI', [LOAD, PLAY(2, 1), LOADI, USE], ['lltt::record with SFPI inside between'], ['of pushed']),
    ('a recording played', [LOAD, PLAY(2, 0), USE], ['lltt::replay between'], ['record']),
    ('the mask', [LOAD, word(OP['SFPENCC']), USE], ['lane mask changed between, a vector across'], []),
    ('a counter', [LOAD, word(OP['INCRWC'], 2 << 6), USE], ['row counters changed (INCRWC) between, a vector across'], []),
]


def main():
    bad = []
    with tempfile.TemporaryDirectory() as d:
        for name, lines, needs, never in CASES:
            path = f'{d}/x.ll'
            open(path, 'w').write('define void @f() {\nentry:\n' + ''.join(f'{l}\n' if l.endswith(':') else f'  {l}\n' for l in lines) + '  ret void\n}\n')
            got = set(seams.seams(path))
            bad += [f'{name}: "{x}" not found in {sorted(got)}' for x in needs if x not in got]
            bad += [f'{name}: found "{g}"' for g in got for x in never if x in g]
    print('\n'.join('FAIL ' + x for x in bad) or f'PASS: {len(CASES)} programs')
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
