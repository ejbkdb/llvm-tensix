#!/usr/bin/env python3
"""Compiles a program for every row of spec/hazards.md, with and without the wait, and lets S1's checker judge what B6's pass made of it.

  rows.py [--keep FOLDER] [HAZ-001 ...]
  rows.py --llvm-messages FILE  writes the pairs that need more than one instruction between them, inside a recording that is executed at once
  rows.py --llvm-test FILE      writes one pair for each row as a test for LLVM, without the lines that LLVM's update_mir_test_checks.py adds

A row is here once for each way its two instructions can come about: chosen by the compiler, written by hand with ttinsn, or written by
hand as a store to the instruction buffer. For each of them:
  1. with the pass off, the checker finds the row in this very pair. Otherwise the case would show nothing;
  2. if the compiler chose one of the two, the checker finds nothing with the pass on (ADR-015, point 1);
  3. if both are hand-written, the pass changes nothing (point 2);
  4. with the wait already in the program, the checker finds nothing for the row with the pass off, and the pass changes nothing;
  5. a stored word whose constant is in front of the loop that holds the pair, or that differs between two paths, is treated the same;
  6. something that nobody can read between the two, a stored word or a MOP, is not taken for the wait: it can be an instruction of any unit, or none.
What it relies on: checks/hazards/check.py, itself tested by checks/hazards/test_check.py, and the encodings in spec/instructions.yaml.
What a pass proves: for each row, one pair in a straight line is right. Branches, calls and replays are in fuzz.py and in LLVM's own tests.
What it does not prove: that the wait is long enough on the chip. Only the card shows that.
Evidence names HAZ-<number> for each row tried.
"""
import argparse, os, re, sys, tempfile
from mir import HEAD, KEPT, OFF, ROOT, T, after_pass, body, build, c, compilers, far, flat, h, is_stored, judge_passed, judge_settled, push, raw, register_store, replay, same, store
sys.path.insert(0, os.path.join(ROOT, 'tools', 'trace'))
import evidence
import pool

AUTHORS = {'chosen': c, 'ttinsn': h, 'stored': store}
CASES = []         # row, name, authors, program without the wait, program with it
RECORDED = []      # row, name, setup, first, second: the same pairs, where the compiler chose one of the two


def pair(row, first, second, gap, authors, setup=(), name=''):
    """first and second are (name, fields), or a list of finished items. gap: the items that are the wait."""
    for a, b in authors:
        one = [AUTHORS[a](first[0], **first[1])] if isinstance(first, tuple) else first
        two = [AUTHORS[b](second[0], **second[1])] if isinstance(second, tuple) else second
        # Closes what the second instruction leaves open. The pass would do that before the return, and this is about the pair.
        end = [h('SFPNOP')]
        if 'chosen' in (a, b):
            RECORDED.append((row, f'{name} {a} {b}'.strip(), setup, one, two))
        CASES.append((row, f'{name} {a} {b}'.strip(), (a, b), [*setup, *one, *two, *end], [*setup, *one, *gap, *two, *end]))


def nops(n):
    return [h('SFPNOP')] * n


def stall(block, condition):
    return [h('STALLWAIT', stall_res=1 << block, wait_res=1 << condition)]


ALL = [(a, b) for a in AUTHORS for b in AUTHORS]
CH, HH, HC = [('chosen', 'ttinsn'), ('chosen', 'stored')], [('ttinsn', 'ttinsn')], [('ttinsn', 'chosen'), ('stored', 'chosen')]
# Fields that LLVM's instructions do not have: always 0 if the compiler makes the instruction.
NOT_CHOSEN = [('chosen', 'ttinsn'), ('chosen', 'stored'), *HH]

