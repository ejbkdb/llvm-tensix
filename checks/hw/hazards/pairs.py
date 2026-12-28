"""Pairs of vector instructions for the rows HAZ-001 to HAZ-029, HAZ-040 to HAZ-048, HAZ-060, HAZ-061, HAZ-063, HAZ-064, HAZ-066, HAZ-068, HAZ-069, HAZ-089, HAZ-095 and HAZ-096 of spec/hazards.md, written with the encoder of S1's instruction table."""
import os, sys
sys.path.insert(0, f'{os.path.dirname(os.path.abspath(__file__))}/../../hazards')
from table import load
T = load()


def w(name, **f):
    return f'.ttinsn {T[name].encode(f):#x}'


def constant(reg, value):
    """Any 32 bits into every lane of a register."""
    return [w('SFPLOADI', vd=reg, imm16=value & 0xffff, mod0=10), w('SFPLOADI', vd=reg, imm16=value >> 16, mod0=8)]


NOP, SFPNOP, FAR = '.ttinsn 0x02000000', w('SFPNOP'), 7   # address mode 7 leaves the counters alone
mov = lambda d, c: w('SFPMOV', vd=d, vc=c)


def template(i, word):
    return constant(0, word) + [SFPNOP, w('SFPCONFIG', vd=i), SFPNOP]


def macro(simple=0, mad=0, rounding=0, store=0, templates=()):
    """Sequence 0 and the templates it needs, delays in cycles."""
    out = [x for i, t in enumerate(templates) for x in template(i, T[t[0]].encode(t[1]))]
    return out + constant(0, simple | mad << 8 | rounding << 16 | store << 24) + [SFPNOP, w('SFPCONFIG', vd=4), SFPNOP, w('SFPCONFIG', vd=8, imm16=0, mod1=1)] + [SFPNOP] * 3


def seq(pick, delay=0, vd16=0, vb=0):
    return pick | delay << 3 | vd16 << 6 | vb << 7


LOADMACRO = w('SFPLOADMACRO', vd=1, mod0=4, addr_mod=FAR)       # from dst_reg[0]
NOT, MOV, ABS = ('SFPNOT', dict(vd=1, vc=2)), ('SFPMOV', dict(vd=1, vc=2)), ('SFPABS', dict(vd=1, vc=2))
MAD = w('SFPMAD', vd=1, va=2, vb=3, vc=4)
USUAL = [('nothing', []), ('SFPNOP', [SFPNOP]), ('NOP', [NOP])]
APART = [(f'{n} SFPNOP' if n else 'nothing', [SFPNOP] * n) for n in range(5)]  # both ways to issue them and three counters each fit in V3's 32 output vectors
P = []


def pair(row, name, first, second, results, before=(), after=(), gaps=USUAL, enough=1, constants=(), swapped=False, drop='first', unpack=False, alone=None, still=0):
    """enough: from this gap on, or for which gaps, the row promises the right result. swapped: the second is issued before the first.
    unpack: the pair uses the unpackers with a set-up of unpack.h: 'Unpack' for unpacker 0 to Dst, 'ToSrcB' and 'ToSrcA' also for those, 'ToL1' also for a pack.
    drop: which one is left out to see what its loss looks like. alone: the text that runs instead of the pair for that, if one of the two is not enough.
    still: how many of the results that loss cannot change. Any other result has to show it, or the pair proves nothing about it."""
    one = lambda x: [x] if isinstance(x, str) else list(x)
    P.append(dict(row=row, name=name, first=one(first), second=one(second), results=results, before=[x for r, v in constants for x in constant(r, v)] + one(before),
                  after=one(after), gaps=gaps, swapped=swapped, drop=drop, alone=None if alone is None else one(alone), still=still, unpack=unpack, enough=enough if callable(enough) else lambda n: n >= enough))


