"""One rule per row of spec/hazards.md: which instruction starts the danger, which one meets it, and what ends it.

A Rule is followed from its first instruction along every path of the program (check.py does that). It ends when
  - an instruction is reached that a STALLWAIT in between holds back until the first instruction's unit is idle,
  - its own `ends` says so (a TTSync wait, a matrix unit instruction that waits for the bank, ...),
  - more than `within` Tensix instructions were issued, or
  - the same danger starts again, because the later start covers the earlier one.
What it relies on: spec/instructions.yaml for what each instruction reads and writes, spec/hazards.md for the conditions.
What it leaves out: Dst rows, addresses in L1 and timing. A binary does not show them, so the rows marked `state` report "nothing orders
these two". The rows about instructions that SFPLOADMACRO schedules (HAZ-022, HAZ-025 to HAZ-029) are in macro.py.
"""
from program import CONFIG_WORDS

SCALAR, UNP0, UNP1, PACK, FPU, SRCA_VALID, SRCB_VALID, RISCV, SFPU, CFG = [1 << i for i in (0, 1, 2, 3, 4, 7, 8, 10, 11, 12)]
NOTHING = 0      # no STALLWAIT condition helps
ARITHMETIC = {'MVMUL', 'DOTPV', 'ELWADD', 'ELWSUB', 'ELWMUL', 'GAPOOL', 'GMPOOL'}
SEED = 186       # PRNG_SEED_Seed_Val


def is_(v, *wanted):
    """v is one of the wanted values, or unknown."""
    return v is None or v in wanted


def bit(v, n):
    return v is None or bool(v >> n & 1)


# Configuration an unpacker does not read, by unpacker: THCON_SEC of the other one (UNPACR_Regular.md indexes it with WhichUnpacker), except
# the two words both read (UNPACR_Regular.md:439, 657).
OTHER_UNPACKER = [set(range(112, 160)) - {120}, set(range(64, 112)) - {70}]

# Configuration that SFPLOAD and SFPSTORE read, by themselves or for the row of Dst they get. No other vector instruction uses Dst but SFPLOADMACRO,
# which is a load and can schedule a store. The numbers are those of cfg_defines.h, the same for both configuration states. Words that belong to
# a thread and not to a state (ThreadConfig) are written by SETC16 only, and are no part of this.
VECTOR_READS = {
    0,      # ALU_FORMAT_SPEC_REG_*: override of the format (SFPLOAD.md:99, SFPSTORE.md:100)
    1,      # ALU_FORMAT_SPEC_REG1_SrcB, ALU_ACC_CTRL_SFPU_Fp32_enabled (SFPLOAD.md:96-99, SFPSTORE.md:97-100)
    6,      # DEST_REGW_BASE_Base (SFPLOAD.md:115, SFPSTORE.md:116)
    7,      # DEST_SP_BASE_Base (SFPLOAD.md:121-128, SFPSTORE.md:119)
    220,    # DEST_ACCESS_CFG_remap_addrs and _swizzle_32b: where a row of Dst is (Dst.md:72-83)
}


# What an instruction does, as far as the rows ask

def dst_write(w):
    return w.unit == 'matrix' and 'dst' in w.writes


def dst_read(w):
    return w.unit == 'matrix' and 'dst' in w.reads


def dst_access(w):
    return dst_write(w) or dst_read(w)


def loads_dst(w):
    """An SFPLOAD that reads Dst. One with VD 8 or above does not: the whole read stands behind `if (VD < 8)` (SFPLOAD.md:132). tt-metal's TTI_ADDRMOD_ONLY is one, for what
    it does to the counters."""
    return w.name == 'SFPLOAD' and is_(w.f['vd'], *range(8))


def two_cycles(w):
    """In the next cycle the vector unit takes only SFPNOP and holds back anything else (SFPSWAP.md:144, SFPSHFT2.md:231)."""
    return w.name == 'SFPSWAP' or w.name == 'SFPSHFT2' and is_(w.f['mod1'], 2, 3, 4)