# HAZ-001 to HAZ-017
MAD = 'SFPMAD', dict(vd=1, va=2, vb=3, vc=4)
MAD0, MAD7 = ('SFPMAD', {**MAD[1], 'vd': 0}), ('SFPMAD', {**MAD[1], 'vd': 7})
for row, first, second in [
        ('HAZ-001', MAD, ('SFPAND', dict(vd=5, vc=6, vb=1, mod1=1))),
        ('HAZ-002', MAD, ('SFPOR', dict(vd=5, vc=6, vb=1, mod1=1))),
        ('HAZ-003', MAD0, ('SFPARECIP', dict(vd=5, vc=6, mod1=1))),
        ('HAZ-004', MAD, ('SFPIADD', dict(vd=1, vc=6))),
        ('HAZ-005', MAD, ('SFPSHFT', dict(vd=1, vc=6))),
        ('HAZ-006', MAD0, ('SFPCONFIG', dict(vd=11))),
        ('HAZ-007', MAD, ('SFPSETEXP', dict(vd=1, vc=6))),
        ('HAZ-008', MAD, ('SFPSETMAN', dict(vd=1, vc=6))),
        ('HAZ-009', MAD, ('SFPSETSGN', dict(vd=1, vc=6))),
        ('HAZ-010', MAD, ('SFPSWAP', dict(vd=1, vc=6, mod1=1))),
        ('HAZ-010', MAD, ('SFPSWAP', dict(vd=6, vc=1, mod1=1))),
        ('HAZ-011', MAD, ('SFPSHFT2', dict(vd=5, vc=1, mod1=3))),
        ('HAZ-012', MAD0, ('SFPSHFT2', dict(vd=5, vc=6, mod1=5))),
        ('HAZ-013', MAD0, ('SFPSHFT2', dict(vd=5, vc=6, mod1=6))),
        ('HAZ-014', MAD, ('SFPLOADI', dict(vd=1, imm16=7, mod0=8))),
        ('HAZ-015', MAD, ('SFPLOAD', dict(vd=1, mod0=14))),
        ('HAZ-016', MAD7, ('SFPLUTFP32', dict(vd=5, mod1=10))),
        ('HAZ-017', ('SFPLUTFP32', dict(vd=5, mod1=10)), ('SFPMOV', dict(vd=4, vc=1)))]:
    pair(row, first, second, nops(1), ALL, name=second[0])
for row, second in [('HAZ-003', ('SFPARECIP', dict(vd=5, vc=6, vb=1, mod1=1))), ('HAZ-012', ('SFPSHFT2', dict(vd=5, vc=6, vb=1, mod1=5))),
                    ('HAZ-013', ('SFPSHFT2', dict(vd=5, vc=6, imm12=1, mod1=6)))]:
    pair(row, MAD, second, nops(1), NOT_CHOSEN, name=f'{second[0]} with a field only hand-written code has')
for first in 'SFPADD', 'SFPMUL', 'SFPMUL24', 'SFPADDI', 'SFPMULI', 'SFPLUT', 'SFPLUTFP32':
    pair('HAZ-004', (first, dict(vd=1)), ('SFPIADD', dict(vd=1, vc=6)), nops(1), ALL, name=f'{first} first')
# An instruction of another unit in between is no wait (FND-051), a STALLWAIT until the vector unit is idle is one.
IADD, MUL = ('SFPIADD', dict(vd=1, vc=6)), c('SFPMUL', vd=2, va=3, vb=4)
for name, between in [('NOP', h('NOP')), ('INCRWC', h('INCRWC')), ('SETRWC', h('SETRWC')), ('SETC16', h('SETC16')), ('STALLWAIT for the packer', *stall(8, 3))]:
    for how, setup in ('plain', []), ('held', [MUL]):
        for author in 'chosen', 'ttinsn':
            pair('HAZ-004', [AUTHORS[author](MAD[0], **MAD[1]), between], IADD, nops(1), [(author, 'chosen'), (author, 'ttinsn')], setup,
                 f'{how} writer, {name}')
for how, setup in ('plain', []), ('held', [MUL]):
    pair('HAZ-004', MAD, IADD, stall(8, 11), [('chosen', 'chosen'), ('ttinsn', 'chosen'), ('chosen', 'ttinsn')], setup, f'{how} writer, STALLWAIT')

# HAZ-020 to HAZ-031
TEMPLATE = 'SFPMOV', dict(vd=12, vc=2)
MACRO = 'SFPLOADMACRO', dict(vd=1)
pair('HAZ-020', ('SFPCONFIG', dict(vd=15, imm16=2, mod1=1)), TEMPLATE, nops(1), CH + HH)
pair('HAZ-021', ('SFPCONFIG', dict(vd=4, mod1=1)), MACRO, nops(1), CH + HH)
pair('HAZ-023', ('SFPCONFIG', dict(vd=0)), TEMPLATE, nops(1), CH + HH)


