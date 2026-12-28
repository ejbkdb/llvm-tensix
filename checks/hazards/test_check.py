#!/usr/bin/env python3
"""Plants a missing wait for every row of spec/hazards.md and checks that check.py finds it, and that it is silent once the wait is there.

  test_check.py [--keep FOLDER] [HAZ-001 ...]

Each case is a short program in assembly. Labels `a` and `b` mark the two instructions. A bad case passes if check.py reports that row for
exactly that pair. A good case is the same code with the wait hazards.md asks for (or a condition of the row not met) and passes if
check.py reports nothing for that row. A last group plants one violation in each kind of control flow: branch, loop, call, stored word,
MOP and REPLAY, and in object files that use a symbol they do not define. A case with a limit also needs check.py to say so in a `limit` line, and
no other case may have one of these limits. One list says of recordings that nothing is seen to play whether each pair is certain, and how it is marked. Another one says which bits
are known of a pushed word that has the result of a comparison in it.
What it relies on: Tenstorrent's assembler, so the encodings do not come from the table alone, and spec/hazards.md for the list of rows: a
row without a bad and a good case fails.
What a pass proves: the checker finds a planted case of each row, and is silent once the wait is there.
What it does not prove: that the hazard is real. No program here is run. Only the card shows whether the hardware fails without the wait.
Evidence names HAZ-<number> for each row tried, and as failed each row with a wrong answer or without a bad and a good case.
"""
import argparse, concurrent.futures, os, re, subprocess, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check import check
from program import UNFOLLOWED
from table import ROOT, load
sys.path.insert(0, os.path.join(ROOT, 'tools', 'trace'))
import evidence

GXX = '/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++'
T = load()


def I(name, **f):
    """Assembly text, every operand not given being 0."""
    return T[name].text({**{o: 0 for o in T[name].operands}, **f})


def W(name, **f):
    """The same as .ttinsn, for fields the mnemonic has no operand for."""
    return f'.ttinsn {T[name].encode(f):#x}'


def stall(block, *conditions):
    return f'ttstallwait {1 << block},{sum(1 << c for c in conditions)}'


MAD = 'a: sfpmad L1,L2,L3,L4,0'
NOP = 'sfpnop'
UNP_A, UNP_B = I('UNPACR', SetDatValid=1), I('UNPACR', Unpack_block_selection=1, SetDatValid=1)
UNP_DST = I('UNPACR')
CLR_A, CLR_B = I('UNPACR_NOP', Unpack_Pop=1), I('UNPACR_NOP', Unpacker_Select=1, Unpack_Pop=1)
PACR, MVMUL, MOVA2D = I('PACR'), I('MVMUL'), I('MOVA2D')
MOVB2A, MOVD2B = I('MOVB2A'), I('MOVD2B')
STORE, LOADMACRO = I('SFPSTORE', vd=1), I('SFPLOADMACRO', vd=1, imm10=0)
SEED = 'ttwrcfg 4,0,186'
RAND = I('SFPMOV', vd=1, vc=9, mod1=8)
SYNC = 'li t0, 0xffe80004\nsw x0, 0(t0)\nlw t1, 0(t0)\nandi t1, t1, 0'
LOADIND = I('LOADIND', SizeSel=1, DataRegIndex=8, AddrRegIndex=2)


def nops(n, what=NOP):
    return '\n'.join([what] * n)


def macro(seq, templates=(), misc=0):
    """Sets Sequence[0] to four bytes and the templates to the given words, then waits."""
    out = []
    for i, t in enumerate(templates):
        word = T[t[0]].encode(t[1])
        out += [f'sfploadi L0,{word >> 16},8', f'sfploadi L0,{word & 0xffff},10', NOP, f'sfpconfig {i},0,0', NOP]
    v = sum(b << 8 * i for i, b in enumerate(seq))
    out += [f'sfploadi L0,{v >> 16},8', f'sfploadi L0,{v & 0xffff},10', NOP, 'sfpconfig 4,0,0', NOP, f'sfpconfig 8,{misc},1', NOP]
    return '\n'.join(out)


def seq(pick=0, delay=0, vd16=0, vb=0):
    return pick | delay << 3 | vd16 << 6 | vb << 7


TMAD = 'SFPMAD', dict(vd=1, va=10, vb=2, vc=3)
TMOV = 'SFPMOV', dict(vd=1, vc=2)
TSWAP = 'SFPSWAP', dict(vd=1, vc=2, mod1=1)
TSHFT2 = 'SFPSHFT2', dict(vd=1, vc=2, mod1=3)

UNPLAYED = 'recordings that nothing is seen to play'
BAD, GOOD = [], []       # (row, name, assembly, text of a limit that must be reported)


def bad(row, *lines, name='', limit=''):
    BAD.append((row, name, '\n'.join(lines), limit))


def good(row, *lines, name='', limit=''):
    GOOD.append((row, name, '\n'.join(lines), limit))


def both(row, first, wait, second, name='', setup='', other=None):
    """The pair without the wait, with it, and optionally with a condition of the row not met."""
    bad(row, setup, first, second, name=name)
    good(row, setup, first, wait, second, name=name)
    if other:
        good(row, setup, *other, name=name + ' condition not met')


# HAZ-001 to HAZ-017
for row, second, harmless in [
        ('HAZ-001', I('SFPAND', vd=5, vc=6, vb=1, mod1=1), I('SFPAND', vd=5, vc=6, vb=2, mod1=1)),
        ('HAZ-002', I('SFPOR', vd=5, vc=6, vb=1, mod1=1), I('SFPOR', vd=5, vc=6, vb=2, mod1=1)),
        ('HAZ-003', W('SFPARECIP', vd=5, vc=6, vb=1, mod1=1), W('SFPARECIP', vd=5, vc=6, vb=1, mod1=0)),
        ('HAZ-004', I('SFPIADD', vd=1, vc=6), I('SFPIADD', vd=1, vc=6, mod1=1)),
        ('HAZ-005', I('SFPSHFT', vd=1, vc=6), I('SFPSHFT', vd=5, vc=6)),
        ('HAZ-007', I('SFPSETEXP', vd=1, vc=6), I('SFPSETEXP', vd=1, vc=6, mod1=1)),
        ('HAZ-008', I('SFPSETMAN', vd=1, vc=6), I('SFPSETMAN', vd=1, vc=6, mod1=1)),
        ('HAZ-009', I('SFPSETSGN', vd=1, vc=6), I('SFPSETSGN', vd=1, vc=6, mod1=1)),
        ('HAZ-010', I('SFPSWAP', vd=1, vc=6, mod1=1), I('SFPSWAP', vd=1, vc=6, mod1=0)),
        ('HAZ-011', I('SFPSHFT2', vd=5, vc=1, mod1=3), I('SFPSHFT2', vd=5, vc=6, mod1=3)),
        ('HAZ-012', W('SFPSHFT2', vd=5, vc=6, vb=1, mod1=5), W('SFPSHFT2', vd=5, vc=6, vb=2, mod1=5)),
        ('HAZ-013', W('SFPSHFT2', vd=5, vc=6, imm12=1, mod1=6), W('SFPSHFT2', vd=5, vc=6, imm12=2, mod1=6)),
        ('HAZ-014', 'sfploadi L1,7,8', 'sfploadi L1,7,2'),
        ('HAZ-015', I('SFPLOAD', vd=1, mod0=14), I('SFPLOAD', vd=1, mod0=3))]:
    both(row, MAD, NOP, 'b: ' + second, other=[MAD, 'b: ' + harmless])
both('HAZ-006', 'a: sfpmad L0,L2,L3,L4,0', NOP, 'b: sfpconfig 11,0,0', other=['a: sfpmad L0,L2,L3,L4,0', 'b: sfpconfig 11,0,1'])
for name, second in [('SFPSWAP VC', I('SFPSWAP', vd=6, vc=1, mod1=1)), ('SFPSHFT2 mode 7', None)]:
    row = 'HAZ-010' if second else 'HAZ-012'
    both(row, MAD, NOP, 'b: ' + (second or W('SFPSHFT2', vd=5, vc=6, vb=1, mod1=7)), name=name)
for first in ('SFPADD', 'SFPMUL', 'SFPMUL24', 'SFPADDI', 'SFPMULI', 'SFPLUT', 'SFPLUTFP32'):
    v = {'SFPADD': dict(va=10), 'SFPMUL': dict(vc=9), 'SFPMUL24': dict(vc=9)}.get(first, {})
    both('HAZ-004', 'a: ' + W(first, vd=1, **v), NOP, 'b: ' + I('SFPIADD', vd=1, vc=6), name=f'{first} first')
both('HAZ-004', 'a: ' + W('SFPMAD', vd=1, va=2, vb=3, vc=4, mod1=8), NOP, 'b: ' + I('SFPIADD', vd=5, vc=9), name='INDIRECT_VD writes any register',
     other=['a: ' + W('SFPMAD', vd=1, va=2, vb=3, vc=4, mod1=8), 'b: ' + I('SFPIADD', vd=5, vc=6)])   # it sees L6, which may be the target, and waits
# Only the vector unit's instructions queue behind a late writer. The others pass one that the hardware holds back (FND-051).
HELD = 'sfpmul L2,L3,L4,0\na: sfpmad L1,L2,L3,L4,0'            # it needs L2 a cycle too early, so the hardware holds it back
for name, between in [('NOP', 'ttnop'), ('INCRWC', I('INCRWC')), ('SETRWC', I('SETRWC')), ('SEMPOST', I('SEMPOST', sem_sel=1)), ('SETC16', 'ttsetc16 0,0'),
                      ('three of them', 'ttnop\n' + I('INCRWC') + '\nttnop'), ('STALLWAIT for the packer', stall(8, 3)),
                      ('STALLWAIT that holds back the matrix unit', stall(6, 11))]:
    for how, writer in ('plain', MAD), ('held', HELD):
        both('HAZ-004', writer + '\n' + between, NOP, 'b: ' + I('SFPIADD', vd=1, vc=6), name=f'{name} is no wait, {how} writer')
for how, writer in ('plain', MAD), ('held', HELD):
    good('HAZ-004', writer, stall(8, 11), 'b: ' + I('SFPIADD', vd=1, vc=6), name=f'STALLWAIT until the vector unit is idle, {how} writer')
    good('HAZ-004', writer, 'ttstallwait 384,2064', 'b: ' + I('SFPIADD', vd=1, vc=6), name=f'STALLWAIT with more units and conditions, {how} writer')
    good('HAZ-004', writer, I('SFPMOV', vd=5, vc=6), 'b: ' + I('SFPIADD', vd=1, vc=6), name=f'an unrelated vector instruction, {how} writer')
# As dst_reg++ of SFPI writes it: GCC 7.94.0 leaves the wait out in both (found by D1).
STEP, ROTATE = 'ttincrwc 0,2,0,0', 'b: ' + I('SFPSHFT2', vd=1, vc=1, mod1=3)
both('HAZ-011', HELD + '\n' + STEP, NOP, ROTATE, name='dst_reg++ between them')
both('HAZ-011', '1: ' + ROTATE + '\nsfpnop\n' + HELD + '\n' + STEP, NOP, 'addi a0, a0, -1\nbnez a0, 1b', name='dst_reg++ at the end of a loop')
good('HAZ-004', MAD, 'b: ' + I('SFPIADD', vd=1, vc=1), name='a read the hardware sees covers the other')
bad('HAZ-004', MAD, 'addi x0, x0, 0', 'addi x0, x0, 0', 'b: ' + I('SFPIADD', vd=1, vc=6), name='RISC-V instructions are no wait')
both('HAZ-016', 'a: sfpmad L7,L2,L3,L4,0', NOP, 'b: ' + W('SFPLUTFP32', vd=5, mod1=10),
     other=['a: sfpmad L7,L2,L3,L4,0', 'b: ' + W('SFPLUTFP32', vd=5, mod1=10, mod1_mirror=10)])
both('HAZ-017', 'a: ' + W('SFPLUTFP32', vd=5, mod1=10), NOP, 'b: ' + I('SFPMOV', vd=4, vc=1),
     other=['a: ' + W('SFPLUTFP32', vd=5, mod1=10, mod1_mirror=10), 'b: ' + I('SFPMOV', vd=4, vc=1)])

