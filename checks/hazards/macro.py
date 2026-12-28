"""The rows about instructions that SFPLOADMACRO schedules: HAZ-022 and HAZ-025 to HAZ-029.

What it does: works out from SFPCONFIG and SFPLOADI which instructions each SFPLOADMACRO schedules and when they run
(SFPLOADMACRO.md:64-157), then follows the program behind it cycle by cycle and compares what software issues with what runs by itself.
What it relies on: one cycle per issued instruction, plus the vector unit's own stalls. RISC-V can be slower than that and leave gaps, so
a report means "at full speed", and a clean result holds only at full speed. That is why the rows decide on `state`.
What it leaves out: lanes with different configurations, and which register an INDIRECT mode names (counted in Program.limits). If the configuration is not in
the binary, the schedule is taken as "anything within 8 cycles", and any instruction that could collide is reported.
"""
import collections
from program import M32, UNKNOWN, tt
from rules import bit, dst_access, expected, template_write, unpack_dst

SUB_UNITS = ('simple', 'mad', 'round', 'store')


class Event:
    """One scheduled instruction. unit: its sub-unit. delay. w: the instruction, or None if the template is unknown."""
    def __init__(self, unit, delay, w, template, vd, byte):
        self.unit, self.delay, self.w, self.template = unit, delay, w, template
        self.reads, self.writes, self.late = set(), set(), bool(w and w.late)
        self.name = w.name if w else '?'
        self.nop, self.indirect = self.name == 'SFPNOP', False
        if not w or self.nop:
            return
        own = w.f.get('vd')
        if unit == 'store':
            self.reads = {('L', 16 if byte & 64 else own if byte & 128 else vd)}
            return
        # The template's VB or VC, and its VD, are replaced (SFPLOADMACRO.md:119-154). A read of VD in the table is the documents' VB, or VC
        # for SFPADDI and SFPMULI.
        vb = vd if byte & 128 else w.f.get('vb', own)
        vc = w.f.get('vc', own) if byte & 128 else vd
        for r in w.insn.d['reads']:
            if 'lreg' in r and w.may(r.get('when')):
                x = r['lreg']
                x = [{'vb': vb, 'vc': vc, 'vd': vc if w.name in ('SFPADDI', 'SFPMULI') else vb}.get(x, w.f.get(x))] if isinstance(x, str) else \
                    x if isinstance(x, list) else [x]
                self.reads |= {('L', i) for i in x}
        # With INDIRECT_VD the target is named by L7, unless it is LReg[16] (SFPMAD.md:40).
        self.indirect = not byte & 64 and w.name in ('SFPMAD', 'SFPADD', 'SFPMUL', 'SFPMUL24', 'SFPLUTFP32') and bit(w.f['mod1'], 3)
        self.writes = set() if self.indirect or not any(r.get('lreg') == 'vd' for r in w.insn.d['writes']) else {('L', 16 if byte & 64 else vd)}

    def text(self):
        return f'{self.w.text() if self.w else "unknown instruction"} (scheduled, {self.unit} sub-unit, delay {self.delay})'


def load_l0(w, old):
    """Known bits of L0 behind w."""
    if ('L', 0) not in w.writes or template_write(w):
        return old
    if w.name != 'SFPLOADI' or w.f['mod0'] not in (0, 2, 4, 8, 10):
        return UNKNOWN
    m, v, mode = w.mask & 0xffff, w.value & 0xffff, w.f['mod0']
    if mode == 0:
        return m << 16 | 0xffff, v << 16
    if mode == 8:
        return m << 16 | old[0] & 0xffff, v << 16 | old[1] & 0xffff
    if mode == 10:
        return old[0] & 0xffff0000 | m, old[1] & 0xffff0000 | v
    if mode == 4 and m >> 15:
        return m | 0xffff0000, v | (0xffff0000 if v >> 15 else 0)
    return (m | 0xffff0000, v) if mode == 2 else (m, v)