def macro(sequence, templates=()):
    """Sets Sequence[0] to the four bytes and the templates to the given words, all by hand, and waits."""
    def config(value, vd):
        return [h('SFPLOADI', imm16=value >> 16, mod0=8), h('SFPLOADI', imm16=value & 0xffff, mod0=10), *nops(1), h('SFPCONFIG', vd=vd), *nops(1)]
    out = []
    for i, (n, f) in enumerate(templates):
        out += config(T[n].encode(f), i)
    return out + config(sum(b << 8 * i for i, b in enumerate(sequence)), 4) + [h('SFPCONFIG', vd=8, mod1=1), *nops(1)]


def byte(pick, delay):
    return pick | delay << 3


MOV, SWAP, SHFT2 = ('SFPMOV', dict(vd=1, vc=2)), ('SFPSWAP', dict(vd=1, vc=2, mod1=1)), ('SFPSHFT2', dict(vd=1, vc=2, mod1=3))
pair('HAZ-022', MACRO, ('SFPCONFIG', dict(vd=0)), nops(9), HC + HH, setup=macro([byte(4, 1), 0, 0, 0], [MOV]))
pair('HAZ-025', MACRO, ('SFPABS', dict(vd=5, vc=6)), nops(9), HC + HH, setup=macro([byte(4, 0), 0, 0, 0], [MOV]))
pair('HAZ-025', MACRO, ('SFPABS', dict(vd=5, vc=6)), nops(9), HC + HH, name='schedule unknown')
pair('HAZ-027', [h(*MACRO[:1], **MACRO[1]), h('SFPNOP')], ('SFPMOV', dict(vd=5, vc=1)), nops(8), [('ttinsn', 'chosen'), *HH],
     setup=macro([0, byte(4, 0), 0, 0], [('SFPMAD', dict(vd=1, va=10, vb=2, vc=3))]))
pair('HAZ-028', MACRO, ('SFPMAD', dict(vd=5, va=6, vb=6, vc=6)), nops(9), HC + HH, setup=macro([byte(4, 0), 0, 0, 0], [SWAP]))
pair('HAZ-029', [h(*MACRO[:1], **MACRO[1]), h('SFPNOP')], ('SFPABS', dict(vd=5, vc=6)), nops(8), [('ttinsn', 'chosen'), *HH],
     setup=macro([0, 0, byte(4, 0), 0], [SHFT2]))
SEED = 'WRCFG', dict(GprAddress=4, CfgReg=186)
for name, use in ('SFPMOV', dict(vd=1, vc=9, mod1=8)), ('SFPCAST', dict(vd=1, vc=2, mod1=1)), ('SFPSTOCHRND', dict(vd=1, vc=2, rounding=1)):
    pair('HAZ-030', SEED, (name, use), nops(800), HC + HH, name=name)
RAND = 'SFPMOV', dict(vd=1, vc=9, mod1=8)
pair('HAZ-030', register_store(0xffef02e8), RAND, nops(800), [('stored', 'chosen')], name='seed from RISC-V')
pair('HAZ-031', SEED, SEED, nops(1800), HH)

# Dst, shared between units
UNPACK, PACK, MVMUL, STORE, LOAD = ('UNPACR', {}), ('PACR', {}), ('MVMUL', {}), ('SFPSTORE', dict(vd=1)), ('SFPLOAD', dict(vd=1))
pair('HAZ-041', UNPACK, LOAD, stall(8, 1), HC + HH)
pair('HAZ-042', UNPACK, STORE, stall(8, 1), HC + HH)
pair('HAZ-045', PACK, STORE, stall(8, 3), HC + HH)
pair('HAZ-047', MVMUL, LOAD, nops(3), HC + HH)
pair('HAZ-047', MVMUL, LOAD, stall(8, 4), HC + HH, name='STALLWAIT')
pair('HAZ-048', STORE, MVMUL, nops(1), CH, setup=[c(MAD[0], **MAD[1])])
pair('HAZ-048', STORE, MVMUL, nops(1), HH, setup=[h(MAD[0], **MAD[1])])
for two in ('SFPSWAP', dict(vd=2, vc=3)), ('SFPSHFT2', dict(vd=2, vc=3, mod1=3)):
    for by in c, h:
        pair('HAZ-049', STORE, MVMUL, nops(1), CH if by is c else HH, setup=[by(two[0], **two[1])], name=two[0])