# HAZ-020 to HAZ-031
TPL = W('SFPMOV', vd=12, vc=2)
both('HAZ-020', 'a: sfpconfig 15,2,1', NOP, 'b: ' + TPL, other=['a: sfpconfig 15,2,1', 'b: ' + I('SFPMOV', vd=2, vc=3)])
bad('HAZ-020', 'a: sfpconfig 15,2,1', 'ttnop', 'b: ' + TPL, name='NOP is not a vector instruction')
both('HAZ-021', 'a: sfpconfig 4,0,1', NOP, 'b: ' + LOADMACRO, other=['a: sfpconfig 11,0,1', 'b: ' + LOADMACRO])
both('HAZ-023', 'a: sfpconfig 0,0,0', NOP, 'b: ' + TPL, other=['a: sfpconfig 0,0,0', 'b: ' + I('SFPMOV', vd=2, vc=3)])
S = macro([seq(4, 2), 0, 0, 0], [TMOV])
bad('HAZ-022', S, 'b: ' + LOADMACRO, 'ttnop', 'a: sfpconfig 0,0,0')
good('HAZ-022', S, 'b: ' + LOADMACRO, 'ttnop', 'ttnop', 'ttnop', 'a: sfpconfig 0,0,0', name='after it ran')
good('HAZ-022', S, 'b: ' + LOADMACRO, 'ttnop', 'a: sfpconfig 1,0,0', name='another template')
both('HAZ-024', 'a: ' + MVMUL, nops(3), 'b: ' + LOADMACRO, setup=macro([0] * 4))
bad('HAZ-024', macro([0] * 4), 'a: ' + MVMUL, nops(2), 'b: ' + LOADMACRO, name='two between are too few')
good('HAZ-024', macro([0] * 4), 'a: ' + MVMUL, stall(8, 4), 'b: ' + LOADMACRO, name='STALLWAIT')
S = macro([seq(4, 1), 0, 0, 0], [TMOV])
bad('HAZ-025', S, 'a: ' + LOADMACRO, NOP, 'b: ' + I('SFPABS', vd=5, vc=6))
good('HAZ-025', S, 'a: ' + LOADMACRO, NOP, NOP, 'b: ' + I('SFPABS', vd=5, vc=6), name='one later')
good('HAZ-025', S, 'a: ' + LOADMACRO, NOP, 'b: ' + I('SFPMAD', vd=5, va=6, vb=6, vc=6), name='another sub-unit')
bad('HAZ-025', 'a: ' + LOADMACRO, NOP, 'b: ' + I('SFPABS', vd=5, vc=6), name='schedule unknown')
S = macro([0, 0, 0, seq(3, 6)])
bad('HAZ-026', S, 'a: ' + LOADMACRO, nops(8), 'b: ' + MVMUL)
good('HAZ-026', S, 'a: ' + LOADMACRO, nops(9), 'b: ' + MVMUL)
bad('HAZ-026', S, 'a: ' + LOADMACRO, nops(3), 'b: ' + UNP_DST, name='UNPACR to Dst')
good('HAZ-026', macro([0, 0, 0, seq(3, 2)]), 'a: ' + LOADMACRO, 'b: ' + MVMUL, name='short delay: the hardware protects it')
S = macro([0, 0, 0, seq(3, 2)], misc=0x800)
bad('HAZ-026', S, 'a: ' + LOADMACRO, nops(6, 'ttnop'), 'b: ' + MVMUL, name='delay counts instructions')
good('HAZ-026', S, 'a: ' + LOADMACRO, nops(5), 'b: ' + MVMUL, name='delay counts instructions')
S = macro([0, seq(4, 1), 0, 0], [TMAD])
bad('HAZ-027', S, 'a: ' + LOADMACRO, nops(2), 'b: ' + I('SFPMOV', vd=5, vc=1))
good('HAZ-027', S, 'a: ' + LOADMACRO, nops(3), 'b: ' + I('SFPMOV', vd=5, vc=1))
bad('HAZ-027', macro([seq(5, 1), seq(4, 0), 0, 0], [TMAD, TMOV]), 'a: b: ' + LOADMACRO, name='both in one macro')
good('HAZ-027', macro([seq(5, 2), seq(4, 0), 0, 0], [TMAD, TMOV]), 'a: b: ' + LOADMACRO, name='both in one macro')
S = macro([seq(4, 1), 0, 0, 0], [TMOV])
bad('HAZ-027', S, 'b: ' + LOADMACRO, 'a: sfpmad L1,L2,L3,L4,0', name='software writes, scheduled reads')
TIND = 'SFPMAD', dict(vd=1, va=10, vb=2, vc=3, mod1=8)
good('HAZ-027', macro([0, seq(4, 1), 0, 0], [TIND]), 'a: ' + LOADMACRO, nops(2), 'b: ' + I('SFPMOV', vd=5, vc=1), name='INDIRECT_VD writes another register')
S = macro([seq(4, 0), 0, 0, 0], [TSWAP])
bad('HAZ-028', S, 'a: ' + LOADMACRO, 'b: ' + I('SFPMAD', vd=5, va=6, vb=6, vc=6), name='MAD in the same cycle')
bad('HAZ-028', S, 'a: ' + LOADMACRO, 'ttnop', 'b: ' + I('SFPABS', vd=5, vc=6), name='Simple in the next')
good('HAZ-028', S, 'a: ' + LOADMACRO, nops(2), 'b: ' + I('SFPABS', vd=5, vc=6))
S = macro([0, 0, seq(4, 0), 0], [TSHFT2])
bad('HAZ-029', S, 'a: ' + LOADMACRO, 'ttnop', 'b: ' + I('SFPABS', vd=5, vc=6))
good('HAZ-029', S, 'a: ' + LOADMACRO, nops(2), 'b: ' + I('SFPABS', vd=5, vc=6))
both('HAZ-030', 'a: ' + SEED, nops(800), 'b: ' + RAND)
bad('HAZ-030', 'a: ' + SEED, nops(700), 'b: ' + RAND, name='700 are too few')
LOOP = 'li a5, %d\n1:\n' + nops(8) + '\naddi a5, a5, -1\nbnez a5, 1b'
good('HAZ-030', 'a: ' + SEED, LOOP % 100, 'b: ' + RAND, name='a loop of 800')
bad('HAZ-030', 'a: ' + SEED, LOOP % 75, 'b: ' + RAND, name="a loop of 600, as in LLK's init_prng_seed")
# A delay loop that several blocks enter waits for as long as its shortest way in.
BODY = '2: ' + nops(8) + '\naddi t1, t1, -1\nbnez t1, 2b'
TWO_WAYS = 'beqz a0, 1f\nli t1, {}\nj 2f\n1: {}\n' + BODY
for x, y in (100, 100), (100, 120), (120, 100):
    good('HAZ-030', 'a: ' + SEED, TWO_WAYS.format(x, f'li t1, {y}'), 'b: ' + RAND, name=f'a loop entered with {x} and with {y} turns')
for x, y in (100, 50), (50, 100), (50, 50):
    bad('HAZ-030', 'a: ' + SEED, TWO_WAYS.format(x, f'li t1, {y}'), 'b: ' + RAND, name=f'a loop entered with {x} and with {y} turns')
bad('HAZ-030', 'a: ' + SEED, TWO_WAYS.format(100, 'mv t1, a1'), 'b: ' + RAND, name='a loop entered with 100 turns and with an unknown number')
bad('HAZ-030', 'a: ' + SEED, 'beqz a0, 1f\nli t1, 100\nj 2f\n1: li t1, 100\nj 3f\n2: ' + nops(4) + '\n3: ' + nops(4) + '\naddi t1, t1, -1\nbnez t1, 2b', 'b: ' + RAND,
    name='a jump into the middle of the loop')
bad('HAZ-030', 'a: ' + SEED, 'li t1, 100\nbeqz a0, 2f\nli t1, 10\ncall 2f\nj 3f\n' + BODY, 'b: ' + RAND, 'beqz a0, 3f\nret\n3: nop',
    name='a loop entered with 100 turns and by a call with 10')
bad('HAZ-030', 'li t0, 0xffef02e8', 'a: sw a0, 0(t0)', 'b: ' + RAND, name='RISC-V store')
for n, use in (('SFPCAST', I('SFPCAST', vd=1, vc=2, mod1=1)), ('SFPSTOCHRND', I('SFPSTOCHRND', vd=1, vc=2, rounding=1))):
    bad('HAZ-030', 'a: ' + SEED, 'b: ' + use, name=n)
both('HAZ-031', 'a: ' + SEED, nops(1800), 'b: ' + SEED)

# HAZ-040 to HAZ-059
both('HAZ-040', 'a: ' + UNP_DST, stall(6, 1), 'b: ' + MVMUL)
bad('HAZ-040', 'a: ' + UNP_DST, stall(8, 1), 'b: ' + MVMUL, name='the STALLWAIT holds another unit')
bad('HAZ-040', 'a: ' + UNP_DST, stall(6, 3), 'b: ' + MVMUL, name='the STALLWAIT waits for another unit')
bad('HAZ-040', stall(6, 1), 'a: ' + UNP_DST, 'b: ' + MVMUL, name='the STALLWAIT comes first')
good('HAZ-040', 'a: ' + UNP_DST, stall(8, 1), stall(8, 11), 'b: ' + MVMUL, name='a STALLWAIT behind it is held')
good('HAZ-040', 'a: ' + UNP_DST, SYNC, 'b: ' + MVMUL, name='RISC-V waits for the coprocessor')
for second, block in ((I('SFPLOAD', vd=1), 8), (PACR, 2), (I('MOVD2A'), 6)):
    both('HAZ-041', 'a: ' + UNP_DST, stall(block, 1), 'b: ' + second, name=second.split()[0])
both('HAZ-042', 'a: ' + UNP_DST, stall(8, 1), 'b: ' + STORE)
both('HAZ-043', 'a: ' + UNP_DST, stall(8, 1), 'b: ' + LOADMACRO, setup=macro([0, 0, 0, seq(3, 1)]))
good('HAZ-043', macro([0] * 4), 'a: ' + UNP_DST, 'b: ' + LOADMACRO, name='it schedules no store')
both('HAZ-044', 'a: ' + MVMUL, stall(3, 4), 'b: ' + UNP_DST)
for second, block in ((MVMUL, 6), (STORE, 8), (UNP_DST, 3), (I('ZEROACC'), 6)):
    both('HAZ-045', 'a: ' + PACR, stall(block, 3), 'b: ' + second, name=second.split()[0])
both('HAZ-046', MVMUL + '\na: ' + MOVA2D, stall(2, 4), 'b: ' + PACR)
good('HAZ-046', MVMUL, stall(6, 4), 'a: ' + MOVA2D, 'b: ' + PACR, name='the arithmetic was waited for')
both('HAZ-047', 'a: ' + MVMUL, nops(3), 'b: ' + I('SFPLOAD', vd=1))
bad('HAZ-047', 'a: ' + MVMUL, nops(2), 'b: ' + I('SFPLOAD', vd=1), name='two between are too few')
good('HAZ-047', 'a: ' + MVMUL, stall(8, 4), 'b: ' + I('SFPLOAD', vd=1), name='STALLWAIT')
# SFPLOAD.md:132: with VD 8 or above nothing is read, only the counters change.
for haz, writer in ('HAZ-041', UNP_DST), ('HAZ-047', MVMUL):
    bad(haz, 'a: ' + writer, 'b: ' + W('SFPLOAD', vd=7), name='VD 7 is loaded')
    good(haz, 'a: ' + writer, 'b: ' + W('SFPLOAD', vd=8), name='VD 8 is not loaded')
# It is still an instruction of the vector unit.
bad('HAZ-059', 'a: ' + W('SFPLOAD', vd=8), 'b: ' + I('SEMGET', sem_sel=1), name='a load of VD 8 is still running')
both('HAZ-048', 'sfpmad L1,L2,L3,L4,0\na: ' + STORE, NOP, 'b: ' + MVMUL)
good('HAZ-048', 'sfpmad L1,L2,L3,L4,0', NOP, 'a: ' + STORE, 'b: ' + MVMUL, name='the store was not held')
both('HAZ-048', 'sfpmad L1,L2,L3,L4,0\na: ' + STORE + '\nbeqz a0, 1f\naddi a0, a0, 1\n1:', NOP, 'b: ' + MVMUL, name='a branch between them')
both('HAZ-048', 'sfpmad L1,L2,L3,L4,0\nttnop\na: ' + STORE, NOP, 'b: ' + MVMUL, name='NOP in front of the store, which waits all the same if the SFPMAD was held')
good('HAZ-048', 'sfpmad L2,L2,L3,L4,0', 'a: ' + STORE, 'b: ' + MVMUL, name='it stores another register')
good('HAZ-048', 'sfpmad L1,L2,L3,L4,0', 'sfpstore L2,0,0,0', 'a: ' + STORE, 'b: ' + MVMUL,
     name='Dst.md:322 "that the SFPMAD just before it writes": another store is between, so nothing is held')
good('HAZ-048', 'sfpmad L1,L2,L3,L4,0', 'a: ' + STORE, 'sfpstore L2,0,0,0', 'b: ' + MVMUL,
     name='Dst.md:322 "One instruction of any kind between them": here a store')
OTHERS = [I('SFPSWAP', vd=2, vc=3, mod1=m) for m in range(9)] + [I('SFPSHFT2', vd=2, vc=3, mod1=m) for m in (3, 4)] + [W('SFPSHFT2', vd=2, vc=3, mod1=2)]
for two in OTHERS:
    both('HAZ-049', two + '\na: ' + STORE, NOP, 'b: ' + MVMUL, name=two)
for third in I('MOVA2D'), I('MOVD2A'), I('MOVD2B'):
    both('HAZ-049', OTHERS[0] + '\na: ' + STORE, NOP, 'b: ' + third, name=third)
both('HAZ-049', OTHERS[0] + '\na: ' + STORE, 'sfpnop', 'b: ' + MVMUL, name='SFPNOP behind the store')
both('HAZ-049', OTHERS[0] + '\na: ' + STORE, stall(6, 11), 'b: ' + MVMUL, name='STALLWAIT')
both('HAZ-049', OTHERS[0] + '\na: ' + STORE + '\nbeqz a0, 1f\naddi a0, a0, 1\n1:', NOP, 'b: ' + MVMUL, name='a branch between them')
both('HAZ-049', OTHERS[0] + '\nttnop\na: ' + STORE, NOP, 'b: ' + MVMUL, name='NOP in front of the store, which waits all the same if the SFPSWAP was held')
good('HAZ-049', OTHERS[0], 'sfpnop', 'a: ' + STORE, 'b: ' + MVMUL, name='SFPNOP in front of the store: it is not held')
good('HAZ-049', OTHERS[0], 'sfpstore L4,0,0,0', 'a: ' + STORE, 'b: ' + MVMUL, name='another store is between, so this one is not held')
good('HAZ-049', W('SFPSHFT2', vd=2, vc=3, vb=4, mod1=5), 'a: ' + STORE, 'b: ' + MVMUL, name='SFPSHFT2 mode 5 takes one cycle')
good('HAZ-049', OTHERS[0], 'a: ' + STORE, 'b: ' + PACR, name='PACR is no instruction of the matrix unit')
for f, c in ((PACR, 3), (UNP_A, 1), (UNP_B, 2), (MVMUL, 4), (I('SFPMOV', vd=1, vc=2), 11)):
    both('HAZ-059', 'a: ' + f, stall(1, c), 'b: ttsempost 2', name=f)
both('HAZ-059', 'a: ' + PACR, stall(1, 3), 'b: ttsemget 2', name='SEMGET')
bad('HAZ-059', 'a: ' + PACR, stall(1, 4), 'b: ttsempost 2', name='waits for another unit')

# HAZ-060 to HAZ-070
for f in (UNP_A, CLR_A):
    both('HAZ-060', 'a: ' + f, stall(6, 7), 'b: ' + MOVB2A, name=f)
both('HAZ-060', 'a: ' + UNP_A, stall(6, 7), 'b: ' + I('MOVD2A'), name='MOVD2A')
good('HAZ-060', 'a: ' + UNP_A, MVMUL, stall(6, 4), 'b: ' + MOVB2A, name='a matrix unit instruction waited for the bank')
bad('HAZ-060', 'a: ' + MOVB2A, 'b: ' + UNP_A, name='the other order')
good('HAZ-060', stall(6, 7), 'a: ' + MOVB2A, 'b: ' + UNP_A, name='the other order')
for f in (UNP_B, CLR_B):
    both('HAZ-061', 'a: ' + f, stall(6, 8), 'b: ' + MOVD2B, name=f)