pair('HAZ-001', 'SFPMAD, SFPAND', MAD, w('SFPAND', vd=5, vc=6, vb=1, mod1=1), [5])
pair('HAZ-002', 'SFPMAD, SFPOR', MAD, w('SFPOR', vd=5, vc=6, vb=1, mod1=1), [5])
pair('HAZ-003', 'SFPMAD, SFPARECIP', MAD, w('SFPARECIP', vd=5, vc=6, vb=1, mod1=1), [5])
ADD6 = w('SFPIADD', vd=1, vc=6, mod1=4)
pair('HAZ-004', 'SFPMAD, SFPIADD', MAD, ADD6, [1])
for n, f in (('SFPADD', dict(va=10, vb=2, vc=3)), ('SFPMUL', dict(va=2, vb=3, vc=9)), ('SFPMUL24', dict(va=2, vb=3, vc=9)), ('SFPADDI', dict(imm16=0x4049)),
             ('SFPMULI', dict(imm16=0x4049)), ('SFPLUT', {}), ('SFPLUTFP32', {})):
    pair('HAZ-004', f'{n}, SFPIADD', w(n, vd=1, **f), ADD6, [1])
pair('HAZ-005', 'SFPMAD, SFPSHFT', MAD, w('SFPSHFT', vd=1, vc=6), [1], constants=[(6, 3)])
pair('HAZ-006', 'SFPMAD, SFPCONFIG of L11', w('SFPMAD', vd=0, va=2, vb=3, vc=4), w('SFPCONFIG', vd=11), [5], after=[mov(5, 11), w('SFPCONFIG', vd=11, mod1=1)])
pair('HAZ-007', 'SFPMAD, SFPSETEXP', MAD, w('SFPSETEXP', vd=1, vc=6), [1])
pair('HAZ-008', 'SFPMAD, SFPSETMAN', MAD, w('SFPSETMAN', vd=1, vc=6), [1])
pair('HAZ-009', 'SFPMAD, SFPSETSGN', MAD, w('SFPSETSGN', vd=1, vc=6), [1])
pair('HAZ-010', 'SFPMAD, SFPSWAP, as VD', MAD, w('SFPSWAP', vd=1, vc=6, mod1=1), [1, 6])
pair('HAZ-010', 'SFPMAD, SFPSWAP, as VC', MAD, w('SFPSWAP', vd=6, vc=1, mod1=1), [1, 6])
for m, r in ((2, 3), (3, 5), (4, 5)):
    pair('HAZ-011', f'SFPMAD, SFPSHFT2 mode {m}', MAD, w('SFPSHFT2', vd=5, vc=1, mod1=m), [r])
pair('HAZ-012', 'SFPMAD, SFPSHFT2 mode 5', MAD, w('SFPSHFT2', vd=5, vc=6, vb=1, mod1=5), [5])
pair('HAZ-012', 'SFPMAD, SFPSHFT2 mode 7', MAD, w('SFPSHFT2', vd=5, vc=6, vb=1, mod1=7), [5])
pair('HAZ-013', 'SFPMAD, SFPSHFT2 mode 6', MAD, w('SFPSHFT2', vd=5, vc=6, imm12=1, mod1=6), [5])
pair('HAZ-014', 'SFPMAD, SFPLOADI upper', MAD, w('SFPLOADI', vd=1, imm16=7, mod0=8), [1])
pair('HAZ-014', 'SFPMAD, SFPLOADI lower', MAD, w('SFPLOADI', vd=1, imm16=7, mod0=10), [1])
pair('HAZ-015', 'SFPMAD, SFPLOAD lower', MAD, w('SFPLOAD', vd=1, mod0=14, addr_mod=FAR), [1])
pair('HAZ-015', 'SFPMAD, SFPLOAD upper', MAD, w('SFPLOAD', vd=1, mod0=15, addr_mod=FAR), [1])
LUT = w('SFPLUTFP32', vd=5, mod1=10)
pair('HAZ-016', 'SFPMAD of L7, SFPLUTFP32 to the register L7 names', w('SFPMAD', vd=7, va=10, vb=3, vc=9), LUT, [4, 6],
     constants=[(7, 0x3f800004), (3, 0x3f800006)])