for second in 'SEMPOST', 'SEMGET', 'SEMINIT':
    pair('HAZ-059', MOV, (second, {}), stall(1, 11), CH + HH, name=second)
pair('HAZ-024', MVMUL, MACRO, nops(3), HH)
pair('HAZ-026', MACRO, MVMUL, nops(12), HH)
pair('HAZ-040', UNPACK, MVMUL, stall(6, 1), HH)
pair('HAZ-043', UNPACK, MACRO, stall(8, 1), HH, setup=macro([0, 0, 0, byte(3, 1)]))
pair('HAZ-044', MVMUL, UNPACK, stall(3, 4), HH)
pair('HAZ-046', ('MOVA2D', {}), PACK, stall(2, 4), HH, setup=[h('MVMUL')])

# SrcA, SrcB and the unpackers. No instruction of theirs can be chosen.
UNP_A, UNP_B = ('UNPACR', dict(SetDatValid=1)), ('UNPACR', dict(Unpack_block_selection=1, SetDatValid=1))


def by_hand(row, first, second, gap, setup=()):
    pair(row, first, second, gap, HH, setup=setup)


by_hand('HAZ-060', UNP_A, ('MOVB2A', {}), stall(6, 7))
by_hand('HAZ-061', UNP_B, ('MOVD2B', {}), stall(6, 8))
by_hand('HAZ-062', MVMUL, ('MOVB2A', {}), stall(6, 4))
by_hand('HAZ-063', UNPACK, ('SETDVALID', dict(setvalid=1)), stall(0, 1))
by_hand('HAZ-064', UNPACK, ('ZEROSRC', dict(src_mask=1)), stall(6, 1))
by_hand('HAZ-065', UNP_A, ('CLEARDVALID', dict(cleardvalid=1)), stall(6, 1))
by_hand('HAZ-066', UNP_A, ('UNPACR', dict(CfgContextId=1)), stall(3, 1))
FORMAT = [h('UNPACR', SetDatValid=1), h('RMWCIB0', Mask=15, Data=15, CfgRegAddr=72)]
by_hand('HAZ-067', FORMAT, UNP_A, stall(3, 1))
by_hand('HAZ-068', UNP_A, ('UNPACR', dict(SetDatValid=1, ZeroWrite2=1)), stall(3, 1))
by_hand('HAZ-069', UNPACK, ('SETC16', dict(setc16_reg=5, setc16_value=4)), stall(7, 1))
by_hand('HAZ-070', UNP_B, ('UNPACR_NOP', dict(Unpack_Pop=1, Bank_Clr_Ctrl=1)), [h('STALLWAIT', stall_res=1 << 3, wait_res=1 << 1 | 1 << 2)])

# Configuration and general registers. Word 7 is one that SFPLOAD and SFPSTORE read.
pair('HAZ-080', ('WRCFG', dict(GprAddress=4, CfgReg=7)), LOAD, nops(1), HC + HH)
pair('HAZ-081', ('CFGSHIFTMASK', dict(CfgReg=7)), STORE, nops(1), HC + HH)
pair('HAZ-082', ('STREAMWRCFG', dict(CfgReg=7)), LOAD, stall(8, 12), HC + HH)
# REG2FLOP reaches words 64 to 191 only (REG2FLOP.md:26), and the vector unit reads none of them.
by_hand('HAZ-086', ('REG2FLOP', dict(SizeSel=1, FlopIndex=8, RegIndex=4)), UNP_A, stall(3, 0))
pair('HAZ-088', ('SETC16', {}), LOAD, [('', '$x0 = ADDI $x0, 0')], [('ttinsn', 'chosen'), *HH])
pair('HAZ-100', register_store(0xffef001c), LOAD, stall(8, 10), [('stored', 'chosen'), ('stored', 'ttinsn')])
SETREG = 'SETDMAREG', dict(Payload_SigSel=1, RegIndex16b=8)
by_hand('HAZ-083', ('RDCFG', dict(GprAddress=5, CfgReg=72)), ('ADDDMAREG', dict(ResultRegIndex=6, OpBRegIndex=5, OpARegIndex=5)), stall(5, 12))
by_hand('HAZ-084', SETREG, ('WRCFG', dict(GprAddress=4, CfgReg=72)), stall(7, 0))
by_hand('HAZ-085', SETREG, ('RDCFG', dict(GprAddress=4, CfgReg=72)), stall(7, 0))
by_hand('HAZ-087', ('LOADIND', dict(SizeSel=1, DataRegIndex=8, AddrRegIndex=2)), ('ADDDMAREG', dict(ResultRegIndex=6, OpBRegIndex=8, OpARegIndex=8)),
        stall(5, 0))