def configs(prog, macros):
    """{SFPLOADMACRO node: set of (Sequence 0-3, InstructionTemplate 0-3, Misc) that can reach it}."""
    writers = {n for n in prog.issued if n.kind == 'tt' and n.tt.name == 'SFPCONFIG'}
    l0 = prog.explore(UNKNOWN, lambda n, s: load_l0(n.tt, s) if n.kind == 'tt' else s, writers.__contains__)

    def kills(n):
        w = n.tt
        if n.kind != 'tt' or not w.insn:
            return []
        if template_write(w):
            return [4 + w.f['vd'] - 12]
        if w.name != 'SFPCONFIG' or w.f['vd'] is not None and w.f['vd'] > 8:
            return []
        if w.f['vd'] is None or w.f['vd'] == 8 and w.f['mod1'] not in (0, 1):
            return [-1]
        return [{**{t: 4 + t for t in range(4)}, **{q: q - 4 for q in range(4, 8)}, 8: 8}[w.f['vd']]]

    def change(n, s):
        if n.kind != 'tt':
            return s
        w = n.tt
        if template_write(w):
            i = 4 + w.f['vd'] - 12
            return s[:i] + ((w.mask, w.value),) + s[i + 1:]
        if w.name != 'SFPCONFIG' or w.f['vd'] is None or w.f['vd'] > 8:
            return s
        vd, mode = w.f['vd'], w.f['mod1']
        values = l0[n]
        value = values.copy().pop() if len(values) == 1 else UNKNOWN
        if mode is None:
            value = UNKNOWN
        elif mode & 1 and vd >= 4:
            value = (w.mask >> 8 & 0xffff | 0xffff0000, w.value >> 8 & 0xffff)
        i = {**{t: 4 + t for t in range(4)}, **{q: q - 4 for q in range(4, 8)}, 8: 8}[vd]
        if vd == 8 and mode is not None and mode & 6 and s[8][0] & value[0] & 0xfff == 0xfff:
            a, b = s[8][1], value[1]
            value = M32, {2: a | b, 4: a & b, 6: a ^ b}[mode & 6]
        elif vd == 8 and (mode is None or mode & 6):
            value = UNKNOWN
        return s[:i] + (value,) + s[i + 1:]
    return prog.explore((UNKNOWN,) * 9, change, macros.__contains__, kills)


def schedule(w, cfg):
    """(events, counts instructions) of an SFPLOADMACRO, or None if the configuration is unknown."""
    i, vd = w.f['macro'], w.f['vd']
    if i is None or vd is None or cfg[i][0] != M32:
        return None
    out, kinds = [], cfg[8][1] >> 8 if cfg[8][0] & 0xf00 == 0xf00 else 0
    for u, name in enumerate(SUB_UNITS):
        b = cfg[i][1] >> 8 * u & 255
        pick, delay = b & 7, b >> 3 & 7
        if pick < 2:
            continue
        word, template = None, None
        if pick == 2:
            word = tt(M32, 0x8f000000)
        elif pick == 3:
            word = tt(M32, 0x72000000)
        else:
            template = pick - 4
            m, v = cfg[4 + template]
            word = tt(m, v) if m >> 24 == 255 else None
        if word and name not in word.sub_units and pick != 3:
            word = tt(M32, 0x8f000000)
        out.append(Event(name, delay, word, template, vd, b))
    return out, any(kinds >> SUB_UNITS.index(e.unit) & 1 for e in out)


def holds(w):
    """Which vector instructions the vector unit holds back for a cycle right behind w: True for all, a set for those that read one of these registers, None."""
    if not w.vector:
        return None
    if w.name == 'SFPSWAP' or w.name == 'SFPSHFT2' and w.f['mod1'] in (2, 3, 4):
        return True
    return w.late and frozenset(expected(w)) or None


def own_stall(before, w):
    """Cycles the vector unit holds w back because of the vector instruction right before it. before: what holds() says of that one."""
    return int(bool(before and w.vector and (before is True or before & w.stall_sees)))


def check(prog, report):
    """Calls report(haz, first node, second node, text of the scheduled instruction, wait)."""
    macros = {n for n in prog.issued if n.kind == 'tt' and n.tt.name == 'SFPLOADMACRO'}
    if not macros:
        return
    cfg = configs(prog, macros)
    plans = {}
    for n in macros:
        plans[n] = [schedule(n.tt, c) for c in sorted(cfg.get(n, ()), key=str)]
        n.stores = any(p is None or any(e.unit == 'store' for e in p[0]) for p in plans[n])
    # A recording issues one macro from hundreds of places. What is reported is known by the address and the word, so one walk from all of them finds what a walk from each would.
    same = collections.defaultdict(list)
    for n in [n for n in prog.issued if n in macros]:            # in the order of the program, so that the text of a finding does not depend on chance
        for p in plans[n]:
            if p is None:
                unknown(prog, n, report)
            else:
                prog.limits['scheduled instructions that name their target at run time'] += sum(bool(e.indirect) for e in p[0])
                plan = tuple(tuple(sorted((k, str(sorted(v) if isinstance(v, set) else (v.mask, v.value) if k == 'w' and v else v)) for k, v in vars(e).items())) for e in p[0])
                same[n.addr, n.tt.mask, n.tt.value, plan, p[1], n.recorded, n.short].append((n, p))
    for group in same.values():
        follow(prog, list(dict.fromkeys(n for n, _ in group)), *group[0][1], plans, report)


def unknown(prog, n, report):
    seen, work = set(), [(m, k, 1) for m, k, _ in prog.after(n, ())]
    why = 'its schedule is not known, because nothing is known of what is set up when the recording is played' if n.recorded else 'its schedule is not set in this binary'
    while work:
        item = work.pop()
        if item in seen or item[2] > 8:
            continue
        seen.add(item)
        m, k, c = item
        if m.kind == 'tt':
            w = m.tt
            if w.vector and w.name not in ('SFPNOP', 'SFPLOADMACRO') and w.sub_units & set(SUB_UNITS):
                report('HAZ-025', n, m, why, 'keep the sub-unit free')
            elif dst_access(w) or unpack_dst(w):
                report('HAZ-026', n, m, why, 'spacing of 4 + Delay cycles')
            c += w.counts
        work += [(x, y, c) for x, y, _ in prog.after(m, k)]