bad('HAZ-061', 'a: ' + MOVD2B, 'b: ' + UNP_B, name='the other order')
both('HAZ-062', 'a: ' + MVMUL, stall(6, 4), 'b: ' + MOVB2A)
bad('HAZ-062', 'a: ' + MVMUL, nops(6, 'ttnop'), 'b: ' + MOVB2A, name='counting instructions is no wait')
both('HAZ-063', 'a: ' + UNP_DST, stall(0, 1), 'b: ttsetdvalid 1', other=['a: ' + UNP_DST, 'b: ttsetdvalid 2'])
both('HAZ-063', 'a: ' + UNP_B, stall(0, 2), 'b: ttsetdvalid 2', name='SrcB')
both('HAZ-064', 'a: ' + UNP_DST, stall(6, 1), 'b: ttzerosrc 0,0,0,1', other=['a: ' + UNP_DST, 'b: ttzerosrc 0,0,0,2'])
both('HAZ-064', 'a: ' + CLR_B, stall(6, 2), 'b: ttzerosrc 0,0,0,2', name='SrcB')
good('HAZ-064', 'a: ' + UNP_A, MVMUL, 'b: ttzerosrc 0,0,0,1', name='a matrix unit instruction waited for the bank')
both('HAZ-065', 'a: ' + UNP_A, stall(6, 1), 'b: ttcleardvalid 1,0', other=['a: ' + UNP_A, 'b: ttcleardvalid 2,0'])
both('HAZ-065', 'a: ' + UNP_B, stall(6, 2), 'b: ' + I('SETRWC', clear_ab_vld=2), name='SETRWC')
good('HAZ-065', 'a: ' + UNP_A, MVMUL, 'b: ttcleardvalid 1,0', name='a matrix unit instruction waited for the bank')
SEL = 'ttrmwcib0 16,16,73'
both('HAZ-066', 'a: ' + UNP_A + '\n' + SEL, stall(3, 1), 'b: ' + UNP_DST, other=['a: ' + UNP_A, 'b: ' + UNP_A])
bad('HAZ-066', 'a: ' + UNP_A, 'b: ' + I('UNPACR', CfgContextId=1), name='another context')
FMT = 'ttrmwcib0 15,15,72'
both('HAZ-067', 'a: ' + UNP_A + '\n' + FMT, stall(3, 1), 'b: ' + UNP_A, other=['a: ' + UNP_A, 'b: ' + UNP_A])
both('HAZ-067', 'a: ' + UNP_B + '\nttrmwcib0 15,15,120', stall(3, 2), 'b: ' + UNP_B, name='unpacker 1')
ZERO = I('UNPACR', SetDatValid=1, ZeroWrite2=1)
both('HAZ-068', 'a: ' + UNP_A, stall(3, 1), 'b: ' + ZERO, other=['a: ' + ZERO, 'b: ' + ZERO])
both('HAZ-069', 'a: ' + UNP_DST, stall(7, 1), 'b: ttsetc16 5,4', other=['a: ' + UNP_DST, 'b: ttsetc16 5,0'])
BOTH = I('UNPACR_NOP', Unpack_Pop=1, Bank_Clr_Ctrl=1)
both('HAZ-070', 'a: ' + BOTH, stall(3, 1, 2), 'b: ' + UNP_B, other=['a: ' + CLR_A, 'b: ' + UNP_B])
both('HAZ-070', 'a: ' + UNP_B, stall(3, 1, 2), 'b: ' + BOTH, name='the clear comes second')

# HAZ-080 to HAZ-096
both('HAZ-080', 'a: ttwrcfg 4,0,72', 'ttnop', 'b: ' + UNP_A, other=['a: ttwrcfg 4,0,72', 'b: ttrdcfg 5,80'])
good('HAZ-080', 'a: ttwrcfg 4,0,76', 'b: ' + UNP_B, name="unpacker 1 does not read unpacker 0's words")
both('HAZ-081', 'a: ' + I('CFGSHIFTMASK', CfgReg=72), 'ttnop', 'b: ' + UNP_A, other=['a: ' + I('CFGSHIFTMASK', CfgReg=72), 'b: ttrdcfg 5,72'])
both('HAZ-082', 'a: ' + I('STREAMWRCFG', CfgReg=72), stall(3, 12), 'b: ' + UNP_A)
both('HAZ-082', 'a: ' + I('STREAMWRCFG', CfgReg=72), stall(7, 12), 'b: ttwrcfg 4,0,80', name='WRCFG can overtake')
both('HAZ-083', 'a: ttrdcfg 5,72', stall(5, 12), 'b: ttadddmareg 0,6,5,5', other=['a: ttrdcfg 5,72', 'b: ttadddmareg 0,6,4,4'])
both('HAZ-084', 'a: ttsetdmareg 0,1,0,8', stall(7, 0), 'b: ttwrcfg 4,0,72', other=['a: ttsetdmareg 0,1,0,8', 'b: ttwrcfg 5,0,72'])
bad('HAZ-084', 'a: ttsetdmareg 0,1,0,8', nops(9, 'ttnop'), 'b: ttwrcfg 4,0,72', name='NOPs are no wait')
bad('HAZ-084', 'a: ttsetdmareg 0,1,0,12', 'b: ttwrcfg 4,1,72', name='128 bits read four registers')
both('HAZ-085', 'a: ttsetdmareg 0,1,0,8', stall(7, 0), 'b: ttrdcfg 4,72', other=['a: ttsetdmareg 0,1,0,8', 'b: ttrdcfg 5,72'])
R2F = I('REG2FLOP', SizeSel=1, FlopIndex=8, RegIndex=4)
both('HAZ-086', 'a: ' + R2F, stall(3, 0), 'b: ' + UNP_A, other=['a: ' + R2F, 'b: ttrdcfg 5,80'])
both('HAZ-087', 'a: ' + LOADIND, stall(5, 0), 'b: ttadddmareg 0,6,8,8', other=['a: ' + LOADIND, 'b: ttadddmareg 0,6,4,4'])
good('HAZ-087', 'a: ' + LOADIND, 'ttflushdma 1', 'b: ttadddmareg 0,6,8,8', name='FLUSHDMA')
bad('HAZ-087', 'a: ' + LOADIND, 'b: ttsetdmareg 0,1,0,16', name='a write of the register')
both('HAZ-087', 'a: ' + I('LOADREG', TdmaDataRegIndex=8), stall(5, 0), 'b: ttadddmareg 0,6,8,8', name='LOADREG')
both('HAZ-087', 'a: ' + I('ATINCGET', DataRegIndex=8), stall(5, 0), 'b: ttadddmareg 0,6,8,8', name='ATINCGET')
both('HAZ-088', 'a: ttsetc16 0,0', 'addi x0, x0, 0', 'b: ' + PACR)
bad('HAZ-088', 'a: ttsetc16 0,0', nops(2, 'ttnop'), 'b: ' + PACR, name='third behind it')
good('HAZ-088', 'a: ttsetc16 0,0', nops(3, 'ttnop'), 'b: ' + PACR, name='three NOPs')
good('HAZ-088', 'a: ttsetc16 0,0', 'ttsetc16 1,0', 'ttsetc16 2,0', 'b: ttsetc16 3,0', name='SETC16 does not read the state')
good('HAZ-088', 'ttsetc16 0,0', 'a: ttsetc16 0,0', nops(3, 'ttnop'), 'b: ' + PACR, name='the state is set twice')
bad('HAZ-088', 'a: ttsetc16 0,0', 'ttsetc16 1,0', 'ttsetc16 2,0', 'b: ' + PACR, name='two SETC16 are too few in front of another instruction')
bad('HAZ-088', 'a: ttsetc16 0,0', 'b: ' + I('WRCFG', CfgReg=7), name='WRCFG writes the bank that the state selects')
both('HAZ-089', 'a: ' + PACR, stall(7, 3), 'b: ttwrcfg 4,0,24', other=['a: ' + PACR, 'b: ttwrcfg 4,0,69'])
both('HAZ-089', 'a: ' + PACR, stall(7, 3), 'b: ttrmwcib0 60,4,2', name='ReLU by RMWCIB')
good('HAZ-089', 'a: ' + I('PACR', ZeroWrite=1), 'b: ttwrcfg 4,0,24', name='ZeroWrite reads none of them')
both('HAZ-095', 'a: ' + PACR, stall(3, 3), 'b: ' + UNP_A)
both('HAZ-096', 'a: ' + UNP_A, stall(2, 1), 'b: ' + PACR)
both('HAZ-096', 'a: ' + UNP_B, stall(5, 2), 'b: ' + I('STOREIND', MemHierSel=1, SizeSel=1), name='scalar unit store')

# HAZ-100 to HAZ-103
both('HAZ-100', 'li t0, 0xffe00010\na: sw a0, 0(t0)', stall(7, 10), 'b: ttwrcfg 4,0,72', other=['li t0, 0xffe00010\na: sw a0, 0(t0)', 'b: ttwrcfg 5,0,72'])
good('HAZ-100', 'li t0, 0xffe00010', 'a: sw a0, 0(t0)', 'lw a1, 0(t0)', 'andi a1, a1, 0', 'b: ttwrcfg 4,0,72', name='loaded back')
both('HAZ-100', 'li t0, 0xffef0120\na: sw a0, 0(t0)', stall(3, 10), 'b: ' + UNP_A, name='configuration')
# The program chooses one of the two configuration states as it runs. The word is the same in both, and only some words matter to vector code.
STATE = 'li t0, 0xffef0000\nbeqz a1, 1f\naddi t0, t0, 0x380\n1: '
KEPT_STATE = STATE + 'addi sp, sp, -16\nsw t0, 4(sp)\nli t0, 0\nlw t0, 4(sp)\n'
OTHER_STATE = 'li t0, 0xffef0000\nbeqz a1, 1f\naddi t0, t0, 0x384\n1: '
for load in I('SFPLOAD'), STORE, LOADMACRO:
    for word in 0, 1, 6, 7, 220:
        for at in f'li t0, {0xffef0000 + 4 * word:#x}\na: sw a0, 0(t0)', f'li t0, {0xffef0380 + 4 * word:#x}\na: sw a0, 0(t0)', STATE + f'a: sw a0, {4 * word}(t0)':
            both('HAZ-100', at, stall(8, 10), 'b: ' + load, name=f'word {word}, which {load.split()[0]} reads, {at[:20]!r}')
    for word in 2, 5, 8, 18, 28, 68, 70, 219, 221:
        good('HAZ-100', STATE + f'a: sw a0, {4 * word}(t0)', 'b: ' + load, name=f'word {word}, which {load.split()[0]} does not read')
bad('HAZ-100', KEPT_STATE + 'a: sw a0, 24(t0)', 'b: ' + STORE, name='the address of the state from the stack')
good('HAZ-100', KEPT_STATE + 'a: sw a0, 112(t0)', 'b: ' + STORE, name='the address of the state from the stack')
good('HAZ-100', 'li t0, 0xffef0070\nbeqz a1, 1f\nli t0, 0xffef03f0\n1: a: sw a0, 0(t0)', 'b: ' + STORE, name='the word is added before the state is chosen')
# Each way gives another word. The checker knows both: 28 and 29 do not matter to vector code (VECTOR_READS in rules.py), 0 and 1 do.
good('HAZ-100', OTHER_STATE + 'a: sw a0, 112(t0)', 'b: ' + STORE, name='two different words, and neither matters')
bad('HAZ-100', OTHER_STATE + 'a: sw a0, 0(t0)', 'b: ' + STORE, name='two different words, and both matter')
bad('HAZ-100', 'li t0, 0xffef0000\nandi a1, a1, 0x3fc\nadd t0, t0, a1\na: sw a0, 0(t0)', 'b: ' + STORE, name='a word that is made as the program runs')
bad('HAZ-100', STATE + 'andi a1, a1, 0xc\nadd t0, t0, a1\na: sw a0, 16(t0)', 'b: ' + STORE, name='a word that is made as the program runs, in either state')
# The program picks the state and, on its own, one of two words. LLVM does that where GCC stores on each way. Words 28 and 29 do not matter to vector code, word 1 does.
PICK = 'li t1, 0x70\nbeqz a2, 3f\nli t1, %#x\n3: '
good('HAZ-100', STATE + PICK % 0x74 + 'add t0, t0, t1\na: sw a0, 0(t0)', 'b: ' + STORE, name='one of two words in either state')
bad('HAZ-100', STATE + PICK % 4 + 'add t0, t0, t1\na: sw a0, 0(t0)', 'b: ' + STORE, name='one of two words in either state, and one matters')
good('HAZ-100', 'li t0, 0xffef0000\n' + PICK % 0x74 + '4: mv t2, t1\nmv t1, t2\nbnez a3, 4b\nadd t0, t0, t1\na: sw a0, 0(t0)', 'b: ' + STORE, name='a loop hands the word on')
bad('HAZ-100', 'li t0, 0xffef0000\n' + PICK % 0x74 + '4: addi t1, t1, 4\nandi t1, t1, 0x7c\nbnez a3, 4b\nadd t0, t0, t1\na: sw a0, 0(t0)', 'b: ' + STORE, name='a loop counts the word up')
bad('HAZ-100', 'li t0, 0xffef0000\n' + PICK % 0x74 + 'beqz a3, 4f\nlw t1, 0(a4)\nandi t1, t1, 0x7c\n4: add t0, t0, t1\na: sw a0, 0(t0)', 'b: ' + STORE, name='one way loads the word from memory')
# The program puts the result of a comparison into the word that it pushes: `TT_RMWCIB0(4, on ? 4 : 0, 70)`. Only one bit of the word is not known then, and it is an RMWCIB0 of word 70 all the same.
COMPARED = 'li t0, 0xffef0118\nli t1, 0xffe40000\nli t2, %#x\nsnez a3, a2\nslli a3, a3, %d\nadd t2, t2, a3\n'
RMW = T['RMWCIB0'].encode(dict(Mask=4, CfgRegAddr=70))
both('HAZ-100', COMPARED % (RMW, 10) + 'a: sw a0, 0(t0)', stall(7, 10), 'b: sw t2, 0(t1)', name='one bit of the pushed word is a comparison')
good('HAZ-100', COMPARED % (RMW + 1, 10) + 'a: sw a0, 0(t0)', 'b: sw t2, 0(t1)', name='one bit of the pushed word is a comparison, and it changes another word')
CHOSEN = 'li t0, 0xffe40000\nli t2, %#x\nbeqz a1, 1f\nli t2, %#x\n1: '
WORDS = [T[n].encode(f) for n, f in (('SEMGET', dict(sem_sel=2)), ('SFPNOP', {}), ('NOP', {}))]
bad('HAZ-059', 'a: ' + UNP_A, CHOSEN % (WORDS[0], WORDS[2]) + 'b: sw t2, 0(t0)', name='one of two words is pushed, the first matters')
bad('HAZ-059', 'a: ' + UNP_A, CHOSEN % (WORDS[2], WORDS[0]) + 'b: sw t2, 0(t0)', name='one of two words is pushed, the second matters')
bad('HAZ-059', f'addi sp, sp, -16\nli t2, {WORDS[0]:#x}\nsw t2, 4(sp)\nli t2, {WORDS[2]:#x}\nsw t2, 8(sp)', 'a: ' + UNP_A,
    'li t0, 0xffe40000\nlw t2, 8(sp)\nbeqz a1, 1f\nlw t2, 4(sp)\n1: b: sw t2, 0(t0)', name='one of two words from the stack is pushed')