by_hand('HAZ-089', PACK, ('WRCFG', dict(GprAddress=4, CfgReg=24)), stall(7, 3))
by_hand('HAZ-095', PACK, UNP_A, stall(3, 3))
by_hand('HAZ-096', UNP_A, PACK, stall(2, 1))

# RISC-V waits for the coprocessor: a load whose result is used. Both sides are the program's.
SYNC = [('', '$x14 = LUI 1048192'), ('', 'SW $x0, $x14, 4'), ('', '$x15 = LW $x14, 4'), ('', '$x15 = ANDI $x15, 0')]
by_hand('HAZ-101', SETREG, register_store(0xffe00010), SYNC)
by_hand('HAZ-102', SETREG, [('', '$x13 = LUI 1048064'), ('', '$x10 = LW $x13, 16')], SYNC)


def template(words):
    return [x for i, w in enumerate(words) for x in ([('', f'$x16 = LUI {w + 0x800 >> 12 & 0xfffff}'),
            ('', f'$x16 = ADDI $x16, {(w & 0xfff) - ((w & 0x800) << 1)}'), ('', f'SW $x16, $x17, {4 * i}')])]


NOP, INCRWC = T['NOP'].encode({}), T['INCRWC'].encode({})
by_hand('HAZ-103', [h('MOP', mop_type=1)], [('', 'SW $x0, $x17, 8')],
        [('', '$x14 = LUI 1048192'), ('', 'SW $x0, $x14, 8'), ('', '$x15 = LW $x14, 8'), ('', '$x15 = ANDI $x15, 0')],
        setup=[('', '$x17 = LUI 1047424'), *template([2, 2, NOP, NOP, NOP, INCRWC, NOP, INCRWC, INCRWC])])


def llvm_test(path):
    pairs = {}
    for row, name, authors, bare, waited in CASES:
        if row not in pairs or 'chosen' in authors and 'chosen' not in pairs[row][0]:
            pairs[row] = authors, bare, waited
    functions = []
    for row, (authors, bare, waited) in sorted(pairs.items()):
        for kind, items in ('without', bare), ('with', waited):
            if kind == 'without' or row not in ('HAZ-030', 'HAZ-031'):
                functions.append((f'{row.lower().replace("-", "_")}_{kind}', items))
    # The UNPACR in front gets its wait, although only a warning is possible for the one in the recording.
    functions.append(('haz_042_before_and_inside', [h(*UNPACK[:1]), replay(0, 2, 1, 1), h(*UNPACK[:1]), c(STORE[0], **STORE[1])]))
    write_mir(path, HEAD, functions)


def write_mir(path, head, functions, before=lambda name: ''):
    out = [head, '--- |\n  @__instrn_buffer = external global [0 x i32]\n', *[f'  define void @{n}() {{ ret void }}' for n, _ in functions], '...\n']
    for n, items in functions:
        text = re.sub(r',? pre-instr-symbol <mcsymbol \w+>', '', body(items, 0)[0])
        out.append(f'{before(n)}---\nname: {n}\ntracksRegLiveness: true\nbody: |\n{text}\n...')
    open(path, 'w').write('\n'.join(out) + '\n')


MESSAGES = """# The two instructions stand in a recording that is executed at once. No wait can be
# placed there, so somebody has to be told. The second function of HAZ-088 has the
# SETC16 in front of the recording, where there is a place, and gets no message.
# Written by checks/B6/rows.py of the project.
# Spec: ADR-015 (point 3), HAZ-030 to HAZ-100
# The one warning for each recording is not looked at here, see
# recorded-chosen.ll.
# RUN: not llc -mtriple=riscv32 -mcpu=tt-bh-tensix -run-pass=riscv-tensix-hazards \\
# RUN:   -verify-machineinstrs %s -o /dev/null 2>&1 \\
# RUN:   | grep -v 'the recording made by' | FileCheck %s --implicit-check-not=haz_088_edge
"""