def pair(a, ta, b, tb, report, first, second):
    """Two scheduled instructions at cycles ta and tb."""
    if ta > tb:
        a, ta, b, tb = b, tb, a, ta
    if tb == ta + 1 and a.late and a.writes & b.reads:
        report('HAZ-027', first, second, f'{a.text()} then {b.text()}', '1 cycle between them')
    if tb == ta + 1 and a.name == 'SFPSWAP' and b.unit in ('simple', 'round') and not b.nop:
        report('HAZ-028', first, second, f'{a.text()} then {b.text()}', 'keep the cycle free')
    if tb == ta + 1 and shift2(a) and b.w and not b.nop:
        report('HAZ-029', first, second, f'{a.text()} then {b.text()}', 'keep the cycle free')
    if tb == ta:
        for x, y in ((a, b), (b, a)):
            if x.name == 'SFPSWAP' and y.unit == 'mad' and not y.nop:
                report('HAZ-028', first, second, f'{x.text()} with {y.text()}', 'keep the cycle free')


def shift2(e):
    return e.name == 'SFPSHFT2' and e.w.f['mod1'] in (2, 3, 4)


LONG_AGO = -100


def follow(prog, starts, events, by_instruction, plans, report):
    """Walk every path behind the nodes `starts`, which have one address, one word and one schedule. State: cycle, vector instructions so far, what the instruction before holds back, cycle in which the count of each event ran out."""
    n = starts[0]
    if not by_instruction:
        for i, a in enumerate(events):
            for b in events[i + 1:]:
                pair(a, a.delay, b, b.delay, report, n, n)
    fired0 = tuple(0 if e.delay == 0 else None for e in events)
    work = [(m, k, 0, 0, holds(n.tt), fired0) for x in starts for m, k, _ in prog.after(x, ())]
    seen = set()
    while work:
        item = work.pop()
        if item in seen:
            continue
        seen.add(item)
        m, stack, c, v, prev, fired = item
        if m.kind == 'tt':
            w = m.tt
            now = c + w.counts + own_stall(prev, w)
            # Counts run during the cycles up to now; an event runs in the cycle after its count reaches zero.
            v2 = v + w.vector
            fired = tuple(f if f is not None else (e.delay if now >= e.delay else None) if not by_instruction else (now if v2 >= e.delay else None)
                          for f, e in zip(fired, events))
            c, v = now, v2
            for e, f in zip(events, fired):
                t = None if f is None else f + 1        # the cycle the event runs in, if known by now
                if not by_instruction:
                    t = e.delay + 1
                meet(n, m, w, c, e, t, by_instruction, report)
                if w.name == 'SFPLOADMACRO':
                    for p in plans.get(m, ()):
                        if p and not p[1] and t is not None:
                            for x in p[0]:
                                pair(e, t, x, c + x.delay + 1, report, n, m)
            prev = holds(w)
            # The last thing that depends on when an event ran is a store's neighbour two cycles behind it (HAZ-026 in meet()). After that all times count as one.
            fired = tuple(LONG_AGO if f is not None and c >= f + 4 else f for f in fired)
            if c > 14 or all(f is not None and c > f + 5 for f in fired):
                continue
        work += [(x, k, c, v, prev, fired) for x, k, _ in prog.after(m, stack)]


def meet(n, m, w, c, e, t, by_instruction, report):
    """Software issues w at cycle c; e runs at cycle t (None: its count has not run out)."""
    if t is not None and w.vector and not template_write(w):
        real = w.name != 'SFPNOP'
        if t == c and real and e.unit in w.sub_units:
            report('HAZ-025', n, m, e.text(), 'not in this cycle')
        if t + 1 == c and e.late and e.writes & w.reads:
            report('HAZ-027', n, m, e.text(), '1 cycle between them')
        if c + 1 == t and w.late and w.writes & e.reads:
            report('HAZ-027', m, n, e.text(), '1 cycle between them')
        if e.name == 'SFPSWAP' and real and (t == c and 'mad' in w.sub_units or t + 1 == c and w.sub_units & {'simple', 'round'}):
            report('HAZ-028', n, m, e.text(), 'keep the cycle free')
        if shift2(e) and t + 1 == c and real:
            report('HAZ-029', n, m, e.text(), 'keep the cycle free')
        if w.name == 'SFPCONFIG' and e.template is not None and w.f['vd'] in (None, e.template) and c + 1 == t:
            report('HAZ-022', m, n, e.text(), '1 SFPNOP directly after the first')
    if e.unit == 'store' and (dst_access(w) or unpack_dst(w)):
        if by_instruction and (t is None or c < t + 3):
            report('HAZ-026', n, m, e.text(), 'drain the schedule with SFPNOPs, then 2 more instructions')
        elif not by_instruction and e.delay >= 5 and c < 4 + e.delay:
            report('HAZ-026', n, m, e.text(), f'{4 + e.delay} cycles')