pair('HAZ-017', 'SFPLUTFP32 to the register L7 names, SFPMOV of it', LUT, mov(4, 1), [4], constants=[(7, 0x3f800001)])
RUN = [LOADMACRO] + [SFPNOP] * 3                                 # shows in L1 what template 0 holds
pair('HAZ-020', 'SFPCONFIG of LaneConfig, SFPMOV with VD 12', w('SFPCONFIG', vd=15, imm16=2, mod1=1), w('SFPMOV', vd=12, vc=2), [1],
     before=macro(seq(4), templates=[NOT]), after=[w('SFPCONFIG', vd=15, imm16=0, mod1=1)] + [SFPNOP] * 2 + RUN)
pair('HAZ-023', 'SFPCONFIG of template 0, SFPMOV with VD 13', w('SFPCONFIG', vd=0), w('SFPMOV', vd=13, vc=2), [1],
     before=macro(seq(4), templates=[ABS]) + constant(0, T['SFPNOT'].encode(NOT[1])), after=RUN)
# The scheduled SFPNOT or SFPABS executes 3 cycles after its SFPLOADMACRO. With nothing between, SFPCONFIG is 2 cycles ahead of it, with one
# SFPNOP directly ahead: that is the row's case. From two on it comes too late, and the old template is right. So only two gaps are tried,
# the pair is written with SFPCONFIG as the first, and `tried` gives the real order.
pair('HAZ-022', 'SFPCONFIG of template 0, scheduled instruction from it, 2 or 1 cycles later', w('SFPCONFIG', vd=0), LOADMACRO, [1],
     before=macro(seq(4, 2), templates=[ABS]) + constant(0, T['SFPNOT'].encode(NOT[1])),
     gaps=[('2 cycles', []), ('1 cycle', [SFPNOP])], enough=lambda n: n == 0, swapped=True)
pair('HAZ-025', 'SFPLOADMACRO of SFPNOT with delay 1, SFPABS', LOADMACRO, w('SFPABS', vd=5, vc=6), [1, 5], before=macro(seq(4, 1), templates=[NOT]), gaps=APART, enough=2, still=1)
TMAD = 'SFPMAD', dict(vd=1, va=10, vb=2, vc=3)
pair('HAZ-027', 'SFPLOADMACRO of SFPMAD with delay 1, SFPMOV of the result', LOADMACRO, mov(5, 1), [5], before=macro(mad=seq(4, 1), templates=[TMAD]), gaps=APART, enough=3)
pair('HAZ-027', 'SFPMAD, SFPLOADMACRO of SFPIADD on its result', w('SFPMAD', vd=6, va=2, vb=3, vc=4), LOADMACRO, [1],
     before=macro(seq(4, 0), templates=[('SFPIADD', dict(vd=6, vc=6, mod1=4))]), enough=1)
TSWAP = 'SFPSWAP', dict(vd=1, vc=2, mod1=1)
pair('HAZ-028', 'SFPLOADMACRO of SFPSWAP, SFPMAD', LOADMACRO, w('SFPMAD', vd=5, va=6, vb=6, vc=6), [1, 5], before=macro(seq(4), templates=[TSWAP]), gaps=APART, enough=2, still=1)
pair('HAZ-028', 'SFPLOADMACRO of SFPSWAP, SFPABS', LOADMACRO, w('SFPABS', vd=5, vc=6), [1, 5], before=macro(seq(4), templates=[TSWAP]), gaps=APART, enough=2, still=1)
pair('HAZ-029', 'SFPLOADMACRO of SFPSHFT2 mode 3, SFPABS', LOADMACRO, w('SFPABS', vd=5, vc=6), [1, 5],
     before=macro(rounding=seq(4), templates=[('SFPSHFT2', dict(vd=1, vc=2, mod1=3))]), gaps=APART, enough=2, still=1)