good('HAZ-059', 'a: ' + UNP_A, CHOSEN % (WORDS[1], WORDS[2]) + 'b: sw t2, 0(t0)', name='one of two words is pushed, none matters')
bad('HAZ-100', STATE + 'a: sw a0, 112(t0)', 'b: ' + UNP_A, name='an unpacker, which can read more')
both('HAZ-101', 'li t2, 0xffe00010\na: ttsetdmareg 0,1,0,8', SYNC, 'b: sw a0, 0(t2)', other=['li t2, 0xffe00010\na: ttsetdmareg 0,1,0,10', 'b: sw a0, 0(t2)'])
both('HAZ-102', 'li t2, 0xffe00010\na: ttsetdmareg 0,1,0,8', SYNC, 'b: lw a0, 0(t2)', other=['li t2, 0xffe00010\na: ttsetdmareg 0,1,0,10', 'b: lw a0, 0(t2)'])
both('HAZ-102', 'li t2, 0xffef0120\na: ttwrcfg 4,0,72', SYNC + '\nfence', 'b: lw a0, 0(t2)', name='configuration')


def mop(outer, inner, start='ttnop', end0='ttnop', end1='ttnop', loop='ttnop', loop1='ttnop', last_all=None, last=None):
    """Programs template 1 of the MOP Expander by RISC-V stores."""
    def word(text):
        m = re.match(r'(\w+) ?(.*)', text)
        i = next(x for x in T.values() if x.mnemonic == m[1])
        return i.encode({n: int(v.strip('L')) for n, v in zip(i.operands, m[2].split(',')) if v})
    v = [outer, inner] + [word(x) for x in (start, end0, end1, loop, loop1, last_all or loop, last or loop)]
    return 'li t3, 0xffb80000\n' + '\n'.join(f'li t4, {x:#x}\nsw t4, {4 * i}(t3)' for i, x in enumerate(v))


both('HAZ-103', mop(2, 2, loop='ttincrwc 0,0,0,0') + '\na: ttmop 1,0,0', 'li t0, 0xffe80008\nsw x0, 0(t0)\nlw t1, 0(t0)\nandi t1, t1, 0', 'b: sw x0, 8(t3)')

# Control flow. HAZ-004 stands for the rows that count instructions, HAZ-084 for those that need a STALLWAIT.
IADD = 'b: ' + I('SFPIADD', vd=1, vc=6)
SET, WR, WAIT = 'a: ttsetdmareg 0,1,0,8', 'b: ttwrcfg 4,0,72', stall(7, 0)
bad('HAZ-004', MAD, 'beqz a0, 1f', NOP, '1:', IADD, name='one side of a branch')
good('HAZ-004', MAD, 'beqz a0, 1f', NOP, 'j 2f', '1: sfpnop', '2:', IADD, name='both sides of a branch wait')
bad('HAZ-084', SET, 'beqz a0, 1f', WAIT, '1:', WR, name='one side of a branch')
bad('HAZ-004', '1:', IADD, NOP, MAD, 'addi a0, a0, -1', 'bnez a0, 1b', name='from the end of a loop to its start')
good('HAZ-004', '1:', IADD, NOP, MAD, NOP, 'addi a0, a0, -1', 'bnez a0, 1b', name='from the end of a loop to its start')
for wait in '', stall(6, 7):
    (good if wait else bad)('HAZ-060', '1: a: ' + UNP_A, wait, 'b: ' + MOVB2A, 'addi a0, a0, -1', 'bnez a0, 1b', name='the program starts at the head of a loop')
F = '.type f, @function\nf:\n%s\nret\n.type main, @function\nmain:\n%s\nret'
# A delay loop in a small function that also stores: each call is followed in a copy of its own (Program._own_copies), with its own number of turns.
DELAY = 'sw zero, -4(sp)\n1: ' + nops(8) + '\naddi a0, a0, -1\nbnez a0, 1b'
for how, turns in ('one call', (100,)), ('two calls', (100, 120)), ('two calls that wait together', (60, 60)):
    good('HAZ-030', F % (DELAY, 'a: ' + SEED + ''.join(f'\nli a0, {n}\njal f' for n in turns) + '\nb: ' + RAND), name=f'a delay loop in a function, {how}')
bad('HAZ-030', F % (DELAY, 'li a0, 100\njal f\na: ' + SEED + '\nli a0, 50\njal f\nb: ' + RAND), name='a delay loop in a function, the call behind the seed is too short')
bad('HAZ-004', F % (IADD, MAD + '\ncall f'), name='into a call')
bad('HAZ-004', F % (MAD, 'call f\n' + IADD), name='out of a call')
good('HAZ-004', F % (NOP, 'sfpmad L1,L2,L3,L4,0\ncall f\nsfpnop\ncall f\n' + IADD), name='a call returns to its own caller')
bad('HAZ-084', F % (WR, SET + '\ncall f'), name='into a call')
good('HAZ-084', F % (WAIT, SET + '\ncall f\n' + WR), name='the callee waits')
PUSH = 'li t0, 0xffe40000\nli t4, %#x\n%s: sw t4, 0(t0)'
bad('HAZ-004', MAD, PUSH % (T['SFPIADD'].encode(dict(vd=1, vc=6)), 'b'), name='second pushed by a store')
bad('HAZ-084', PUSH % (T['SETDMAREG'].encode(dict(Payload_SigSel=1, RegIndex16b=8)), 'a'), WR, name='first pushed by a store')
# An object file has relocations instead of addresses. The store pushes an instruction, whatever is in t4 (found by S2). With a known word that is a wait where any
# instruction is one, and none for a late result. A word that is not known is none anywhere: it can be a MOP that issues nothing.
TO = {'lui': 'lui t0, %%hi(%s)\n%s sw t4, %%lo(%s)(t0)', 'auipc': '9: auipc t0, %%pcrel_hi(%s)\n%s sw t4, %%pcrel_lo(9b)(t0)'}
SWAP = 'b: ' + I('SFPSWAP', vd=1, vc=6, mod1=1)
for form, code in TO.items():
    def to(symbol, label=''):
        return code % ((symbol, label, symbol) if form == 'lui' else (symbol, label))
    good('HAZ-080', 'a: ttwrcfg 4,0,72', 'li t4, %#x' % T['NOP'].encode({}), to('__instrn_buffer'), 'b: ' + UNP_A, name=f'object file, pushed NOP between, {form}')
    bad('HAZ-080', 'a: ttwrcfg 4,0,72', to('__instrn_buffer'), 'b: ' + UNP_A, name=f'object file, run-time instruction between, {form}')
    bad('HAZ-010', MAD, to('__instrn_buffer'), SWAP, name=f'object file, run-time instruction between, {form}')
    bad('HAZ-004', MAD, 'li t4, %#x' % T['SFPIADD'].encode(dict(vd=1, vc=6)), to('__instrn_buffer', 'b:'), name=f'object file, second pushed by a store, {form}')
    bad('HAZ-010', MAD, to('elsewhere'), SWAP, name=f'object file, store to an unknown symbol between, {form}', limit='uses of elsewhere')
bad('HAZ-010', MAD, 'lui t0, %hi(here)', 'sw t4, %lo(here)(t0)', SWAP, '.data', 'here: .word 0', '.text', name='object file, store to its own variable between')
SAVED = 'addi sp, sp, -16\nli t0, 0xffe80004\nsw t0, 4(sp)\nli t0, 0\nli t2, 0xffe00010\na: ttsetdmareg 0,1,0,8\nlw t5, 4(sp)\n%s\nb: sw a0, 0(t2)'
good('HAZ-101', SAVED % 'sw x0, 0(t5)\nlw t1, 0(t5)\nandi t1, t1, 0', name='the address comes from the stack')
bad('HAZ-101', SAVED % 'nop', name='the address comes from the stack')
# An instruction word with a field that only the running program knows, of which a part comes from the stack. LLVM joins the parts with `or`, GCC
# with `add`. The opcode is known all the same (found in V4b's softmax, where STALLWAIT holds such a word until the packer has finished).
PARTS = 'addi sp, sp, -16\nli t0, 0xffe40000\nandi t1, a0, 1\n%s\nsw t1, 4(sp)\nli t1, 0\n%s\nlw t3, 4(sp)\n%s\n%s sw t3, 0(t0)\n%s'
for join in 'or', 'add':
    for name, before, behind in [('the run-time field is saved', '', f'li t2, %#x\n{join} t3, t3, t2'), ('the whole word is saved', f'li t2, %#x\n{join} t1, t1, t2', '')]:
        word = lambda n: [x % T[n].encode({}) if x else '' for x in (before, behind)]
        (u, v), (y, z) = word('UNPACR'), word('MOVD2A')
        bad('HAZ-042', PARTS % (u, 'nop', v, 'a:', 'b: ' + STORE), name=f'{join}, {name}')
        good('HAZ-042', PARTS % (u, 'nop', v, '', stall(8, 1) + '\n' + STORE), name=f'{join}, {name}')
        good('HAZ-059', PARTS % (y, f'{PACR}\n{stall(6, 3)}', z, '', 'ttsemget 2'), name=f'{join}, {name}, and STALLWAIT holds it')
        bad('HAZ-059', PARTS % (y, f'a: {PACR}', z, '', 'b: ttsemget 2'), name=f'{join}, {name}, and nothing holds it')
TWO = 'addi sp, sp, -16\nli t0, 0xffe40000\nli t1, %#x\nsw t1, 4(sp)\nbeqz a0, 1f\nli t1, %#x\nsw t1, 4(sp)\n1: lw t3, 4(sp)\n%s sw t3, 0(t0)\n%s'
UNPACK, OTHER = T['UNPACR'].encode({}), T['UNPACR'].encode(dict(Last=1))
bad('HAZ-042', TWO % (UNPACK, OTHER, 'a:', 'b: ' + STORE), name='two words in one stack slot, with the same opcode')
good('HAZ-042', TWO % (UNPACK, OTHER, '', stall(8, 1) + '\n' + STORE), name='two words in one stack slot, with the same opcode')
bad('HAZ-004', 'ttreplay 0,2,0,1', MAD, NOP, 'ttreplay 0,1,0,0', IADD, name='REPLAY ends with the first', limit=UNPLAYED)
bad('HAZ-004', 'ttreplay 0,2,0,1', NOP, MAD, 'ttreplay 0,2,0,0', IADD, name='REPLAY ends with the first, second slot')
good('HAZ-004', 'ttreplay 0,2,0,1', MAD, NOP, 'ttreplay 0,2,0,0', IADD, name='the recorded wait is replayed')
good('HAZ-004', 'ttreplay 0,1,0,1', MAD, IADD, name='recorded without being run', limit=UNPLAYED)
bad('HAZ-004', 'ttreplay 0,1,1,1', MAD, IADD, name='recorded and run')
bad('HAZ-004', 'ttreplay 0,2,0,1', IADD, MAD, 'ttreplay 0,2,0,0', 'ttreplay 0,2,0,0', name='from one REPLAY to the next')
# A recording that no REPLAY is seen to play, because the word or the template that plays it cannot be read, or nothing here plays it. Its instructions
# are judged as if they were issued once from the first to the last. If a REPLAY that can be read plays all of it, that alone counts, and no limit is said.
PUSHED = 'li t0, 0xffe40000\nsw a0, 0(t0)'
KNOWN = 'ttreplay 0,%d,0,0'
for name, player in [('MOP without its configuration', 'ttmop 1,0,0'), ('MOP with a template that is not known', mop(1, 1, loop='ttreplay 0,4,0,0') + '\nsw a0, 0x1c(t3)\nttmop 1,0,0'),
                     ('a word that is not known', PUSHED), ('nothing', '')]:
    say = lambda x: f'recording played by {name}, {x}'
    bad('HAZ-004', 'ttreplay 0,4,0,1', MAD, IADD, NOP, NOP, player, name=say('pair at its start'), limit=UNPLAYED)
    bad('HAZ-004', 'ttreplay 0,4,0,1', NOP, NOP, MAD, IADD, player, name=say('pair at its end'), limit=UNPLAYED)
    good('HAZ-004', 'ttreplay 0,4,0,1', MAD, NOP, IADD, NOP, player, name=say('with a wait'), limit=UNPLAYED)
    bad('HAZ-042', 'ttreplay 0,2,0,1', 'a: ' + UNP_DST, 'b: ' + STORE, player, name=say('UNPACR and SFPSTORE'), limit=UNPLAYED)
    good('HAZ-042', 'ttreplay 0,3,0,1', UNP_DST, stall(8, 1), STORE, player, name=say('UNPACR, STALLWAIT and SFPSTORE'), limit=UNPLAYED)