def unpacker(w):
    """Unpackers (0, 1) the instruction may run on, if it writes SrcA, SrcB or Dst."""
    if w.name == 'UNPACR':
        s = w.f['Unpack_block_selection']
    elif w.name == 'UNPACR_NOP' and is_(w.f['Unpack_Pop'], 1):
        s = w.f['Unpacker_Select']
    else:
        return ()
    return (0, 1) if s is None else (s,)


def unpack_dst(w):
    return w.name == 'UNPACR' and 0 in unpacker(w)


def unit_idle(w):
    """The STALLWAIT conditions of the unit the instruction runs on."""
    if w.unit == 'unpacker':
        return sum((UNP0, UNP1)[u] for u in unpacker(w))
    return {'packer': PACK, 'matrix': FPU, 'vector': SFPU, 'scalar': SCALAR, 'config': CFG}.get(w.unit, NOTHING)


def gprs(regs):
    return {r[1] for r in regs if r[0] == 'G'}


def overlap(a, b):
    return bool(a and b and (None in a or None in b or a & b))


def config_words(w):
    """Words of the configuration the instruction writes, as {word: mask of bits}. {None: ...} if unknown."""
    f = w.f
    if w.name == 'WRCFG' or w.name in ('CFGSHIFTMASK', 'STREAMWRCFG'):
        r = f['CfgReg']
        if r is None:
            return {None: ~0}
        r %= CONFIG_WORDS
        return {x: ~0 for x in (range(r & ~3, (r & ~3) + 4) if w.name == 'WRCFG' and f['wr128b'] != 0 else [r])}
    if w.name.startswith('RMWCIB'):
        b = 8 * int(w.name[-1])
        return {f['CfgRegAddr']: (0xff if f['Mask'] is None else f['Mask']) << b}
    if w.name == 'REG2FLOP' and 'config' in w.writes:
        r = f['FlopIndex']
        if r is None:
            return {None: ~0}
        r += 64                                  # THCON_CFGREG_BASE_ADDR32
        return {x: ~0 for x in (range(r, r + 4) if f['SizeSel'] == 0 else [r])}
    return {}


def writes_config(w, words):
    """True if it may write any of these bits. words: {word: bits}."""
    c = config_words(w)
    return any(k is None or k in words and c[k] & words[k] for k in c)


def uses_config(w, written=None):
    """The instruction works from the configuration. For configuration unit instructions only the same word counts."""
    if w.unit == 'config':
        if w.name == 'RDCFG':
            r = w.f['CfgReg']
            mine = {None if r is None else r % CONFIG_WORDS: 0}
        elif w.name.startswith('RMWCIB') or w.name == 'CFGSHIFTMASK':
            mine = config_words(w)
        else:
            return False
        return written is None or None in written or None in mine or bool(set(written) & set(mine))
    if w.unit == 'vector':
        return bool('dst' in w.reads | w.writes and (written is None or None in written or VECTOR_READS & set(written)))
    if w.unit == 'matrix':
        return bool({'dst', 'srca', 'srcb'} & (w.reads | w.writes))
    if w.unit == 'unpacker' and written and None not in written:
        return any(set(written) - OTHER_UNPACKER[u] for u in unpacker(w) or (0, 1))
    return w.unit in ('packer', 'unpacker', 'mover')


def seeds(n):
    if n.kind == 'store':
        return n.where[0] == 'config' and n.where[1] == SEED
    return n.kind == 'tt' and n.tt.name in ('WRCFG', 'STREAMWRCFG') and SEED in config_words(n.tt)


def random_use(w):
    return w.name == 'SFPMOV' and is_(w.f['mod1'], 8) and is_(w.f['vc'], 9) or w.name == 'SFPCAST' and is_(w.f['mod1'], 1) or \
        w.name == 'SFPSTOCHRND' and is_(w.f['rounding'], 1)