# The matrix unit and the source register banks. Rows 224 to 255 of Dst are free: T and U are blocks in it, S1 and S2 hold data for SrcA and SrcB.
T_, U, S1, S2 = 232, 224, 240, 248
ld = lambda reg, row: w('SFPLOAD', vd=reg, imm13=row, mod0=4, addr_mod=FAR)
st = lambda reg, row: w('SFPSTORE', vd=reg, imm13=row, mod0=4, addr_mod=FAR)
WAIT = lambda block, *conds: w('STALLWAIT', stall_res=1 << block, wait_res=sum(1 << c for c in conds))
CLEAR = lambda unp, give: w('UNPACR_NOP', Unpacker_Select=unp, Set_Dvalid=give, Stall_Clr_Cntrl=1, Unpack_Pop=1)   # zeros
TAKE = w('SETRWC', clear_ab_vld=3, BitMask=0)                   # gives both banks back
DATA = [st(7, T_), st(6, U), st(4, S1), st(5, S2), WAIT(6, 11)]
TO_A, TO_B = w('MOVD2A', src=0, addr_mode=FAR, instr_mod=2, dst=S1), w('MOVD2B', src=0, addr_mode=FAR, instr_mod=2, dst=S2)
BANKS = DATA + [CLEAR(0, 1), CLEAR(1, 1), WAIT(6, 7, 8), TO_A, TO_B]
add = lambda row: w('ELWADD', addr_mode=FAR, dst=row)
a2d = lambda row: w('MOVA2D', addr_mode=FAR, instr_mod=2, dst=row)
b2d = lambda row, src=0: w('MOVB2D', src=src, addr_mode=FAR, movb2d_instr_mod=4, dst=row)
d2b = lambda row, src: w('MOVD2B', src=src, addr_mode=FAR, instr_mod=2, dst=row)
nops = lambda *n: [(f'{k} NOP' if k else 'nothing', [NOP] * k) for k in n]
END = [WAIT(8, 4), TAKE]
STORE_NEW = [w('SFPMAD', vd=1, va=2, vb=3, vc=4), st(1, T_)]     # the hardware holds this store back, for L1 comes late
for name, x in (('ELWADD', add(T_)), ('MOVA2D', a2d(T_))):
    pair('HAZ-047', f'{name}, SFPLOAD of its rows', x, ld(5, T_), [5], before=BANKS, after=END, gaps=nops(0, 1, 2, 3, 4), enough=3)
pair('HAZ-048', 'held SFPSTORE, MOVA2D to its rows', STORE_NEW, a2d(T_), [5], before=BANKS, after=END + [ld(5, T_)], gaps=nops(0, 1, 2, 3), drop='second')
pair('HAZ-048', 'held SFPSTORE, MOVD2B of its rows', STORE_NEW, d2b(T_, 8), [5], before=BANKS, after=[WAIT(6, 4), b2d(U, 8)] + END + [ld(5, U)], gaps=nops(0, 1, 2, 3))
pair('HAZ-024', 'ELWADD, SFPLOADMACRO that loads its rows', add(T_), w('SFPLOADMACRO', vd=1, mod0=4, addr_mod=FAR, imm10=T_), [1],
     before=BANKS + macro(seq(4), templates=[('SFPABS', dict(vd=1, vc=1))]), after=END, gaps=nops(0, 1, 2, 3, 4), enough=3)
LATE = w('SFPLOADMACRO', vd=1, mod0=4, addr_mod=FAR, imm10=T_)
WAITING = BANKS + macro(seq(4), store=seq(3, 7), templates=[NOT])  # loads the rows, inverts L1, stores it 8 cycles later
pair('HAZ-026', 'SFPLOADMACRO with a store at delay 7, MOVB2D to the same half', LATE, b2d(U), [5], before=WAITING, after=END + [ld(5, U)],
     gaps=nops(0, 2, 4, 6, 10), enough=10, drop='second')