bad('HAZ-004', 'ttreplay 0,4,0,1', NOP, NOP, MAD, IADD, KNOWN % 2, name='recording of which only the first half is played, pair in the rest', limit=UNPLAYED)
bad('HAZ-004', 'ttreplay 0,3,0,1', NOP, MAD, IADD, KNOWN % 2, name='recording of which only the first half is played, pair over its end', limit=UNPLAYED)
good('HAZ-004', 'ttreplay 0,4,0,1', MAD, NOP, IADD, NOP, KNOWN % 2, name='recording of which only the first half is played, with a wait', limit=UNPLAYED)
good('HAZ-004', 'ttreplay 0,4,0,1', MAD, NOP, IADD, NOP, KNOWN % 4, PUSHED, name='recording that a known REPLAY plays, and a word that is not known')
bad('HAZ-004', 'ttreplay 0,4,0,1', NOP, NOP, MAD, IADD, KNOWN % 4, PUSHED, name='recording that a known REPLAY plays, and a word that is not known')
good('HAZ-004', 'ttreplay 0,2,0,1', MAD, IADD, KNOWN % 1, NOP, 'ttreplay 1,1,0,0', name='each half is played alone, so the pair inside never is')
# Something that is not known does not count as an instruction where a row asks for one or three of any kind. A slot of the replay buffer that is not known does.
for name, word in ('a word that is not known', PUSHED), ('a MOP without its configuration', 'ttmop 1,0,0'):
    bad('HAZ-080', 'a: ttwrcfg 4,0,72', word, 'b: ' + UNP_A, name=f'{name} between')
    good('HAZ-080', 'a: ttwrcfg 4,0,72', word, 'ttnop', 'b: ' + UNP_A, name=f'{name} and NOP between')
    bad('HAZ-047', 'a: ' + MVMUL, nops(1), word, nops(1), 'b: ' + I('SFPLOAD', vd=1), name=f'{name} and two instructions between')
    bad('HAZ-048', 'sfpmad L1,L2,L3,L4,0\na: ' + STORE, word, 'b: ' + MVMUL, name=f'{name} behind the held store')
    bad('HAZ-049', OTHERS[0] + '\na: ' + STORE, word, 'b: ' + MVMUL, name=f'{name} behind the held store')
good('HAZ-080', 'a: ttwrcfg 4,0,72', KNOWN % 1, 'b: ' + UNP_A, name='a slot that is not known between')
FORK = 'beqz a0, 1f\n%s\nj 2f\n1: ttnop\n2:'
for wait in [], [NOP]:
    (good if wait else bad)('HAZ-004', f'ttreplay 0,{26 + len(wait)},0,1', *[FORK % NOP] * 24, FORK % MAD, *wait, IADD,
                            f'ttreplay 0,{26 + len(wait)},0,0', name='REPLAY of code that branched 25 times while recording')
bad('HAZ-004', mop(2, 4, loop='sfpmad L1,L2,L3,L4,0'), 'a: ttmop 1,0,0', IADD, name='MOP ends with the first')
good('HAZ-004', mop(2, 4, loop='sfpmad L1,L2,L3,L4,0', end0='sfpnop'), 'a: ttmop 1,0,0', IADD, name='MOP ends with a wait')
# Its instructions are known without the inner count, which a kernel often takes from a run-time value.
bad('HAZ-004', mop(2, 4, loop='sfpmad L1,L2,L3,L4,0'), 'sw a0, 4(t3)', 'a: ttmop 1,0,0', IADD, name='MOP with a run-time inner count ends with the first')
good('HAZ-004', mop(2, 4, loop='sfpmad L1,L2,L3,L4,0', end0='sfpnop'), 'sw a0, 4(t3)', 'a: ttmop 1,0,0', IADD, name='MOP with a run-time inner count ends with a wait')
bad('HAZ-004', mop(3, 1, loop='sfpiadd L1,L6,0,0', last_all='sfpnop', end0='sfpmad L1,L2,L3,L4,0'), 'a: b: ttmop 1,0,0', name='from one outer iteration to the next')
bad('HAZ-004', mop(1, 2, loop='sfpiadd L1,L6,0,0', loop1='sfpmad L1,L2,L3,L4,0', last_all='sfpnop'), 'a: b: ttmop 1,0,0', name='alternating loop instructions')
bad('HAZ-004', 'ttreplay 4,1,0,1', MAD, mop(1, 2, loop='ttreplay 4,1,0,0'), 'ttmop 1,0,0', IADD, name='REPLAY inside a MOP')
# One of two words for the MOP, stored once. Both have bits in common that are no instruction, so the checker has to know the two.
def one_of(at, *words):
    x, y = (int(re.search(r'li t4, (\w+)\nsw t4, %d\(t3\)' % (4 * at), mop(1, 1, **{'end0': w}))[1], 0) for w in words)
    return f'li t4, {x:#x}\nbeqz a1, 1f\nli t4, {y:#x}\n1: '
bad('HAZ-004', mop(1, 1, loop='ttnop'), one_of(3, 'sfpmad L1,L2,L3,L4,0', 'ttincrwc 0,0,0,0') + 'sw t4, 12(t3)', 'a: ttmop 1,0,0', IADD, name='one of two words for the MOP, one is the first')
good('HAZ-004', mop(1, 1, loop='ttnop'), one_of(3, 'sfpnop', 'ttincrwc 0,0,0,0') + 'sw t4, 12(t3)', 'a: ttmop 1,0,0', IADD, name='one of two words for the MOP, none is the first')
RECORDED = 'ttreplay 4,3,0,1\n' + MAD + '\nsfpnop\nsfpnop\n' + mop(1, 1, loop='ttnop')      # slot 4 writes L1, 5 and 6 wait
bad('HAZ-004', RECORDED, one_of(3, 'ttreplay 4,1,0,0', 'ttreplay 4,2,0,0') + 'sw t4, 12(t3)', 'ttmop 1,0,0', IADD, name='the MOP plays one of two lengths, one without the wait', limit=UNPLAYED)
good('HAZ-004', RECORDED, one_of(3, 'ttreplay 4,3,0,0', 'ttreplay 4,2,0,0') + 'sw t4, 12(t3)', 'ttmop 1,0,0', IADD, name='the MOP plays one of two lengths, both with the wait')
# 12 slots with one of two contents each: 4,096 ways to play them, more than the checker follows one by one.
def slots(content):
    return '\n'.join(f'srli t1, a1, {i}\nandi t1, t1, 1\nbeqz t1, 1f\nttreplay {i},1,0,1\n{x}\nj 2f\n1: ttreplay {i},1,0,1\n{y}\n2:' for i, (x, y) in enumerate(content))
QUIET = 'ttincrwc 0,0,0,0', 'ttincrwc 0,0,0,1'
bad('HAZ-004', slots([QUIET] * 11 + [(MAD, 'sfpnop')]) + ' ttreplay 0,12,0,0', IADD, name='12 recordings with two contents each, the last ends with the first')
bad('HAZ-004', slots([QUIET] * 5 + [(MAD, 'sfpnop'), ('sfpnop', IADD)] + [QUIET] * 5) + ' ttreplay 0,12,0,0', name='12 recordings with two contents each, the pair inside')
good('HAZ-004', slots([QUIET] * 10 + [(MAD, 'sfpnop'), ('sfpnop', 'sfpnop')]) + ' ttreplay 0,12,0,0', IADD, name='12 recordings with two contents each, the wait in every way')
# The same from a MOP that plays the slots or, in its other configuration, something harmless
for x, y in ('ttreplay 0,12,0,0', 'ttincrwc 0,0,0,0'), ('ttincrwc 0,0,0,0', 'ttreplay 0,12,0,0'):
    bad('HAZ-004', slots([QUIET] * 11 + [(MAD, 'sfpnop')]), mop(1, 1, loop='ttnop'), one_of(3, x, y) + 'sw t4, 12(t3)', 'ttmop 1,0,0', IADD, name=f'the MOP plays 12 recordings with two contents each or not, {x[:8]} first')
    good('HAZ-004', slots([QUIET] * 10 + [(MAD, 'sfpnop'), ('sfpnop', 'sfpnop')]), mop(1, 1, loop='ttnop'), one_of(3, x, y) + 'sw t4, 12(t3)', 'ttmop 1,0,0', IADD,
         name=f'the MOP plays 12 recordings with two contents each or not, with the wait, {x[:8]} first')

# Calls through t0: GCC's and LLVM's -msave-restore enter a function so, and leave it by a jump to __riscv_restore_N. The pair lies behind the entry.
SAVE = """jal t0, 5f
%s
%s
%s
j 6f
.globl other
other: jal t0, 5f
j 6f
5: addi sp, sp, -16
sw s0, 8(sp)
sw ra, 12(sp)
jr t0
6: lw s0, 8(sp)
lw ra, 12(sp)
addi sp, sp, 16
ret
.type other, @function"""
bad('HAZ-004', SAVE % (MAD, '', IADD), name='behind a call through t0')
good('HAZ-004', SAVE % (MAD, NOP, IADD), name='behind a call through t0')
bad('HAZ-004', f'jal 1f\n{IADD}\nebreak\n1: ' + SAVE % ('nop', '', MAD), name='the function returns by a jump to the restore')
good('HAZ-004', f'jal 1f\n{IADD}\nebreak\n1: ' + SAVE % ('nop', NOP, 'sfpmad L1,L2,L3,L4,0\n' + NOP), name='the function returns by a jump to the restore')
# What a function called through t0 leaves alone stays known: here the address of the instruction buffer and a word in argument registers.
KEPT = 'li a0, 0xffe40000\nli a1, %#x\n' % UNPACK + SAVE
bad('HAZ-042', KEPT % ('a: sw a1, 0(a0)', '', 'b: ' + STORE), name='arguments behind a call through t0')
good('HAZ-042', KEPT % ('sw a1, 0(a0)', stall(8, 1), STORE), name='arguments behind a call through t0')
# tt-lab's wait_tensix(mask): the mask comes from the caller, and LLVM keeps the function where GCC puts it into each caller. Each call counts with its own mask.
WAIT = f"""%s
li a0, %d
%s
j 3f
.type other, @function
other: li a0, %d
jal wait
ret
.type last, @function
last: j wait
.type wait, @function
wait: li a1, {T['STALLWAIT'].encode(dict(stall_res=1 << 8)):#x}
or a0, a0, a1
li a1, 0xffe40000
sw a0, 0(a1)
%s
.type rest, @function
rest: ret
3: %s"""
for how, call in ('by a call', 'jal wait'), ('by the last jump of a function', 'jal last'):
    bad('HAZ-042', WAIT % ('a: ' + UNP_DST, 1 << 3, call, 1 << 1, 'ret', 'b: ' + STORE), name=f'a wait for the unit that the caller names, reached {how}')
    good('HAZ-042', WAIT % (UNP_DST, 1 << 1, call, 1 << 3, 'ret', STORE), name=f'a wait for the unit that the caller names, reached {how}')
bad('HAZ-042', WAIT % ('a: ' + UNP_DST, 1 << 1, 'mv a0, a5\njal wait', 1 << 1, 'ret', 'b: ' + STORE), name='a wait for a unit that nobody knows')
bad('HAZ-042', WAIT % (UNP_DST, 1 << 1, 'jal wait', 1 << 3, 'a: ' + UNP_DST + '\nret', 'b: ' + STORE), name='the first of the pair behind the wait, in the function')

# Jump tables. The second instruction stands in the last case, so the pair shows only if the whole table is read.
TABLE = """%s
4: %s
3: j 9f
1: ttnop
j 9f
2: %s
9: nop
.section .rodata
.balign 4
%s
.text"""
FORMS = {
    # LLVM until tensix bb30de700: addresses
    'of addresses': ('li a1, 3\nbltu a1, a0, 3f\nlui a1, %hi(7f)\naddi a1, a1, %lo(7f)\nsh2add a0, a0, a1\nlw a0, 0(a0)', 'jr a0', '7: .word 1b, 1b, 3b, 2b'),
    # LLVM from B2's 58f922887 on: distances from the function
    'of distances from the function': ('8: li a1, 3\nbltu a1, a0, 3f\nlui a1, %hi(7f)\naddi a1, a1, %lo(7f)\nsh2add a0, a0, a1\nlw a0, 0(a0)\nlui a2, %hi(8b)\naddi a2, a2, %lo(8b)\nadd a0, a2, a0',
                                       'jr a0', '7: .word 1b - 8b, 1b - 8b, 3b - 8b, 2b - 8b'),
    # GCC: distances from a label, the comparison jumps to the table's code, and the code between is mixed with other instructions
    'of distances from a label': ('li a5, 4\nbgtu a5, a0, 8f\nj 3f\n8: lui a5, %hi(7f)\naddi a5, a5, %lo(7f)\nlui a4, %hi(8b)\nsh2add a0, a0, a5\nlw a5, 0(a0)\naddi a4, a4, %lo(8b)\naddi sp, sp, -16\nadd a5, a5, a4\nsw ra, 12(sp)',
                                  'jr a5', '7: .word 1b - 8b, 1b - 8b, 3b - 8b, 2b - 8b'),
    'whose index is masked': ('andi a0, a0, 3\nlui a1, %hi(7f)\naddi a1, a1, %lo(7f)\nslli a0, a0, 2\nadd a0, a0, a1\nlw a0, 0(a0)', 'jr a0', '7: .word 1b, 1b, 3b, 2b\n.word 0x12345678'),
    'that no comparison guards': ('lui a1, %hi(7f)\naddi a1, a1, %lo(7f)\nsh2add a0, a0, a1\nlw a0, 0(a0)', 'jr a0', '7: .word 1b, 1b, 3b, 2b, 0'),
}
for name, (load, jump, words) in FORMS.items():
    bad('HAZ-004', TABLE % (load + '\n' + MAD, jump, IADD, words), name=f'jump table {name}')
    good('HAZ-004', TABLE % (load + '\n' + MAD + '\n' + NOP, jump, IADD, words), name=f'jump table {name}')