def expected(name, messages):
    return ''.join(f'# CHECK: {kind}: {{{{.*}}}}in function {name} void (): {m}\n'
                   for kind, m in re.findall(r'^(error|warning): .*main void \(\): (.*)', messages, re.M))


def llvm_messages(path):
    functions, text = [], {}
    for row, name, setup, one, two in RECORDED:
        key = row.lower().replace('-', '_')
        if row < 'HAZ-030' or key in text:
            continue
        where = list(positions(setup, one, two))
        functions.append((key, where[0][1]))
        with tempfile.TemporaryDirectory() as t:
            text[key] = expected(key, build(t, 'x', where[0][1]).messages)
        if row == 'HAZ-088':
            functions.append((key + '_edge', where[1][1]))
    # The recording goes on in the caller, so nothing can be put in front of the return.
    functions.append(('open_at_return', [replay(0, 2, 1, 1), c(MAD[0], **MAD[1])]))
    with tempfile.TemporaryDirectory() as t:
        text['open_at_return'] = expected('open_at_return', build(t, 'x', functions[-1][1]).messages)
    write_mir(path, MESSAGES, functions, lambda n: text.get(n, ''))


def run(job):
    n, (row, name, authors, bare, waited), folder = job
    wrong = []
    say = lambda text: wrong.append(f'{row} {name}: {text}')
    lines = lambda found: '; '.join(f[3] for f in found) or 'nothing'
    byhand = 'chosen' not in authors
    try:
        # What stands in front of the function is not known, so a chosen instruction that comes first may get a wait for that.
        bare, waited = [h('SFPNOP'), *bare], [h('SFPNOP'), *waited]
        off, on = build(folder, f'{n}', bare, OFF), build(folder, f'{n}', bare)
        if off.refused or on.refused:
            return [f'{row} {name}: refused: {off.refused or on.refused}']
        found = off.judge({row})
        if not found:
            say('the checker does not find the pair with the pass off')
        if byhand and not same(off, on):
            say('the pass changed a pair of hand-written instructions')
        if not byhand and (left := on.judge({row})):
            say(f'still there: {lines(left)}')
        off, on = build(folder, f'{n}w', waited, OFF), build(folder, f'{n}w', waited)
        if left := off.judge({row}):
            say(f'the wait of the case is not enough: {lines(left)}')
        if not same(off, on):
            say('the pass added to a program that has the wait')
    except Exception as e:
        say(f'{type(e).__name__}: {e}')
    return wrong


def positions(setup, one, two):
    """The pair in every position around a recording: name, program, whether a wait can be placed (None: for one pair of two), and how many recordings hold an instruction of the
    compiler."""
    has = lambda *recorded: sum(any(who == 'c' for who, _ in flat(x)) for x in recorded)
    n = lambda items: sum(who != '' and 'SW $x10' not in line for who, line in flat(items))
    rec, play = lambda items, ex: [replay(0, n(items), ex, 1), *items], lambda items: [replay(0, n(items), 0, 0)]
    pushed = n(one) > 0
    end = [h('SFPNOP')]
    yield 'both recorded and executed', [*setup, *rec([*one, *two], 1), *end], False, has([*one, *two])
    yield 'first before a recording that is executed', [*setup, *one, *rec(two, 1), *end], True, has(two)
    yield 'second played', [*setup, *rec(two, 0), *one, *play(two), *end], True, has(two)
    # One of the two pairs can have its wait, and somebody is told about the other. The exception is SFPLOADMACRO: an SFPNOP in front of the
    # recording would move the schedule for the hand-written instruction inside, so the message is about both pairs.
    yield 'first before a recording with both', [*setup, *one, *rec([*one, *two], 1), *end], None, has([*one, *two])
    if pushed:
        yield 'both recorded, then played', [*setup, *rec([*one, *two], 0), *play([*one, *two]), *end], False, has([*one, *two])
        yield 'second behind a recording that is executed', [*setup, *rec(one, 1), *two, *end], True, has(one)
        yield 'first played', [*setup, *rec(one, 0), *play(one), *two, *end], True, has(one)
        # Two recordings: as neighbours in one the pass refuses them, because another function may play both.
        yield 'each played from its own recording', [*setup, *rec(one, 0), replay(n(one), n(two), 0, 1), *two, *play(one),
                                                     replay(n(one), n(two), 0, 0), *end], True, has(one, two)