pair('HAZ-026', 'SFPLOADMACRO with a store at delay 7, MOVD2B of its rows', LATE, d2b(T_, 8), [5], before=WAITING, after=[WAIT(6, 4), b2d(U, 8)] + END + [ld(5, U)],
     gaps=nops(0, 2, 4, 6, 10), enough=10)
# Unpacker 0 wrote Dst last, for V3. So a SrcA bank may be given only together with a clear (SrcASrcB.md, "giving SrcA").
C = lambda c: nops(0, 1, 3) + [('STALLWAIT', [WAIT(6, c), NOP, NOP, NOP, NOP])]
pair('HAZ-060', 'UNPACR_NOP that clears and gives SrcA, MOVB2A', CLEAR(0, 1), w('MOVB2A', srca=0, addr_mode=FAR, instr_mod=2, srcb=0), [5],
     before=DATA + [CLEAR(1, 1), WAIT(6, 8), TO_B], after=[a2d(U)] + END + [ld(5, U)], gaps=C(7), enough=5, drop='second')
pair('HAZ-060', 'UNPACR_NOP that clears and gives SrcA, MOVD2A', CLEAR(0, 1), TO_A, [5],
     before=DATA + [CLEAR(1, 1), WAIT(6, 8)], after=[a2d(U)] + END + [ld(5, U)], gaps=C(7), enough=5, drop='second')
pair('HAZ-061', 'UNPACR_NOP that clears and gives SrcB, MOVD2B', CLEAR(1, 1), TO_B, [5],
     before=DATA + [CLEAR(0, 1), WAIT(6, 7)], after=[b2d(U)] + END + [ld(5, U)], gaps=C(8), enough=5, drop='second')


# Unpacker 0 writes 16 rows of Dst from row 144 on (unpack.h), the last four rows last. L6 lies there before.
UN = lambda zeros=0: w('UNPACR', OvrdThreadId=1, ZeroWrite2=zeros, Last=1)
AREA = [r + h for r in range(144, 160, 4) for h in (0, 2)]
LAST = 156
JUNK = [st(6, r) for r in AREA] + [WAIT(3, 4, 11)]
SUM = [WAIT(8, 1, 4), ld(5, AREA[0])] + [x for r in AREA[1:] for x in (ld(6, r), w('SFPXOR', vd=5, vc=6))]   # every row of the area
G = lambda block, cond: nops(0, 1, 3) + [('STALLWAIT', [WAIT(block, cond), NOP, NOP, NOP, NOP])]
U1 = dict(unpack='Unpack', enough=5)
# These go wrong only if both write in the same cycle, and the unpacker starts to write long after its UNPACR was issued. So the other
# instruction comes 100 times in a row. One lost row of the unpack shows in the sum. (24 times were over before the unpacker wrote.)
# In HAZ-044 the two do not meet in one thread for the same reason.
MANY = 100
for name, x in (('MOVB2D', b2d(T_)), ('MOVA2D', a2d(T_))):
    for what, lose in (('', 'the unpack'), (', are the moves there', 'the moves')):      # apart, so that each has to show its loss
        both = dict(before=BANKS + JUNK, after=END + [ld(4, T_)] + SUM, still=1, **U1)
        pair('HAZ-040', f'UNPACR to Dst, 100 {name} to other rows{what}', UN(), [x] * MANY, [4, 5], gaps=G(6, 1), drop='first' if lose == 'the unpack' else 'second', **both)
        pair('HAZ-044', f'100 {name}, UNPACR to other rows of Dst{what}', [x] * MANY, UN(), [4, 5], gaps=G(3, 4), drop='second' if lose == 'the unpack' else 'first', **both)
pair('HAZ-041', 'UNPACR to Dst, SFPLOAD of its last rows', UN(), ld(4, LAST), [4], before=JUNK, gaps=G(8, 1), **U1)
pair('HAZ-041', 'UNPACR to Dst, SFPLOADMACRO that loads its last rows', UN(), w('SFPLOADMACRO', vd=1, mod0=4, addr_mod=FAR, imm10=LAST), [1],
     before=JUNK + macro(seq(4), templates=[('SFPABS', dict(vd=1, vc=1))]), gaps=G(8, 1), **U1)