# The index is a word of an array on the stack that was cleared and then filled through a pointer: every case can come, not only the first.
ARRAY = 'addi sp, sp, -32\nsw x0, 16(sp)\nsw x0, 20(sp)\naddi a3, sp, 16\nsw a0, 0(a3)\nsw a1, 4(a3)\nlw a0, 16(sp)\n'
LOAD, JUMP, WORDS = FORMS['of addresses']
bad('HAZ-004', TABLE % (ARRAY + LOAD + '\n' + MAD, JUMP, IADD, WORDS), name='jump table, the index comes from an array on the stack')
good('HAZ-004', TABLE % (ARRAY + LOAD + '\n' + MAD + '\n' + NOP, JUMP, IADD, WORDS), name='jump table, the index comes from an array on the stack')
# flw to fs1 has the number of s1 in its word. The address of the table stays known.
FLOAT = '.option arch, +f\n' + LOAD.replace('a1, a1, %lo', 's1, a1, %lo').replace('a0, a0, a1', 'a0, a0, s1').replace('sh2add', 'flw fs1, 0(a2)\nsh2add')
bad('HAZ-004', TABLE % (FLOAT + '\n' + MAD, JUMP, IADD, WORDS), name='jump table, a floating-point load before it')
good('HAZ-004', TABLE % (FLOAT + '\n' + MAD + '\n' + NOP, JUMP, IADD, WORDS), name='jump table, a floating-point load before it')
# fsw writes over an instruction word that lies on the stack.
OVER = '.option arch, +f\naddi sp, sp, -16\nli t0, 0xffe40000\nli t1, %#x\nsw t1, 4(sp)\n%s\nlw t3, 4(sp)\n%s sw t3, 0(t0)\n%s'
bad('HAZ-042', OVER % (UNPACK, 'fsw fa5, 8(sp)', 'a:', 'b: ' + STORE), name='fsw beside a word on the stack')
good('HAZ-042', OVER % (UNPACK, 'fsw fa5, 4(sp)', '', STORE), name='fsw over a word on the stack')
# LLVM in a kernel: the table lies at a distance from gp, which the firmware has set to __global_pointer$ (`addi a2, gp, 0x48c` in cq_prefetch).
GP, GP_WORDS = 'li a1, 3\nbltu a1, a0, 3f\naddi a1, gp, 8\nsh2add a0, a0, a1\nlw a0, 0(a0)', '.globl __global_pointer$\n__global_pointer$: .word 0, 0\n7: .word 1b, 1b, 3b, 2b'
SET_GP = 'lui gp, %hi(6f)\naddi gp, gp, %lo(6f)\n'
for name, load, words in (('behind gp, which the firmware has set', GP, GP_WORDS), ('behind gp, which the program sets itself', SET_GP + GP, GP_WORDS.replace('.word 0, 0', '6: .word 0, 0'))):
    bad('HAZ-004', TABLE % (load + '\n' + MAD, 'jr a0', IADD, words), name=f'jump table {name}')
    good('HAZ-004', TABLE % (load + '\n' + MAD + '\n' + NOP, 'jr a0', IADD, words), name=f'jump table {name}')
UNREAD = [('indirect jumps', TABLE % ('addi gp, gp, 4\n' + GP, 'jr a0', 'ttnop', GP_WORDS), 'a table behind a gp that the program changes'),
          ('indirect jumps', TABLE % (GP, 'jr a0', 'ttnop\nmv gp, a0', GP_WORDS), 'a table behind a gp that the program changes later'),
          ('indirect jumps', TABLE % (GP, 'jr a0', 'ttnop', GP_WORDS.replace('__global_pointer$', '__other_pointer$')), 'a table behind gp without __global_pointer$'),
          ('indirect jumps', TABLE % (GP, 'jr a0', 'ttnop\n.weak __global_pointer$\nlla a1, __global_pointer$', GP_WORDS.replace('__global_pointer$', '__other_pointer$')), 'a table behind gp, and __global_pointer$ is used but not defined'),
          ('indirect jumps', TABLE % ('lw a0, 0(a0)', 'jr a0', 'ttnop', ''), 'a jump to an address from the caller'),
          ('indirect jumps', TABLE % ('li a1, 4\nbltu a1, a0, 3f\nlui a1, %hi(7f)\naddi a1, a1, %lo(7f)\nsh2add a0, a0, a1\nlw a0, 0(a0)', 'jr a0', 'ttnop', '7: .word 1b, 1b, 3b, 2b, 1'), 'a table with an entry that is no address in the code'),
          ('jump tables whose length no comparison says', TABLE % (*FORMS['that no comparison guards'][:2], 'ttnop', FORMS['that no comparison guards'][2]), 'a table that no comparison guards')]


# A function called while a REPLAY records. What it pushes is recorded, and not issued. F is (function, main).
LAST = NOP + '\n' + MAD                                           # the function: the first of the pair is its last instruction
PLAYED = 'ttreplay 0,2,0,0\n'
good('HAZ-004', F % (LAST, f'ttreplay 0,2,0,1\ncall f\n{IADD}\n{PLAYED}{NOP}'), name='recorded through a call, and not issued in front of what follows')
bad('HAZ-004', F % (LAST, f'ttreplay 0,2,0,1\ncall f\n{NOP}\n{PLAYED}{IADD}'), name='recorded through a call, and played')
good('HAZ-004', F % (LAST, f'ttreplay 0,2,0,1\ncall f\n{NOP}\n{PLAYED}{NOP}\n{IADD}'), name='recorded through a call, and played')
bad('HAZ-004', F % (LAST, f'ttreplay 0,1,0,1\ncall f\n{IADD}'), name='the recording ends inside the function', limit=UNPLAYED)
good('HAZ-004', F % (LAST + '\n' + NOP, f'ttreplay 0,1,0,1\ncall f\n{IADD}'), name='the recording ends inside the function', limit=UNPLAYED)
bad('HAZ-004', F % (LAST, f'ttreplay 0,3,0,1\ncall f\n{IADD}\n{NOP}\nttreplay 0,3,0,0'), name='the recording goes on behind the function')
good('HAZ-004', F % (LAST, f'ttreplay 0,4,0,1\ncall f\n{NOP}\n{IADD}\n{NOP}\nttreplay 0,4,0,0'), name='the recording goes on behind the function')
bad('HAZ-004', F % (LAST, f'ttreplay 0,2,1,1\ncall f\n{IADD}'), name='recorded through a call and executed at once')
# Behind the first call the second of the pair is issued, but there the first was only recorded. Behind the other call it is issued, and a wait follows.
good('HAZ-004', F % (LAST, f'ttreplay 0,2,0,1\ncall f\n{IADD}\ncall f\n{NOP}'), name='called while recording and outside, each returns to its own caller', limit=UNPLAYED)
bad('HAZ-004', F % (LAST, f'ttreplay 0,2,0,1\ncall f\n{NOP}\ncall f\n{IADD}'), name='called while recording and outside, the pair is outside', limit=UNPLAYED)
# The rest of the function runs behind the recording. It must return behind the call that recorded, and not behind the other.
good('HAZ-004', F % (LAST, f'ttreplay 0,1,0,1\ncall f\n{NOP}\nttreplay 4,2,0,1\ncall f\n{IADD}'), name='the rest of the function returns to the call that recorded', limit=UNPLAYED)
TWO = '.type g, @function\ng:\n%s\nret\n' + F                   # f calls g
SAVED = 'addi sp, sp, -16\nsw ra, 12(sp)\n%s\nlw ra, 12(sp)\naddi sp, sp, 16'
bad('HAZ-004', TWO % (MAD, SAVED % (NOP + '\ncall g'), f'ttreplay 0,2,0,1\ncall f\n{NOP}\n{PLAYED}{IADD}'), name='recorded through two calls, and played')
good('HAZ-004', TWO % (MAD, SAVED % (NOP + '\ncall g'), f'ttreplay 0,2,0,1\ncall f\n{IADD}\n{PLAYED}{NOP}'), name='recorded through two calls, and not issued in front of what follows')
bad('HAZ-004', TWO % (MAD, SAVED % (NOP + '\ncall g'), f'ttreplay 0,1,0,1\ncall f\n{IADD}'), name='the recording ends in front of the second call', limit=UNPLAYED)
# Two ways into the function with another number of instructions before each.
bad('HAZ-004', F % (LAST, f'ttreplay 0,3,0,1\nbeqz a0, 1f\n{NOP}\n1: call f\n{NOP}\nttreplay 0,3,0,0\n{IADD}'), name='one way into the recorded function is longer')

# A loop fills the recording. It has as many turns as its registers say: 31 for 31 instructions in tt-lab's trisc1_pf. What the program pushes behind the loop is recorded only if the loop is
# shorter than the recording, or if nobody knows how long it is.
FILL = '%s\nttreplay 0,%d,0,1\n1: %s\n%s\n%s\n' + NOP + '\nttreplay 0,%d,0,0\n' + IADD
UP, DOWN = ('li a1, 3\nli a2, 0', 'addi a2, a2, 1\nbne a2, a1, 1b'), ('li a2, 3', 'addi a2, a2, -1\nbnez a2, 1b')
for way, (first, turn) in (('up', UP), ('down', DOWN)):
    good('HAZ-004', FILL % (first, 3, NOP, turn, MAD, 3), name=f'a loop counts {way} and fills the recording')
    bad('HAZ-004', FILL % (first, 4, NOP, turn, MAD, 4), name=f'a loop counts {way} and is one turn too short')
bad('HAZ-004', FILL % ('li a2, 0', 3, NOP, UP[1], MAD, 3), name='a loop fills the recording up to a number from the caller')
EVEN = f'andi a3, a2, 1\nbeqz a3, 2f\n{NOP}\nj 3f\n2: {NOP}\n3:'
good('HAZ-004', FILL % (UP[0], 3, EVEN, UP[1], MAD, 3), name='a loop with two ways in each turn fills the recording')
CALLED = SAVED % 'li s1, 3\n%s'
good('HAZ-004', F % (NOP, CALLED % (FILL % ('', 3, 'call f', 'addi s1, s1, -1\nbnez s1, 1b', MAD, 3))), name='a loop over a call fills the recording')
bad('HAZ-004', F % (NOP, CALLED % (FILL % ('', 4, 'call f', 'addi s1, s1, -1\nbnez s1, 1b', MAD, 4))), name='a loop over a call is one turn too short')
bad('HAZ-004', FILL % ('li t1, 1', 2, f'jalr a3\n{NOP}\nbnez t1, 2f', '', MAD + '\n2:', 2), name='a function that nobody knows changes a register while recording')

# A chain of eight functions with two calls of the next one in each: 128 ways in. They are followed together, by the number of instructions recorded before each.
CHAIN = '\n'.join('.type h%d, @function\nh%d:\n%s\nret' % (i, i, SAVED % f'bnez a0, 1f\ncall h{i + 1}\nj 2f\n1: call h{i + 1}\n2:') for i in range(7)) + '\n.type h7, @function\nh7:\n' + LAST + '\nret\n.type main, @function\nmain:\n%s\nret'
bad('HAZ-004', CHAIN % f'ttreplay 0,2,0,1\ncall h0\n{NOP}\n{PLAYED}{IADD}', name='recorded through eight calls with two ways into each, and played')
good('HAZ-004', CHAIN % f'ttreplay 0,2,0,1\ncall h0\n{NOP}\n{PLAYED}{NOP}\n{IADD}', name='recorded through eight calls with two ways into each, and played')
good('HAZ-004', CHAIN % f'ttreplay 0,2,0,1\ncall h0\n{IADD}\n{PLAYED}{NOP}', name='recorded through eight calls with two ways into each, and not issued in front of what follows')
bad('HAZ-004', CHAIN % f'ttreplay 0,1,0,1\ncall h0\n{IADD}', name='the recording ends eight calls deep', limit=UNPLAYED)
good('HAZ-004', CHAIN % f'ttreplay 0,1,0,1\ncall h0\n{NOP}\n{IADD}', name='the recording ends eight calls deep', limit=UNPLAYED)
bad('HAZ-004', CHAIN % f'ttreplay 0,4,0,1\ncall h0\n{IADD}\n{NOP}\nttreplay 0,4,0,0', name='the recording goes on behind eight calls')

# A recording of 3 or of 6 instructions, and behind it a branch between 3 and 6. If both have the same condition no program has 3 with the code of 6. Then a would be issued directly in front of b,
# while in truth it is recorded. If the condition can have changed between the two, or if it is another one, a program can do just that.
def lengths(choose, branch, between='', behind=IADD):
    """choose: jumps to 1 for 3. branch: jumps to 3 for the code of 3."""
    three, six = (f'{T["REPLAY"].encode(dict(len=n, load_mode=1)):#x}' for n in (3, 6))
    return f'li t0, 0xffe40000\nli t1, {three}\n{choose}\nli t1, {six}\n1: sw t1, 0(t0)\n{between}\n{branch}\n{nops(5)}\n{MAD}\nj 4f\n3: {nops(3)}\n4: {behind}'
SAME, OTHER = 'beqz a0, 1f', 'beqz a0, 3f'
for how, text in (('the same branch twice', lengths(SAME, OTHER)),
                  ('the second branch is the reverse of the first', lengths(SAME, 'bnez a0, 5f\nj 3f\n5: ')),
                  ('the registers of the comparison in the other order', lengths('beq a0, a1, 1f', 'beq a1, a0, 3f')),
                  ('less than, and its reverse', lengths('blt a0, a1, 1f', 'bge a0, a1, 5f\nj 3f\n5: ')),
                  ('a REPLAY of its own on each way', f'{SAME}\nttreplay 0,6,0,1\nj 2f\n1: ttreplay 0,3,0,1\n2: {OTHER}\n{nops(5)}\n{MAD}\nj 4f\n3: {nops(3)}\n4: {IADD}'),
                  ('another register is written between', lengths(SAME, OTHER, 'lw a3, 0(a2)')),
                  ('a call between, and it has to keep the register', F % ('addi a0, a0, 1', lengths('beqz s1, 1f', 'beqz s1, 3f', 'call f')))):
    good('HAZ-004', text, name='two lengths and two codes, one condition: ' + how, limit=UNPLAYED)
for how, text in (('another register', lengths(SAME, 'beqz a1, 3f')),
                  ('another comparison', lengths('blt a0, a1, 1f', 'bltu a0, a1, 3f')),
                  ('the registers of less than in the other order', lengths('blt a0, a1, 1f', 'blt a1, a0, 3f')),
                  ('the register is written between', lengths(SAME, OTHER, 'lw a0, 0(a2)')),
                  ('the register is written on one of two ways between', lengths(SAME, OTHER, 'beqz a3, 6f\nlw a0, 0(a2)\n6:')),
                  ('the register is written before the store', lengths(SAME, OTHER).replace('1: sw', '1: lw a0, 0(a2)\nsw')),
                  ('a call between can write the register', F % ('addi a0, a0, 1', lengths(SAME, OTHER, 'call f'))),
                  ('the word also comes from a way without the condition', lengths(f'beqz a3, 1f\n{SAME}', OTHER)),
                  ('the code of 3 comes with the length of 6', lengths(SAME, 'bnez a0, 3f'))):
    bad('HAZ-004', text, name='two lengths and two codes: ' + how, limit=UNPLAYED)