def run_recorded(job):
    """Point 3 of ADR-015: a wait at the edge of a recording, and a message about a pair inside. Returns the positions that show something."""
    n, (row, name, setup, one, two), folder = job
    wrong, shown = [], 0
    for k, (where, items, can, chosen) in enumerate(positions(setup, one, two)):
        say = lambda text: wrong.append(f'{row} {name}, {where}: {text}')
        try:
            off, on = build(folder, f'r{n}-{k}', items, OFF), build(folder, f'r{n}-{k}', items)
            if not off.judge({row}, mixed=True):
                continue                                        # the position separates the two, as for a bundle
            shown += 1
            # Spec: PAS-replay_8. An error about a wait takes the place of this warning.
            if len(on.uncounted) != (0 if on.refused else chosen):
                say(f'{len(on.uncounted)} warnings that nobody counts what the compiler chose, expected {0 if on.refused else chosen}')
            if can and on.messages:
                say(f'a message, but a wait can be placed: {on.messages}')
            elif can and (left := on.judge({row}, mixed=True)):
                say(f'still there: {left[0][3]}')
            elif can is None and on.messages.count('a macro of vector instructions by') == 2:
                pass
            elif can is None and on.object_made and (left := on.outside()):
                say(f'the pair that can have a wait is still there: {left[0]}')
            elif not can and "inside a recording made by 'ttreplay'" not in on.messages:
                say('nobody is told')
            elif not can and on.messages.partition(';')[0].count("'") < 6:      # two instructions and ttreplay
                say(f'the message does not name both: {on.messages}')
            elif not can and on.messages.startswith('warning') and not re.search(r'does not know whether .*: if so, put ', on.messages):
                say(f'the warning does not say what is not known and what to do: {on.messages}')
        except Exception as e:
            say(f'{type(e).__name__}: {e}')
    if not shown:
        wrong.append(f'{row} {name}: no position shows the pair')
    return wrong, shown


def run_far(job):
    """A pair with a stored word that is made in another block. Returns the number of programs that show it."""
    n, (row, name, setup, one, two), folder = job
    wrong, shown, end = [], 0, [h('SFPNOP')]
    pair_ = [*setup, *one, *two, *end]
    for k, (where, blocks, others) in enumerate([
            ('constant in front of the loop', [([], [1]), ([*pair_, raw('BNE $x8, $x0, %bb.1')], [2, 1]), ([], [])], lambda w: []),
            ('another word on another path', [([raw('BNE $x8, $x0, %bb.2')], [1, 2]), ([], [2]), (pair_, [])], lambda w: [(1, w ^ 1)]),
            ('another instruction on two other paths', [([raw('BNE $x8, $x0, %bb.3')], [1, 3]), ([raw('BNE $x10, $x0, %bb.3')], [2, 3]), ([], [3]),
                                                        (pair_, [])], lambda w: [(b, T[n].encode({})) for b, n in ((1, 'SETDMAREG'), (2, 'SFPENCC'))])]):
        say = lambda text: wrong.append(f'{row} {name}, {where}: {text}')
        try:
            program = far(blocks, KEPT, others)
            off, on = build(folder, f'f{n}-{k}', program, OFF), build(folder, f'f{n}-{k}', program)
            path, only = f'{folder}/f{n}-{k}.mir', lambda r: r.judge({row}, mixed=True)
            if not judge_settled(path, open(path).read(), only):
                continue                                        # the pair depends on the bit that differs, and the checker does not know it
            shown += 1
            if on.messages:
                say(f'a message, but a wait can be placed: {on.messages}')
            elif left := judge_passed(on, path, only):
                say(f'still there: {left[0][3]}')
        except Exception as e:
            say(f'{type(e).__name__}: {e}')
    if not shown:
        wrong.append(f'{row} {name}: no program shows the pair with the word made elsewhere')
    return wrong, shown