def template_write(w):
    """Its word goes to an InstructionTemplate instead of being executed, unless DISABLE_BACKDOOR_LOAD is set."""
    return w.vector and w.name not in ('SFPCONFIG', 'SFPLOADMACRO') and w.f.get('vd') is not None and w.f['vd'] >= 12


class Rule:
    """first(node) gives None or the data the danger depends on. second(data, node, aux) says that a node meets it.
    waits(data) lists STALLWAIT condition masks; any bit of one of them ends the danger for the instructions that STALLWAIT holds.
    ends(data, node, aux) ends it. keep(data, node, aux) returns the new aux, what was seen on the way. words: the row decides on the
    instruction words alone. cycles: the wait in cycles, each issued instruction being at least one. start = (unpacker, condition): only
    dangerous while the matrix unit is not known to own the bank. sync: a TTSync wait for the coprocessor ends it."""
    def __init__(self, haz, wait, first, second, waits=lambda d: NOTHING, words=False, within=None, ends=None, keep=None, cycles=None, start=None, sync=True):
        self.haz, self.wait, self.first, self.second, self.waits, self.words = haz, wait, first, second, waits, words
        self.within, self.ends, self.keep, self.cycles, self.start, self.sync = within, ends, keep, cycles, start, sync


def on(test):
    """A rule part that only looks at Tensix instructions."""
    return lambda *a: a[-2].kind == 'tt' and test(a[0], a[-2].tt) if len(a) == 3 else a[0].kind == 'tt' and test(a[0].tt)


def first(test, data=lambda w: True):
    return lambda n: data(n.tt) if n.kind == 'tt' and n.tt.insn and test(n.tt) else None


# ---------------------------------------------------------------------------------- HAZ-001 to HAZ-017: a late writer and the next read

LATE = {'SFPAND': 'HAZ-001', 'SFPOR': 'HAZ-002', 'SFPARECIP': 'HAZ-003', 'SFPIADD': 'HAZ-004', 'SFPSHFT': 'HAZ-005', 'SFPCONFIG': 'HAZ-006',
        'SFPSETEXP': 'HAZ-007', 'SFPSETMAN': 'HAZ-008', 'SFPSETSGN': 'HAZ-009', 'SFPSWAP': 'HAZ-010', 'SFPLOADI': 'HAZ-014', 'SFPLOAD': 'HAZ-015',
        'SFPLOADMACRO': 'HAZ-015', 'SFPLUTFP32': 'HAZ-016'}


def expected(w):
    """Registers the stall logic expects a late writer to write. SFPLUTFP32 looks at Mod1Mirror for INDIRECT_VD (SFPLUTFP32.md:155-157)."""
    if w.name == 'SFPLUTFP32':
        return {('L', i) for i in range(8)} if bit(w.f['mod1_mirror'], 3) else {('L', w.f['vd'])}
    return w.writes


def late_read(w, x):
    """(HAZ- ID, certain) if x, issued right behind the late writer w, reads a register the hardware does not wait for."""
    if not w.late or not x.vector or template_write(w) or template_write(x):
        return None
    lregs = {r for r in w.writes if r[0] == 'L' and r[1] < 8}
    if x.stall_sees & expected(w):
        return None                  # it waits, and that covers every read
    hit = (x.reads - x.sees_late) & lregs
    if not hit:
        return None
    if hit & x.stall_sees:
        return 'HAZ-017', False      # only an INDIRECT_VD the stall logic does not know of gets here
    if x.name == 'SFPSHFT2':
        m = x.f['mod1']
        return ('HAZ-011' if m in (2, 3, 4) else 'HAZ-013' if m == 6 else 'HAZ-012'), w.known and x.known
    return LATE[x.name], w.known and x.known


def unseen_read(x):
    """The row, if x reads a register and the hardware would not wait for a late result in it. For a reader whose writer is not known."""
    if not x.vector or template_write(x) or not {r for r in x.reads - x.sees_late - x.stall_sees if r[0] == 'L' and r[1] < 8}:
        return None
    if x.name == 'SFPSHFT2':
        m = x.f['mod1']
        return 'HAZ-011' if m in (2, 3, 4) else 'HAZ-013' if m == 6 else 'HAZ-012'
    return LATE[x.name]