pair('HAZ-041', 'UNPACR to Dst, MOVD2B of its last rows', UN(), d2b(LAST, 8), [5], before=BANKS + JUNK, after=[WAIT(6, 4), b2d(U, 8)] + END + [ld(5, U)], gaps=G(6, 1), **U1)
# When does the unpacker write? The gap from which its first and its last rows are new. HAZ-040 and HAZ-043 need this to know that they overlap.
for name, row in (('first', AREA[0]), ('last', LAST)):
    pair('HAZ-041', f'UNPACR to Dst, SFPLOAD of its {name} rows, how long', UN(), ld(4, row), [4], before=JUNK, gaps=nops(6, 12, 20, 40, 80), unpack='Unpack',
         enough=lambda n: False)
pair('HAZ-042', 'UNPACR to Dst, SFPSTORE to its last rows', UN(), st(4, LAST), [5], before=JUNK, after=[ld(5, LAST)], gaps=G(8, 1), drop='second', **U1)
# Every macro stores ~L2, by way of the staging register, and nothing it has loaded. A macro that inverts and stores the row it loads would
# leave a value that depends on how fast the 100 are issued: it differs when their code is not cached yet, with or without a hazard.
SAME = macro(seq(4, 0, vd16=1, vb=1), store=seq(3, 7, vd16=1), templates=[NOT])
for what, drop in (('', 'first'), (', are the stores there', 'second')):      # the row is about the unpack. The other one shows that a lost store would be seen
    pair('HAZ-043', f'UNPACR to Dst, 100 SFPLOADMACRO with a store to other rows of the half{what}', UN(), [LATE] * MANY, [4, 5], before=BANKS + JUNK + SAME,
         after=END + [ld(4, T_)] + SUM, gaps=G(8, 1), drop=drop, still=1, **U1)
pair('HAZ-068', 'UNPACR, UNPACR that writes zeros', UN(), UN(1), [5], before=JUNK, after=SUM, gaps=G(3, 1), drop='second', **U1)
pair('HAZ-068', 'UNPACR that writes zeros, UNPACR', UN(1), UN(), [5], before=JUNK, after=SUM, gaps=G(3, 1), drop='second', **U1)
# The scalar unit writes over the last 16 bytes of the unpacker's input. That form of store has no known use on Blackhole (STOREIND.md:65). It
# shows from which distance on the unpacker has read everything. Registers and address: unpack.h.
STORE = lambda reg: w('STOREIND', MemHierSel=1, OffsetIndex=2 * 21, DataRegIndex=reg, AddrRegIndex=20)
pair('HAZ-096', 'UNPACR to Dst, STOREIND over the end of its input', UN(), STORE(56), [4, 5], before=JUNK,
     after=[STORE(24), WAIT(0, 0), WAIT(8, 1, 4), ld(4, LAST), ld(5, LAST + 2)], gaps=nops(0, 3, 6, 12) + G(5, 1)[-1:], unpack='Unpack', enough=lambda n: n == 5)
pair('HAZ-069', 'UNPACR to Dst, SETC16 of SetOvrdWithAddr', UN(), w('SETC16', setc16_reg=5, setc16_value=4), [5], before=JUNK,
     after=[WAIT(7, 1), w('SETC16', setc16_reg=5, setc16_value=0)] + SUM, gaps=G(7, 1), **U1)