def run_unknown(job):
    """A pair with something between that neither the pass nor the checker can read. Returns the number of programs that show it."""
    n, (row, name, setup, one, two), folder = job
    wrong, shown = [], 0
    for k, (what, between) in enumerate([('a stored word', push('x10')), ('two stored words', push('x10') * 2), ('a MOP', [h('MOP', mop_type=1)])]):
        say = lambda text: wrong.append(f'{row} {name}, {what} between them: {text}')
        items = [h('SFPNOP'), *setup, *one, *between, *two, h('SFPNOP')]
        try:
            off, on = build(folder, f'u{n}-{k}', items, OFF), build(folder, f'u{n}-{k}', items)
            if not off.judge({row}, mixed=True):
                continue                                        # one instruction of any kind is enough, and the checker counts it as one
            shown += 1
            if on.refused:
                say(f'refused: {on.refused}')
            elif left := on.judge({row}, mixed=True):
                say(f'still there: {left[0][3]}')
        except Exception as e:
            say(f'{type(e).__name__}: {e}')
    return wrong, shown


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('rows', nargs='*')
    ap.add_argument('--keep')
    ap.add_argument('--llvm-test')
    ap.add_argument('--llvm-messages')
    a = ap.parse_args()
    if a.llvm_test:
        sys.exit(llvm_test(a.llvm_test))
    if a.llvm_messages:
        sys.exit(llvm_messages(a.llvm_messages))
    evidence.start('b6.rows', target='none')
    listed = re.findall(r'^\| (HAZ-\d{3}) \|(?!.*retired)', open(os.path.join(ROOT, 'spec', 'hazards.md')).read(), re.M)
    wrong = [f'{r}: no case' for r in listed if r not in {x[0] for x in CASES}]
    with tempfile.TemporaryDirectory() as t:
        folder = a.keep or t
        os.makedirs(folder, exist_ok=True)
        jobs = [(n, x, folder) for n, x in enumerate(CASES) if not a.rows or x[0] in a.rows]
        def in_order(function, jobs):
            return [r for _, r in sorted(pool.each(function, jobs, int(os.environ.get('CPUS', 8)), name=lambda j: j[1][:2]), key=lambda x: x[0])]
        wrong += [w for r in in_order(run, jobs) for w in r]
        again = in_order(run_recorded, [(n, x, folder) for n, x in enumerate(RECORDED) if not a.rows or x[0] in a.rows])
        wrong += [w for r, _ in again for w in r]
        words = [(n, x, folder) for n, x in enumerate(RECORDED) if any(is_stored(i) for i in [*x[3], *x[4]])]
        elsewhere = in_order(run_far, [j for j in words if not a.rows or j[1][0] in a.rows])
        wrong += [w for r, _ in elsewhere for w in r]
        unknown = in_order(run_unknown, [(n, x, folder) for n, x in enumerate(RECORDED) if not a.rows or x[0] in a.rows])
        wrong += [w for r, _ in unknown for w in r]
    for w in wrong:
        print('   ', w)
    failed = {w.split(' ')[0].rstrip(':') for w in wrong}
    ids = {j[1][0] for j in jobs} | failed
    chosen = {j[1][0] for j in jobs if 'chosen' in j[1][2]}
    print(f'rows: {len(ids)} rows, {len(chosen)} of them with an instruction of the compiler, {len(jobs)} pairs with and without the wait, {len(wrong)} wrong')
    print(f'rows: {len(again)} pairs of the compiler inside and at the edges of recordings, {sum(s for _, s in again)} programs')
    print(f'rows: {len(elsewhere)} pairs of the compiler with a stored word that is made in another block, {sum(s for _, s in elsewhere)} programs')
    print(f'rows: {len(unknown)} pairs of the compiler with something unknown between them, {sum(s for _, s in unknown)} programs')
    print('rows: covers ' + ' '.join(sorted(ids - failed)))
    print('rows FAIL' if wrong else 'rows PASS')
    evidence.write('b6.rows', target='none', ids=ids, failed_ids=failed, failures=wrong, seed='none, the cases are fixed', compilers=compilers(),
                   counts={'rows': len(ids), 'rows_with_chosen': len(chosen), 'pairs': len(jobs), 'recorded': sum(s for _, s in again), 'word_made_elsewhere': sum(s for _, s in elsewhere),
                           'unknown_between': sum(s for _, s in unknown)},
                   notes='Shows that LLVM puts the wait of spec/hazards.md in, not that the wait is right on the chip. Only the card shows that.')
    sys.exit(bool(wrong))