def block_mask(w):
    m = w.f['stall_res']
    return 0 if m is None else m or 1 << 6                    # a mask of zero holds B6 (STALLWAIT.md:73)


def waits_for(w, conditions):
    m = w.f['wait_res']
    return bool(m is not None and (m or 0xf) & conditions)     # no condition selects C0 to C3 (STALLWAIT.md:72)


VECTOR_UNIT, VECTOR_IDLE = 1 << 8, 1 << 11                   # B8 and C11 of STALLWAIT


def fills_gap(w):
    """Whether a late result has landed for what comes behind this instruction. One of the vector unit queues behind the late writer. Any other passes a
    writer that the hardware holds back, and the reader takes the old value: measured for NOP, INCRWC and SETRWC (FND-051), and what was not measured
    does not count. The checker does not ask whether the writer is held. A STALLWAIT that holds back the vector unit until it is idle was measured
    too, and is enough. More units or conditions only make it wait longer (STALLWAIT.md:183-187)."""
    return w.vector or w.name == 'STALLWAIT' and bool(block_mask(w) & VECTOR_UNIT) and waits_for(w, VECTOR_IDLE)


# --------------------------------------------------------------------------------------------------------------------- the other rows

def same_unpacker(a, w):
    return bool(set(a) & set(unpacker(w)))


def src(d):
    """Conditions "unpacker idle" for the unpackers in d."""
    return sum((UNP0, UNP1)[u] for u in d)


def gives(w):
    """The instruction gives its bank to the matrix unit."""
    return w.name == 'UNPACR' and bit(w.f['SetDatValid'], 0) or w.name == 'UNPACR_NOP' and bit(w.f['Set_Dvalid'], 0)


def reads_bank(us, w):
    """A matrix unit instruction that waits for the bank of every register file in us."""
    return w.unit == 'matrix' and all(('srca', 'srcb')[u] in w.reads for u in us)


def bank_ends(d, n, aux):
    return n.kind == 'tt' and d[1] and reads_bank(d[0], n.tt)


def flips(us, w):
    if w.name == 'CLEARDVALID':
        return any(bit(w.f['cleardvalid'], u) for u in us)
    return w.name == 'SETRWC' and any(bit(w.f['clear_ab_vld'], u) for u in us)


IF_SEL = {72: 1 << 11, 73: 0xf000f0}                       # THCON_SEC0_REG2_Unpack_If_Sel and the per-context copies
# OutDataFormat of each unpacker, and its per-context copies
FORMAT = [{72: 0xf, **{w: 0xf0f00000 for w in range(92, 96)}}, {120: 0xf, **{w: 0xf0f00000 for w in range(140, 144)}}]
WHILE_PACKING = {0: 0x7c00, 1: 2, 2: 0x3ffffc, **{w: ~0 for w in range(19, 28)}}
# Dstacc_val and Dstacc_override, Gasket_srnd_en, ReLU, edge masks with their row mappings (PACR.md:311)


def set_by(words):
    """keep(): remember that the path changed one of these configuration bits."""
    def keep(d, n, aux):
        k = words(d) if callable(words) else words
        if n.kind == 'store' and n.where[0] == 'config':
            return aux or n.where[1] is None or n.where[1] in k
        return aux or n.kind == 'tt' and writes_config(n.tt, k)
    return keep


def other_context(d, w):
    return None in (d, w.f['CfgContextId']) or d != w.f['CfgContextId']


def synced(d, n, aux):
    return n.kind == 'sync'


def scalar_write(w):
    return w.unit == 'scalar' and bool(gprs(w.writes))


def loads_gpr(w):
    return w.name in ('LOADIND', 'LOADREG', 'ATINCGET')