# Unpacks to SrcB and SrcA (ToSrcB and ToSrcA in unpack.h). Both banks are zero before, so whatever an unpack did not write shows as zero.
OF_A, OF_B = w('SETRWC', clear_ab_vld=1, BitMask=0), w('SETRWC', clear_ab_vld=2, BitMask=0)       # gives one bank back
ZEROS = lambda unp, cond, back: [CLEAR(unp, 1), WAIT(6, cond), back] * 2
UN_B, UN_A = w('UNPACR', Unpack_block_selection=1, Last=1), w('UNPACR', OvrdThreadId=1, CfgContextId=1, SetDatValid=1, Last=1)
GIVE_B = w('SETDVALID', setvalid=2)
LAST_B = [WAIT(6, 8), b2d(U, 12), WAIT(8, 4), OF_B, ld(5, U)]       # rows 12 to 15, the last that the unpack writes
TO_SRCB, TO_SRCA = [dict(unpack=x, enough=5) for x in ('ToSrcB', 'ToSrcA')]
pair('HAZ-063', 'UNPACR to SrcB, SETDVALID', UN_B, GIVE_B, [5], before=ZEROS(1, 8, OF_B), after=LAST_B, gaps=G(0, 2), **TO_SRCB)
pair('HAZ-064', 'UNPACR to SrcB, ZEROSRC of the same bank', UN_B, w('ZEROSRC', src_mask=2), [5], before=ZEROS(1, 8, OF_B), after=[WAIT(0, 2, 4), GIVE_B] + LAST_B,
     gaps=G(6, 2), drop='second', **TO_SRCB)
# The last writes to Dst, which begins at row 144, would land in SrcA at their row modulo 64. They lie behind what the unpack to SrcA writes, which begins at row 0.
a2d_from = lambda row: w('MOVA2D', src=row, addr_mode=FAR, instr_mod=2, dst=U)
SEE = lambda dst, row: [WAIT(6, 1, 7), a2d_from(row), WAIT(8, 1, 4), OF_A, ld(4, dst), ld(5, U + 4)]     # four rows of Dst, and rows row + 4 to row + 7 of SrcA
EMPTY = CLEAR(0, 1)                                              # gives a bank of zeros instead of the unpacked one
for n in (128, 256, 512):       # this thread's own counters, so that the length of both can be chosen. The fault of the chip depends on the length of the first
    X = w('SETADCXX', CntSetMask=1, x_end2=n - 1, x_start=0)
    U_D, U_A = w('UNPACR', OvrdThreadId=1, AddrCntContextId=1, Last=1), w('UNPACR', OvrdThreadId=1, AddrCntContextId=1, CfgContextId=1, SetDatValid=1, Last=1)
    dst, mine, stray = 144 + n // 16 - 4, min(n // 16, 16) - 8, 16 + n // 16 - 8      # SrcA takes 16 rows. Writes to Dst that go astray land in it from row 16
    for name, one_, two in ((f'UNPACR of {n} words to Dst, UNPACR to SrcA', U_D, U_A), (f'UNPACR of {n} words to SrcA, UNPACR to Dst', U_A, U_D)):
        for what, row, results, still in (('Dst and the rows of SrcA behind', stray, [4, 5], 1), ('SrcA', mine, [5], 0)):      # apart, so that each has to show its loss
            pair('HAZ-066', f'{name}: {what}', one_, two, results, before=[X] + ZEROS(0, 7, OF_A) + JUNK, after=SEE(dst, row), gaps=G(3, 1),
                 alone=[EMPTY], still=still, **TO_SRCA)

# A PACR of rows 232 to 235 (T_) in this thread, and an unpack that brings the packed words to the rows from LAST on (ToL1 in unpack.h). Before each
# pair L1 holds other words, those of L7.
PACK = w('PACR', ReadIntfSel=15, Last=1)
FILL = lambda reg: [st(reg, T_), st(reg, T_ + 2), WAIT(2, 11)]
OTHER = FILL(7) + [PACK, WAIT(8, 3)]
SEE_L1 = [WAIT(3, 3, 4), UN(), WAIT(8, 1, 4), ld(4, LAST), ld(5, LAST + 2)]
TO_L1 = dict(unpack='ToL1', enough=5)
pair('HAZ-045', 'PACR, MOVA2D to its rows', PACK, a2d(T_), [4, 5], before=BANKS + OTHER + FILL(6), after=SEE_L1 + END, gaps=G(6, 3), **TO_L1)
pair('HAZ-045', 'PACR, SFPSTORE to its rows', PACK, st(5, T_), [4, 5], before=OTHER + FILL(6), after=SEE_L1, gaps=G(8, 3), **TO_L1)
for name, x in (('MOVA2D', a2d(T_)), ('MOVB2D', b2d(T_))):
    pair('HAZ-046', f'ELWADD to other rows and {name}, PACR of its rows', [add(U), x], PACK, [4, 5], before=BANKS + OTHER + FILL(6), after=SEE_L1 + END, gaps=G(2, 4), **TO_L1)