# A branch with two known registers goes one way. memset with a known length, inlined or called with nothing else, holds such branches.
for branch, jumps in (('bgeu t1, a2', (15, 8)), ('bltu t1, a2', (15, 80)), ('blt t1, a2', (-1, 0)), ('bge t1, a2', (0, -1)), ('beq t1, a2', (7, 7)), ('bne t1, a2', (7, 8))):
    stays = {'bgeu': (15, 80), 'bltu': (15, 0), 'blt': (0, -1), 'bge': (-1, 0), 'beq': (7, 8), 'bne': (7, 7)}[branch.split()[0]]
    for (x, y), case in ((jumps, bad), (stays, good)):
        case('HAZ-004', f'li t1, {x}\nli a2, {y}', MAD, f'{branch}, 1f', NOP, '1:', IADD, name=f'a branch with two known registers, {branch.split()[0]} {x} {y}')
CALLED = f'{MAD}\nli t1, 15\nbgeu t1, a2, 1f\n{NOP}\n1: {IADD}\n{NOP}'
good('HAZ-004', 'j main\n' + F % (CALLED, 'li a2, 80\ncall f'), name='a function that is called with a known length only')
bad('HAZ-004', 'j main\n' + F % (CALLED, 'li a2, 80\ncall f\nla a4, f\nsw a4, 0(a3)\nlw a5, 0(a3)\njalr a5'), name='a function that is also called through a pointer')
bad('HAZ-004', 'j main\n' + F % (CALLED, 'li a2, 80\ncall f\nlw a5, 0(a3)\njr a5') + '\n.section .rodata\n.word f\n.text', name='a function that is also in a table of pointers')
# A call to an unknown address comes back. What it issues is not known, but the code behind it is judged.
for how, text in (('', f'lw a5, 0(a3)\njalr a5\n{MAD}\n%s{IADD}'), (', in a loop', f'1: lw a5, 0(a3)\njalr a5\naddi a3, a3, 4\nbnez a3, 1b\n{MAD}\n%s{IADD}')):
    bad('HAZ-004', text % '', name='behind a call to an unknown address' + how)
    good('HAZ-004', text % (NOP + '\n'), name='behind a call to an unknown address' + how)
# The program sets gp, and f finds its jump table through it. f is also called through a pointer, and what is known in f then must not get less for the direct call: with a table that cannot be
# read any more, every way through the call would end in f, and with it the pair. That was wrong once, in LLVM's programs of tt-llk.
BY_TABLE = 'li a1, 1\nbltu a1, a0, t3\naddi a1, gp, 8\nsh2add a0, a0, a1\nlw a0, 0(a0)\njr a0\nt1: nop\nt2: nop\nt3:'
HELD = 'la a4, f\nsw a4, 0(a3)\nlw a5, 0(a3)\njalr a5'
TWICE = '\n.section .rodata\n.globl __global_pointer$\n__global_pointer$: .word 0, 0, t1, t2\n.text'
SETS_GP = 'lui gp, %%hi(__global_pointer$)\naddi gp, gp, %%lo(__global_pointer$)\n'.replace('%%', '%')
for how, first in (('sets gp', SETS_GP), ('finds gp set', '')):
    bad('HAZ-004', f'{first}j main\n' + F % (BY_TABLE, f'{HELD}\n{MAD}\ncall f\n{IADD}') + TWICE, name=f'a call of a function with a jump table that is also called through a pointer, and the program {how}')
    good('HAZ-004', f'{first}j main\n' + F % (BY_TABLE, f'{HELD}\n{MAD}\ncall f\n{NOP}\n{IADD}') + TWICE, name=f'a call of a function with a jump table that is also called through a pointer, and the program {how}')
    # and the same function entered through the pointer: its own way through the table
    bad('HAZ-004', f'{first}j main\n' + F % (BY_TABLE.replace('t1: nop', f't1: {MAD}\n{IADD}'), HELD) + TWICE, name=f'a function with a jump table that is only called through a pointer, and the program {how}')
bad('HAZ-004', 'li t1, 15\nli a2, 80\nbeqz a0, 2f\nli a2, 8\n2:', MAD, 'bgeu t1, a2, 1f', NOP, '1:', IADD, name='a branch with one of two known values')
good('HAZ-004', 'li a2, 80\nli t1, 15', MAD, 'bgeu t1, a2, 1f\nj 2f\n1: sub a3, t1, a2\nslli a3, a3, 2\n3: auipc t0, 0\nadd a3, a3, t0\njr %d(a3)' % (65 * 4 + 16), '2:', NOP, IADD,
     name='the computed jump of memset for short lengths, with a long one')

# (how often a call cuts a recording short, text, name)
FROM = '\n'.join('.type g%d, @function\ng%d:\n%s\nret' % (i, i, SAVED % f'call g{i + 1}') for i in range(8)) + '\n.type g8, @function\ng8: ' + NOP + '\nret\n.type main, @function\nmain:\nttreplay 0,1,0,1\ncall g%d\nret'
CUT = [(0, F % (LAST, 'ttreplay 0,2,0,1\ncall f'), 'one call'), (0, FROM % 3, 'six calls, one in the other'), (0, FROM % 2, 'seven calls, one in the other'),
       (0, F % (SAVED % (NOP + '\nbeqz a0, 1f\ncall f\n1: ' + NOP), 'ttreplay 0,32,0,1\ncall f'), 'a function that calls itself'),
       # Each recording begins in the copy that the one before it made. Without a limit this has no end.
       (None, F % (f'{NOP}\n{NOP}\nttreplay 0,3,0,1\n{NOP}', '1: ttreplay 0,1,0,1\n2: call f\nbnez a0, 2b\nj 1b'), 'a loop over a function that records past its return')]

# (whether the checker has to name the place r, e as not followed, text, name). The function returns while its recording is not full: what the caller pushes next is recorded
# too. The checker does not follow that. So it misses the pair a, b, and must not be silent.
BEGIN = 'r: ttreplay 0,%d,0,1\n%se:'
BEHIND = f'call f\n{NOP}\n{MAD}\nttreplay 0,1,0,0\n{NOP}'
RETURN = [(True, F % (BEGIN % (1, ''), f'call f\n{IADD}\n{NOP}\n{MAD}\nttreplay 0,1,0,0\n{NOP}'), 'a pair that the checker does not see, behind a function that only begins the recording'),
          (True, F % (BEGIN % (2, NOP + '\n'), BEHIND), 'one instruction is missing at the return'),
          (True, F % (BEGIN % (2, f'{NOP}\nbeqz a0, 1f\n{NOP}\n1: '), BEHIND), 'full on one way of two'),
          (False, F % (BEGIN % (1, NOP + '\n'), BEHIND), 'full at the return'),
          (False, F % (BEGIN % (2, f'{NOP}\nbeqz a0, 1f\n{NOP}\n1: {NOP}\n'), BEHIND), 'full on both ways')]

# Whether a pair is certain. Where the checker looks up each slot or each place of a MOP on its own, a pair between two of them is on a way that nobody has shown.
# (name, text, {(first label, second label): certain}). The same with few ways, which the checker follows one by one, is certain.
NEXT = ' sfpnop\nsfpnop\nc: sfpmad L5,L2,L3,L4,0\nd: ' + I('SFPIADD', vd=5, vc=7)      # a pair beside it, on every way
def places(*words):
    """A MOP that plays once: at each of its places one of two words, each chosen on its own"""
    at = dict(start=2, end0=3, end1=4, last_all=7, last=8)
    pick = lambda i, k, w: re.search(r'li t4, (\w+)\nsw t4, %d\(t3\)' % (4 * at[k]), mop(1, 1, **{k: w}))[1]
    return mop(1, 1) + '\n' + '\n'.join(f'srli t1, a1, {i}\nandi t1, t1, 1\nli t4, {pick(i, k, x)}\nbeqz t1, 1f\nli t4, {pick(i, k, y)}\n1: sw t4, {4 * at[k]}(t3)' for i, (k, x, y) in enumerate(words)) + '\nttmop 1,0,0'
BOTH = 'sfpmad L1,L2,L3,L4,0', I('SFPIADD', vd=1, vc=6)
PAIR = 'ttreplay 4,2,0,1\n' + MAD + '\n' + IADD + '\n'
VARY = [('end1', 'ttincrwc 0,0,0,0', 'ttincrwc 0,0,0,1'), ('last', 'ttincrwc 0,0,0,0', 'ttincrwc 0,0,0,1'), ('last_all', 'ttincrwc 0,0,0,0', 'ttincrwc 0,0,0,1')]
MARKED = [('a pair behind eight calls with two ways into each, played', CHAIN % f'ttreplay 0,2,0,1\ncall h0\n{NOP}\nttreplay 0,2,0,0\nb: {I("SFPIADD", vd=1, vc=6)}\n{NEXT}', {('a', 'b'): False, ('c', 'd'): True}),
          ('two slots of 12 with two contents each', slots([QUIET] * 5 + [(MAD, 'sfpnop'), ('sfpnop', IADD)] + [QUIET] * 5) + ' ttreplay 0,12,0,0\n' + NEXT, {('a', 'b'): False, ('c', 'd'): True}),
          ('two slots of 2 with two contents each', slots([(MAD, 'sfpnop'), ('sfpnop', IADD)]) + ' ttreplay 0,2,0,0\n' + NEXT, {('a', 'b'): True, ('c', 'd'): True}),
          ('two slots with one content each among 12', slots([QUIET] * 10) + ' ttreplay 10,2,0,1\n' + MAD + '\n' + IADD + '\nttreplay 0,12,0,0\n' + NEXT, {('a', 'b'): True, ('c', 'd'): True}),
          ('a pair inside of what one place of a MOP plays, of few ways', PAIR + places(('start', 'ttnop', 'ttreplay 4,2,0,0')) + '\n' + NEXT, {('a', 'b'): True, ('c', 'd'): True}),
          ('a pair inside of what one place of a MOP plays, of 32 ways', PAIR + places(('start', 'ttnop', 'ttreplay 4,2,0,0'), ('end0', *QUIET), *VARY) + '\n' + NEXT, {('a', 'b'): True, ('c', 'd'): True}),
          ('two places of a MOP, of 32 ways', places(('start', *QUIET), ('last', *QUIET), ('last_all', *QUIET), ('end0', QUIET[0], BOTH[0]), ('end1', QUIET[0], BOTH[1])).replace('ttmop', 'a: b: ttmop') + '\n' + NEXT,
           {('b', 'b'): False, ('c', 'd'): True}),
          ('two places of a MOP, of 4 ways', places(('end0', QUIET[0], BOTH[0]), ('end1', QUIET[0], BOTH[1])).replace('ttmop', 'a: b: ttmop') + '\n' + NEXT, {('b', 'b'): True, ('c', 'd'): True})]


def marked(case):
    name, text, want, keep = case
    s = f'{keep}/marked-{abs(hash(name)):x}.s'
    path, error = assemble(s, text)
    if error:
        return f'HAZ-004 marked {name}: does not assemble: {error[:300]}'
    prog, found = check(path, {'HAZ-004'})
    at = {v: k for k, v in prog.elf.symbols.items() if k in 'abcd'}
    got = {(at.get(f.first.addr), at.get(f.second.addr)): f.certain for f in found}
    odd = [f.line() for f in found if f.alone == f.certain or f.alone != ('one by one' in f.line())]
    return None if got == want and not odd else f'HAZ-004 marked {name}: {got}, expected {want} {odd}'


def named(keep):
    """A MOP that issues one of two words, both the first half of a pair: both have to be named. With one of them chance would choose, and two builds of one program could
    differ in nothing but that."""
    words = 'sfpmad L1,L2,L3,L4,0', 'sfpmad L1,L2,L3,L5,0'
    path, error = assemble(f'{keep}/named.s', '\n'.join([mop(1, 1), one_of(3, *words) + 'sw t4, 12(t3)', 'ttmop 1,0,0', IADD]))
    got = error or sorted(f.first.tt.text() for f in check(path, {'HAZ-004'})[1])
    return None if got == sorted(words) else f'HAZ-004 two words of one MOP: {got}, expected {words}'