def loaded(w):
    """The register a memory instruction loads, without the ones it computes itself (the offset it increments)."""
    e = next(x for x in w.insn.d['writes'] if x.get('gpr') in ('DataRegIndex', 'TdmaDataRegIndex'))
    g = w.f[e['gpr']]
    if g is None:
        return frozenset([None])
    quad = any(x.get('gpr') == e['gpr'] and x.get('count') == 4 and w.may(x.get('when')) for x in w.insn.d['writes'])
    return frozenset(range(g & 60, (g & 60) + 4) if quad else [g & 63])


def flushed(d, n, aux):
    return n.kind == 'tt' and n.tt.name == 'FLUSHDMA' and is_(n.tt.f[n.tt.insn.operands[0]], *[x for x in range(16) if x & 1 or x == 0])


def in_bundle(d, n, passed):
    """n is one of the three .ttinsn right behind address d in memory, so that all are pushed in one cycle."""
    return n.kind == 'tt' and not n.via and (passed or 0) < 3 and n.addr == d + 4 * ((passed or 0) + 1)


def where_gpr(n):
    return {n.where[1]}


RULES = [
    Rule('HAZ-020', '1 SFPNOP', first(lambda w: w.name == 'SFPCONFIG' and is_(w.f['vd'], 15)),
         on(lambda d, w: template_write(w)), ends=on(lambda d, w: w.vector)),
    Rule('HAZ-021', '1 SFPNOP', first(lambda w: w.name == 'SFPCONFIG' and is_(w.f['vd'], 4, 5, 6, 7, 8)),
         on(lambda d, w: w.name == 'SFPLOADMACRO'), ends=on(lambda d, w: w.vector), words=True),
    Rule('HAZ-023', '1 SFPNOP', first(lambda w: w.name == 'SFPCONFIG' and is_(w.f['vd'], 0, 1, 2, 3)),
         on(lambda d, w: template_write(w)), ends=on(lambda d, w: w.vector)),
    Rule('HAZ-024', '3 instructions, or STALLWAIT B8, C4', first(dst_write), on(lambda d, w: w.name == 'SFPLOADMACRO'), lambda d: FPU, within=2),
    Rule('HAZ-030', '800 cycles', lambda n: seeds(n) or None, on(lambda d, w: random_use(w)), cycles=800, sync=False),
    Rule('HAZ-031', '1800 cycles', lambda n: seeds(n) or None, lambda d, n, aux: seeds(n), cycles=1800, sync=False),

    Rule('HAZ-040', 'STALLWAIT B6, C1', first(unpack_dst), on(lambda d, w: dst_write(w)), lambda d: UNP0),
    Rule('HAZ-041', 'STALLWAIT C1 with B8, B2 or B6', first(unpack_dst),
         on(lambda d, w: w.name in ('SFPLOADMACRO', 'PACR') or loads_dst(w) or dst_read(w)), lambda d: UNP0),
    Rule('HAZ-042', 'STALLWAIT B8, C1', first(unpack_dst), on(lambda d, w: w.name == 'SFPSTORE'), lambda d: UNP0),
    Rule('HAZ-043', 'STALLWAIT B8, C1', first(unpack_dst), lambda d, n, aux: n.kind == 'tt' and n.tt.name == 'SFPLOADMACRO' and n.stores, lambda d: UNP0),
    Rule('HAZ-044', 'STALLWAIT B3, C4', first(dst_write), on(lambda d, w: unpack_dst(w)), lambda d: FPU),
    Rule('HAZ-045', 'STALLWAIT C3 with B6, B8 or B3', first(lambda w: w.name == 'PACR' and 'dst' in w.reads),
         lambda d, n, aux: n.kind == 'tt' and (dst_write(n.tt) or n.tt.name == 'SFPSTORE' or unpack_dst(n.tt) or n.tt.name == 'SFPLOADMACRO' and n.stores),
         lambda d: PACK),
    Rule('HAZ-046', 'STALLWAIT B2, C4', first(lambda w: w.name in ARITHMETIC), lambda d, n, aux: n.kind == 'tt' and n.tt.name == 'PACR' and aux,
         lambda d: FPU, keep=lambda d, n, aux: aux or n.kind == 'tt' and n.tt.name in ('MOVA2D', 'MOVB2D') and n),
    Rule('HAZ-047', '3 instructions, or STALLWAIT B8, C4', first(dst_write), on(lambda d, w: loads_dst(w)), lambda d: FPU, within=2),
    Rule('HAZ-048', '1 instruction, or STALLWAIT B6, C11', first(lambda w: w.late, lambda w: frozenset(w.writes)),
         lambda d, n, aux: aux and n.kind == 'tt' and dst_access(n.tt), lambda d: SFPU,
         # The store is held if no gap is between it and the late writer. Behind it any instruction of the coprocessor is enough, RISC-V's are not.
         keep=lambda d, n, aux: aux if n.kind != 'tt' or not n.tt.counts else n if n.tt.name == 'SFPSTORE' and n.tt.reads & d and not aux else None,
         ends=lambda d, n, aux: n.kind == 'tt' and n.tt.counts and (aux or fills_gap(n.tt) and not (n.tt.name == 'SFPSTORE' and n.tt.reads & d))),
    # As HAZ-048, but the store waits for the vector unit and not for a register, so it does not matter which register it stores. An instruction of
    # another unit in front of the store does not end it: if the first instruction is held itself, that one passes it (FND-051).
    Rule('HAZ-049', '1 instruction, or STALLWAIT B6, C11', first(two_cycles), lambda d, n, aux: aux and n.kind == 'tt' and dst_access(n.tt), lambda d: SFPU,
         keep=lambda d, n, aux: aux if n.kind != 'tt' or not n.tt.counts else n if n.tt.name == 'SFPSTORE' and not aux else None,
         ends=lambda d, n, aux: n.kind == 'tt' and n.tt.counts and (aux or fills_gap(n.tt) and n.tt.name != 'SFPSTORE')),
    Rule('HAZ-059', 'STALLWAIT B1 with the condition of the first unit',
         first(lambda w: w.name in ('PACR', 'UNPACR', 'UNPACR_NOP') or dst_write(w) or w.vector and w.name != 'SFPNOP', unit_idle),
         on(lambda d, w: w.name in ('SEMPOST', 'SEMGET', 'SEMINIT')), lambda d: d),

    Rule('HAZ-060', 'STALLWAIT B6, C7', first(lambda w: 0 in unpacker(w)), on(lambda d, w: w.name in ('MOVB2A', 'MOVD2A')), lambda d: SRCA_VALID,
         ends=on(lambda d, w: reads_bank([0], w))),
    Rule('HAZ-060', 'STALLWAIT B6, C7 before the first', first(lambda w: w.name in ('MOVB2A', 'MOVD2A')), on(lambda d, w: 0 in unpacker(w)),
         lambda d: SRCA_VALID, ends=on(lambda d, w: reads_bank([0], w)), start=(0, SRCA_VALID)),
    Rule('HAZ-061', 'STALLWAIT B6, C8', first(lambda w: 1 in unpacker(w)), on(lambda d, w: w.name == 'MOVD2B'), lambda d: SRCB_VALID,
         ends=on(lambda d, w: reads_bank([1], w))),
    Rule('HAZ-061', 'STALLWAIT B6, C8 before the first', first(lambda w: w.name == 'MOVD2B'), on(lambda d, w: 1 in unpacker(w)),
         lambda d: SRCB_VALID, ends=on(lambda d, w: reads_bank([1], w)), start=(1, SRCB_VALID)),
    Rule('HAZ-062', 'STALLWAIT B6, C4', first(lambda w: w.name in ARITHMETIC), on(lambda d, w: w.name == 'MOVB2A'), lambda d: FPU),
    Rule('HAZ-063', 'STALLWAIT B0 with C1 or C2', first(lambda w: w.name == 'UNPACR', unpacker),
         on(lambda d, w: w.name == 'SETDVALID' and any(bit(w.f['setvalid'], u) for u in d)), src, words=True),
    Rule('HAZ-064', 'STALLWAIT B6 with C1 or C2', first(unpacker, lambda w: (unpacker(w), gives(w))),
         on(lambda d, w: w.name == 'ZEROSRC' and any(bit(w.f['src_mask'], u) for u in d[0])), lambda d: src(d[0]), words=True, ends=bank_ends),
    Rule('HAZ-065', 'STALLWAIT B6 with C1 or C2', first(lambda w: unpacker(w) and gives(w), lambda w: (unpacker(w), True)),
         on(lambda d, w: flips(d[0], w)), lambda d: src(d[0]), words=True, ends=bank_ends),
    Rule('HAZ-066', 'STALLWAIT B3, C1', first(unpack_dst, lambda w: (w.f['CfgContextId'],)),
         lambda d, n, aux: n.kind == 'tt' and unpack_dst(n.tt) and (aux or other_context(d[0], n.tt)), lambda d: UNP0, keep=set_by(IF_SEL)),
    Rule('HAZ-067', 'STALLWAIT B3 with C1 or C2', first(lambda w: w.name == 'UNPACR', unpacker),
         lambda d, n, aux: n.kind == 'tt' and n.tt.name == 'UNPACR' and same_unpacker(d, n.tt) and aux, src,
         keep=set_by(lambda d: {k: v for u in d for k, v in FORMAT[u].items()})),
    Rule('HAZ-068', 'STALLWAIT B3 with C1 or C2', first(lambda w: w.name == 'UNPACR', lambda w: (unpacker(w), w.f['ZeroWrite2'])),
         on(lambda d, w: w.name == 'UNPACR' and same_unpacker(d[0], w) and (None in (d[1], w.f['ZeroWrite2']) or d[1] != w.f['ZeroWrite2'])),
         lambda d: src(d[0]), words=True, ends=on(lambda d, w: w.name == 'UNPACR' and same_unpacker(d[0], w))),
    Rule('HAZ-069', 'STALLWAIT B7, C1', first(unpack_dst),
         on(lambda d, w: w.name == 'SETC16' and is_(w.f['setc16_reg'], 5) and bit(w.f['setc16_value'], 2)), lambda d: UNP0),
    Rule('HAZ-070', 'STALLWAIT B3 with C1 and C2', first(unpacker, lambda w: (unpacker(w), w.name == 'UNPACR_NOP' and bit(w.f['Bank_Clr_Ctrl'], 0))),
         on(lambda d, w: unpacker(w) and set(unpacker(w)) != set(d[0]) and (d[1] or w.name == 'UNPACR_NOP' and bit(w.f['Bank_Clr_Ctrl'], 0))),
         lambda d: src(d[0]), words=True),

    Rule('HAZ-080', '1 NOP', first(lambda w: w.name == 'WRCFG', lambda w: frozenset(config_words(w))),
         on(lambda d, w: uses_config(w, d)), within=0),
    Rule('HAZ-081', '1 NOP', first(lambda w: w.name == 'CFGSHIFTMASK', lambda w: frozenset(config_words(w))),
         on(lambda d, w: w.unit != 'config' and uses_config(w, d)), within=0),
    Rule('HAZ-082', 'STALLWAIT C12', first(lambda w: w.name == 'STREAMWRCFG', lambda w: frozenset(config_words(w))),
         on(lambda d, w: w.name != 'STREAMWRCFG' and (w.unit == 'config' or uses_config(w, d))), lambda d: CFG, words=True),
    Rule('HAZ-083', 'STALLWAIT C12', first(lambda w: w.name == 'RDCFG', lambda w: frozenset(gprs(w.writes))),
         on(lambda d, w: overlap(d, gprs(w.reads))), lambda d: CFG, words=True),
    Rule('HAZ-084', 'STALLWAIT B7, C0', first(scalar_write, lambda w: frozenset(gprs(w.writes))),
         on(lambda d, w: w.name == 'WRCFG' and overlap(d, gprs(w.reads))), lambda d: SCALAR, words=True),
    Rule('HAZ-085', 'STALLWAIT B7, C0', first(scalar_write, lambda w: frozenset(gprs(w.writes))),
         on(lambda d, w: w.name == 'RDCFG' and overlap(d, gprs(w.writes))), lambda d: SCALAR, words=True),
    Rule('HAZ-086', 'STALLWAIT C0', first(lambda w: w.name == 'REG2FLOP' and 'config' in w.writes, lambda w: frozenset(config_words(w))),
         on(lambda d, w: uses_config(w, d)), lambda d: SCALAR),
    Rule('HAZ-087', 'STALLWAIT C0, or FLUSHDMA', first(loads_gpr, loaded),
         on(lambda d, w: overlap(d, gprs(w.reads | w.writes))), lambda d: SCALAR, words=True, ends=flushed),
    # Another SETC16 writes a word of the thread and reads nothing (SETC16.md:23-55), so it does not depend on the state. The rest of the unit does.
    Rule('HAZ-088', 'something other than .ttinsn between them, or 3 NOPs', lambda n: n.addr if n.kind == 'tt' and not n.via and n.tt.name == 'SETC16'
         and n.tt.f['setc16_reg'] == 0 else None,
         lambda d, n, aux: in_bundle(d, n, aux) and (uses_config(n.tt) or n.tt.unit == 'config' and n.tt.name != 'SETC16'),
         ends=lambda d, n, aux: not in_bundle(d, n, aux), keep=lambda d, n, aux: (aux or 0) + 1),
    Rule('HAZ-089', 'STALLWAIT C3 with B7 or B5', first(lambda w: w.name == 'PACR' and is_(w.f['ZeroWrite'], 0)),
         on(lambda d, w: writes_config(w, WHILE_PACKING)), lambda d: PACK),
    Rule('HAZ-095', 'STALLWAIT B3, C3', first(lambda w: w.name == 'PACR'), on(lambda d, w: w.name == 'UNPACR'), lambda d: PACK),
    Rule('HAZ-096', 'STALLWAIT C1 or C2 with B2 or B5', first(lambda w: w.name == 'UNPACR', unpacker),
         on(lambda d, w: w.name == 'PACR' or w.unit == 'scalar' and 'l1' in w.writes), src),

    Rule('HAZ-100', 'STALLWAIT C10, or load the value back', lambda n: n.where if n.kind == 'store' and n.where[0] in ('gpr', 'config') else None,
         on(lambda d, w: overlap({d[1]}, gprs(w.reads)) if d[0] == 'gpr' else uses_config(w, {d[1]})), lambda d: RISCV,
         ends=lambda d, n, aux: n.kind == 'load' and n.where[0] == d[0], sync=False),
    Rule('HAZ-101', 'TTSync wait before the store', first(lambda w: gprs(w.writes), lambda w: frozenset(gprs(w.writes))),
         lambda d, n, aux: n.kind == 'store' and n.where[0] == 'gpr' and overlap(d, where_gpr(n)), ends=synced),
    Rule('HAZ-102', 'TTSync wait before the load', first(lambda w: gprs(w.writes), lambda w: frozenset(gprs(w.writes))),
         lambda d, n, aux: n.kind == 'load' and n.where[0] == 'gpr' and overlap(d, where_gpr(n)), ends=synced),
    Rule('HAZ-102', 'TTSync wait and fence before the load', first(config_words, lambda w: frozenset(config_words(w))),
         lambda d, n, aux: n.kind == 'load' and n.where[0] == 'config' and overlap(d, {n.where[1]}), ends=lambda d, n, aux: n.kind in ('sync', 'fence')),
    Rule('HAZ-103', 'TTSync wait (mop_sync) before the store', lambda n: 'in ttmop' in n.via or None,
         lambda d, n, aux: n.kind == 'store' and n.where[0] == 'mopcfg', ends=lambda d, n, aux: n.kind in ('sync', 'mopsync')),
]