pair('HAZ-089', 'PACR, WRCFG of the edge mask', PACK, w('WRCFG', GprAddress=22, CfgReg=24), [4, 5], before=OTHER + FILL(6),
     after=[WAIT(7, 3), w('WRCFG', GprAddress=23, CfgReg=24), NOP, NOP] + SEE_L1, gaps=G(7, 3), **TO_L1)
pair('HAZ-095', 'PACR, UNPACR of the same L1 bytes', PACK, UN(), [4, 5], before=OTHER + FILL(6) + JUNK, after=[WAIT(8, 1, 4), ld(4, LAST), ld(5, LAST + 2)], gaps=G(3, 3), **TO_L1)
pair('HAZ-096', 'UNPACR to Dst, PACR over the end of its input', UN(), PACK, [4, 5], before=OTHER + FILL(6) + JUNK, after=[WAIT(8, 1, 3, 4), ld(4, LAST), ld(5, LAST + 2)],
     gaps=G(2, 1), **TO_L1)


def cases(p):
    """(how the pair is issued, gap, is the gap what the row asks for): from the program, and from the replay buffer at one per cycle."""
    fits = lambda g: len(p['first'] + g[1] + p['second']) <= 32      # the replay buffer
    return [(how, g[0], p['enough'](len(g[1]))) for how in ('pushed', 'replayed') for g in p['gaps'] if how == 'pushed' or fits(g)]


def program(p, here):
    s = lambda x: '"' + '\\n'.join(x) + '"' if x else '""'
    case = []
    if 3 * len(cases(p)) > 32:
        raise SystemExit(f'{p["row"]}, {p["name"]}: {len(cases(p))} cases need more than the 32 result vectors')
    for k, (how, gap, _) in enumerate(cases(p)):
        a, b = (p['second'], p['first']) if p['swapped'] else (p['first'], p['second'])
        text = a + dict(p['gaps'])[gap] + b
        case.append(f'    tries({k}, [] {{ asm volatile({s(text)}); }});' if how == 'pushed' else
                    f'    asm volatile({s([w("REPLAY", start_idx=0, len=len(text), load_mode=1)] + text)});\n'
                    f'    tries({k}, [] {{ asm volatile({s([w("REPLAY", start_idx=0, len=len(text))])}); }});')
    return f'''// {p['row']}: {p['name']}. Written by pairs.py.
#define BEFORE {s(p['before'])}
#define FIRST {s(p['first'])}
#define SECOND {s(p['second'])}
#define WITHOUT {s(p['alone']) if p['alone'] else 'FIRST' if p['drop'] == 'second' else 'SECOND'}
#define AFTER {s(p['after'])}
#define RESULTS {', '.join(map(str, p['results']))}
#include "{here}/v3.h"
// L0 to L7 from eight of the 32 input vectors, other ones in every try.
INLINE void set_up(int i) {{ for (int r = 0; r < 8; r++) TT_SFPLOAD(r, RAW, ckernel::ADDR_MOD_7, ROW_IN((i + r) & 31)); }}
#define SETUP(i) set_up(i)
#include "{here}/{'unpack.h' if p['unpack'] else 'pair.h'}"
void program() {{
    {f'{p["unpack"]} unpacker;' if p['unpack'] else ''}
    IMPLIED(1);
''' + '\n'.join(case) + '\n    QUIET;\n    IMPLIED(0);\n    TTI_SFPCONFIG(0, 15, 1);\n    TTI_SFPNOP;\n}\n'