# Recordings that nothing is seen to play: which pairs the checker finds, whether each is certain, and whether it says that nothing plays the recording. The unknown
# neighbour outside is called '*'. (name, recording and what follows, {(row, first label, second label): (certain, nothing plays it)})
INSIDE = 'HAZ-004', 'a', 'b'
CHOOSE = 'beqz a0, 1f\nttreplay 0,6,0,1\nj 2f\n1: ttreplay 0,4,0,1\n'
UNSEEN = [('a pair inside', f'ttreplay 0,4,0,1\n{NOP}\n{MAD}\n{IADD}\n{NOP}', {INSIDE: (True, True)}),
          ('a wait inside', f'ttreplay 0,5,0,1\n{NOP}\n{MAD}\n{NOP}\n{IADD}\n{NOP}', {}),
          ('a word that is not known between the two', f'li t0, 0xffe40000\nttreplay 0,5,0,1\n{NOP}\n{MAD}\nsw a0, 0(t0)\n{IADD}\n{NOP}', {INSIDE: (False, True)}),
          ('the program ends before the recording is full', f'ttreplay 0,6,0,1\n{NOP}\n{MAD}\n{IADD}\n{NOP}', {INSIDE: (False, True)}),
          ('a REPLAY plays a part with the pair', f'ttreplay 0,4,0,1\n{MAD}\n{IADD}\n{NOP}\n{NOP}\nttreplay 0,2,0,0', {INSIDE: (True, False)}),
          ('a REPLAY plays a part without the pair', f'ttreplay 0,4,0,1\n{NOP}\n{MAD}\n{IADD}\n{NOP}\nttreplay 0,1,0,0', {INSIDE: (True, True)}),
          ('the last instruction', f'ttreplay 0,2,0,1\n{NOP}\n{MAD}', {('HAZ-001', 'a', '*'): (False, True)}),
          ('the last of the vector unit', f'ttreplay 0,3,0,1\n{NOP}\n{MAD}\nttnop', {('HAZ-001', 'a', '*'): (False, True)}),
          ('the last instruction, and a wait', f'ttreplay 0,3,0,1\n{NOP}\n{MAD}\n{NOP}', {}),
          ('the first instruction', f'ttreplay 0,2,0,1\n{IADD}\n{NOP}', {('HAZ-004', '*', 'b'): (False, True)}),
          ('the first of the vector unit', f'ttreplay 0,3,0,1\nttnop\n{IADD}\n{NOP}', {('HAZ-004', '*', 'b'): (False, True)}),
          ('the first instruction, and a wait', f'ttreplay 0,3,0,1\n{NOP}\n{IADD}\n{NOP}', {}),
          ('the first instruction, for which the hardware waits', f'ttreplay 0,2,0,1\nb: sfpmad L1,L2,L3,L4,0\n{NOP}', {}),
          ('the edges of a recording that a REPLAY plays', f'ttreplay 0,3,0,1\n{IADD}\n{NOP}\n{MAD}\n{NOP}\nttreplay 0,3,0,0\n{NOP}', {}),
          # A program that chooses how much it records, as _llk_unpack_AB_matmul_mop_config_ does. Of the pair it is wrong to say that it is issued.
          ('the length and the code chosen by one condition, length first', f'{CHOOSE}2: beqz a0, 3f\n{NOP}\n{NOP}\n3: {NOP}\n{NOP}\n{MAD}\n{IADD}', {INSIDE: (True, True)}),
          ('the length and the code chosen by one condition, in one branch', f'beqz a0, 1f\nttreplay 0,6,0,1\n4: {NOP}\n{NOP}\nj 2f\n1: ttreplay 0,4,0,1\nbnez a0, 4b\n2: {NOP}\n{NOP}\n{MAD}\n'
           f'{IADD}', {INSIDE: (True, True)}),
          ('issued only behind the shorter recording', f'{CHOOSE}2: {NOP}\n{NOP}\n{NOP}\n{NOP}\n{NOP}\n{MAD}\n{IADD}', {INSIDE: (False, False), ('HAZ-001', 'a', '*'): (False, True)}),
          # Here one condition sets the length and another one chooses the code, so the short recording does meet the long code. The last MAD is recorded if the length is 6.
          ('the length and the code chosen by two conditions', f'{CHOOSE}2: beqz a1, 3f\n{NOP}\n{NOP}\n{NOP}\n{NOP}\n{NOP}\n{MAD}\nj 4f\n3: {NOP}\n{NOP}\n{NOP}\n{NOP}\n4: {IADD}',
           {INSIDE: (False, False), ('HAZ-001', 'a', '*'): (False, True)}),
          ('two conditions, and the pair is in the longer recording', f'{CHOOSE}2: beqz a1, 3f\n{NOP}\n{NOP}\n3: {NOP}\n{NOP}\n{MAD}\n{IADD}', {INSIDE: (True, True)}),
          ('issued behind the only recording', f'ttreplay 0,4,0,1\n{NOP}\n{NOP}\n{NOP}\n{NOP}\n{NOP}\n{MAD}\n{IADD}', {INSIDE: (True, False)}),
          ('issued behind the longer recording too', f'{CHOOSE}2: {NOP}\n{NOP}\n{NOP}\n{NOP}\n{NOP}\n{NOP}\n{MAD}\n{IADD}', {INSIDE: (True, False)}),
          ('recorded on one way, issued without any recording on another', f'beqz a0, 2f\nttreplay 0,4,0,1\n2: {NOP}\n{MAD}\n{IADD}\n{NOP}', {INSIDE: (True, False)}),
          ('the edges of a recording that is executed at once', f'{NOP}\nttreplay 0,3,1,1\n{IADD}\n{NOP}\n{MAD}\n{NOP}', {})]


# What is known of a word with the result of a comparison in it: (name, how a3 is made, how it goes into the word RMW, known bits). The rest of the word is as in RMW.
INTO = 'slli a3, a3, 10\nadd t2, t2, a3'
KNOWN = [(f'{op} gives 0 or 1', f'{op} a3, a2, {x}', INTO, ~(1 << 10)) for op, x in (('slt', 'a1'), ('sltu', 'a1'), ('slti', 5), ('sltiu', 5))] + [
    ('snez and seqz give 0 or 1', 'snez a3, a2\nseqz a3, a3', INTO, ~(1 << 10)),
    ('the bit reaches the opcode, and it can carry through all of it', 'snez a3, a2', 'slli a3, a3, 24\nadd t2, t2, a3', 0xf8ffffff),
    ('the bit reaches the opcode without a carry', 'snez a3, a2', 'slli a3, a3, 26\nor t2, t2, a3', 0xfbffffff),
    ('a comparison on one way, 1 on the other', 'snez a3, a2\nbeqz a1, 1f\nli a3, 1\n1:', INTO, ~(1 << 10)),
    ('a comparison on one way, 2 on the other', 'snez a3, a2\nbeqz a1, 1f\nli a3, 2\n1:', INTO, ~(3 << 10)),
    ('a comparison on one way, a value from memory on the other', 'snez a3, a2\nbeqz a1, 1f\nlw a3, 0(a4)\n1:', INTO, 0x3ff),
    ('a call behind the comparison', 'snez a3, a2\nla a5, 1f\nlw a5, 0(a4)\njalr a5\n1: li t2, %#x\nli t1, 0xffe40000' % RMW, INTO, 0x3ff),
    ('mulhu and mulhsu have the same funct3 and are no comparisons', 'mulhu a3, a2, a1\nmulhsu a3, a3, a1', INTO, 0x3ff),
    ('sh1add has the same funct3 and is no comparison', 'sh1add a3, a2, a1', INTO, 0x3ff)]
# Both sides are known, so the result is. -1 is the smallest of these as a signed number and the largest as an unsigned one.
KNOWN += [(f'{op} of {x} and {y} is {r}', f'li a2, {x}\n' + (f'{op} a3, a2, {y}' if op.endswith(('i', 'iu')) else f'li a1, {y}\n{op} a3, a2, a1'), INTO + f'\naddi t2, t2, {-r << 10}', ~0)
          for op, x, y, r in (('slt', -1, 1, 1), ('sltu', -1, 1, 0), ('slt', 1, -1, 0), ('sltu', 1, -1, 1), ('slti', -1, 1, 1), ('sltiu', -1, 1, 0), ('slti', 1, -1, 0), ('sltiu', 1, -1, 1), ('sltu', 7, 7, 0))]


def known(case):
    name, make, into, bits, keep = case
    path, error = assemble(f'{keep}/known-{abs(hash(name)):x}.s', f'li t1, 0xffe40000\nli t2, {RMW:#x}\n{make}\n{into}\nb: sw t2, 0(t1)')
    if error:
        return f'HAZ-100 known bits, {name}: does not assemble: {error[:300]}'
    prog = check(path, set())[0]
    got, want = {(n.tt.mask, n.tt.value) for n in prog.issued if n.addr == prog.elf.symbols['b'] and n.tt}, {(bits & 0xffffffff, RMW & bits)}
    return None if got == want else f'HAZ-100 known bits, {name}: {[tuple(map(hex, x)) for x in got]}, expected {[tuple(map(hex, x)) for x in want]}'


def unseen(case):
    name, text, want, keep = case
    s = f'{keep}/unseen-{abs(hash(name)):x}.s'
    path, error = assemble(s, text)
    if error:
        return f'HAZ-004 unseen {name}: does not assemble: {error[:300]}'
    prog, found = check(path, {f'HAZ-{i:03}' for i in range(1, 18)})
    at = {v: k for k, v in prog.elf.symbols.items() if k in 'ab'}
    label = lambda n: '*' if n.kind == 'edge' else at.get(n.addr)
    got = {(f.haz, label(f.first), label(f.second)): (f.certain, f.unplayed) for f in found}
    odd = [f.line() for f in found if f.unplayed != ('nothing is seen to play' in f.line()) or f.edge != ('anything' in f.line()) or f.edge != ('only what is outside' in f.line())
           or f.short != ('the shorter one' in f.line()) or f.short and f.certain]
    return None if got == want and not odd else f'HAZ-004 unseen {name}: {got}, expected {want} {odd}'


def assemble(s, text):
    """The object file of a case, or the linked program if it uses gp: only there __global_pointer$ is an address."""
    with open(s, 'w') as f:
        f.write('.text\n' + text + '\nebreak\n')
    r = subprocess.run([GXX, '-mcpu=tt-bh-tensix', '-c', s, '-o', s[:-1] + 'o'], capture_output=True, text=True)
    if r.returncode or 'gp' not in text:
        return s[:-1] + 'o', r.stderr if r.returncode else ''
    with open(s[:-1] + 'ld', 'w') as f:                # the linker's own script would set the symbol to another value
        f.write('SECTIONS { . = 0x5000; .text : { *(.text) } . = 0xffb00000; .rodata : { *(.rodata) } }')
    r = subprocess.run([GXX, '-mcpu=tt-bh-tensix', '-nostdlib', '-Wl,--no-relax,-e,0x5000,-T,' + s[:-1] + 'ld', s[:-1] + 'o', '-o', s[:-1] + 'elf'], capture_output=True, text=True)
    return s[:-1] + 'elf', r.stderr if r.returncode else ''


def unread(case):
    """What the checker cannot follow has to be counted, and what it can follow must not be."""
    limit, text, name, keep = case
    s = f'{keep}/unread-{abs(hash(name)):x}.s'
    path, error = assemble(s, text)
    if error:
        return f'HAZ-004 limit for {name}: does not assemble: {error[:300]}'
    said = [k for k, v in check(path, set())[0].limits.items() if v and 'jump' in k]
    return None if (len(said) == 1 and limit in said[0] if limit else not said) else f'HAZ-004 limit for {name}: {said}, expected {limit or "none"}'


def cut(case):
    """How often the checker gives up at a call inside a recording. None: at least once, and it comes to an end."""
    want, text, name, keep = case
    path, error = assemble(f'{keep}/cut-{abs(hash(name)):x}.s', text)
    if error:
        return f'HAZ-004 recording cut short, {name}: does not assemble: {error[:300]}'
    n = check(path, {'HAZ-004'})[0].limits['REPLAY recordings cut short by a call']
    return None if n == want or want is None and n else f'HAZ-004 recording cut short, {name}: {n} times, expected {want if want is not None else "some"}'


def past_return(case):
    want, text, name, keep = case
    path, error = assemble(f'{keep}/return-{abs(hash(name)):x}.s', text)
    if error:
        return f'HAZ-004 behind a return, {name}: does not assemble: {error[:300]}'
    prog, found = check(path, {'HAZ-004'})
    said, at = [k for k, v in prog.limits.items() if v and UNFOLLOWED in k], prog.elf.symbols
    right = [f'{UNFOLLOWED}: REPLAY at {at["r"]:#x}, return at {at["e"]:#x}'] if want else []
    return None if said == right else f'HAZ-004 behind a return, {name}: {said}, expected {right}'


def run(case):
    kind, row, name, text, limit, keep = case
    s = f'{keep}/{abs(hash((kind, row, name))):x}.s'
    path, error = assemble(s, text)
    if error:
        return f'{row} {kind} {name}: does not assemble: {error[:300]}'
    prog, found = check(path, {row})
    at = {k: v for k, v in prog.elf.symbols.items() if k in 'ab'}
    lines = '; '.join(f.line() for f in found) or 'nothing'
    if kind == 'good' and found:
        return f'{row} good {name}: reported {lines}'
    if kind == 'bad' and not any((f.first.addr, f.second.addr) == (at['a'], at['b']) for f in found):
        return f'{row} bad {name}: not found; reported {lines}'
    said = [k for k, v in prog.limits.items() if v and ('this object file does not have' in k or UNPLAYED in k or UNFOLLOWED in k)]
    if not any(limit in k for k in said) if limit else said:
        return f'{row} {kind} {name}: limit lines {said}, expected {limit or "none"}'
    return None


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('rows', nargs='*')
    ap.add_argument('--keep')
    a = ap.parse_args()
    evidence.start('s1.test_check', target='none')
    listed = re.findall(r'^\| (HAZ-\d{3}) \|(?!.*retired)', open(os.path.join(ROOT, 'spec', 'hazards.md')).read(), re.M)
    wrong = [f'{r}: no {k} case' for r in listed for k, c in (('bad', BAD), ('good', GOOD)) if r not in {x[0] for x in c}]
    with tempfile.TemporaryDirectory() as t:
        if a.keep:
            os.makedirs(a.keep, exist_ok=True)
        jobs = [(k, *c, a.keep or t) for k, cs in (('bad', BAD), ('good', GOOD)) for c in cs if not a.rows or c[0] in a.rows]
        with concurrent.futures.ProcessPoolExecutor(int(os.environ.get('CPUS', 8))) as ex:
            wrong += [r for r in ex.map(run, jobs) if r]
            more = [(*c, a.keep or t) for c in UNREAD] + [('', TABLE % (x, y, 'ttnop', z), f'jump table {n}', a.keep or t) for n, (x, y, z) in FORMS.items() if 'no comparison' not in n]
            wrong += [r for r in ex.map(unread, more) if r]
            wrong += [r for r in ex.map(cut, [(*c, a.keep or t) for c in CUT]) if r]
            wrong += [r for r in ex.map(past_return, [(*c, a.keep or t) for c in RETURN]) if r]
            wrong += [r for r in ex.map(marked, [(*c, a.keep or t) for c in MARKED]) if r]
            wrong += filter(None, [named(a.keep or t)])
            wrong += [r for r in ex.map(unseen, [(*c, a.keep or t) for c in UNSEEN]) if r]
            wrong += [r for r in ex.map(known, [(*c, a.keep or t) for c in KNOWN]) if r]
    for w in wrong:
        print('   ', w)
    print(f'test_check: {len(BAD)} planted, {len(GOOD)} clean, {len(jobs)} run, {len(UNSEEN)} recordings that nothing plays, {len(KNOWN)} words with a comparison in them, {len(wrong)} wrong')
    failed = {w.split(' ')[0].rstrip(':') for w in wrong}
    ids = {j[1] for j in jobs} | failed
    print('test_check: covers ' + ' '.join(sorted(ids - failed)))
    print('test_check FAIL' if wrong else 'test_check PASS')
    evidence.write('s1.test_check', target='none', ids=ids, failed_ids=failed, failures=wrong, compilers={'reference': (GXX, None)},
                   counts={'rows': len({j[1] for j in jobs}), 'planted': sum(j[0] == 'bad' for j in jobs), 'clean': sum(j[0] == 'good' for j in jobs)},
                   notes='Shows that the checker finds a planted case, not that the hazard is real. Only the card shows that.')
    sys.exit(bool(wrong))
