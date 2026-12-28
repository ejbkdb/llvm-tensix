"""Which spec entries a program exercises, for docs/STANDARD.md.

  BLT-  the builtins its operations call (table OPS in lang.py) and those of its conditions, loads, stores and assignments
  INS-  the instructions the mask model saw run in the object under test
  MSK-  the mask rules its statements and conditions need (table below), written from spec/masks.md
  MRG-  the merge rules that change bits and are needed to explain GCC's result, and those whose instruction ran

An ID is counted once per program. "Exercised" means the program would go wrong somewhere if the rule were broken, in a lane that is
compared or not. Only IDs that spec/ defines are reported, so the lists fill up as the spec does.
Leaves out: entries that say a program is refused or overflows (MSK-060 to -065), and hazards, which no result here can show.
"""
import glob, os, re
import lang
from lang import OPS

SPEC = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../../spec')
DEFINED = re.compile(r'^(?:#+ |\s*-? *id: *)((?:BLT|INS|MSK|MRG|PAS)-\w+)', re.M)
PASS_OFF = re.compile(r'-fdisable-(?:tree|rtl)-rvtt_(\w+)')
# Merge rules that change no bit: seen by the instruction they make. Mode: the lowest four bits.
MADE = {('SFPMULI', 0): 'MRG-012', ('SFPADDI', 0): 'MRG-014', ('SFPMUL', 1): 'MRG-015', ('SFPADD', 1): 'MRG-016', ('SFPADD', 2): 'MRG-016',
        ('SFPIADD', 1): 'MRG-025', ('SFPIADD', 9): 'MRG-025', ('SFPEXEXP', 2): 'MRG-026', ('SFPEXEXP', 10): 'MRG-026'}


def content(body, depth=0):
    """What a program has: how deep v_if and v_block are nested, whether an operation is inside one, and whether a float multiply or add is."""
    deep, op, muladd = depth, False, False
    for q in body:
        for e in q[1:] if depth and q[0] in ('decl', 'set', 'st') else ():
            names = ops(e) if isinstance(e, list) else set()
            op |= any(OPS[n].group != 'as' for n in names)
            muladd |= bool(names & {'fadd', 'fsub', 'fmul'})
        for b in lang.bodies(q):
            d, o, m = content(b, depth + (q[0] in ('if', 'block')))
            deep, op, muladd = max(deep, d), op | o, muladd | m
    return deep, op, muladd


def folded(e):
    """Whether an expression has a sum with a product of two constants in it."""
    return isinstance(e, list) and (e[:2] in (['op', 'fadd'], ['op', 'fsub']) and any(a[:2] == ['op', 'fmul'] and a[3][0] == a[4][0] == 'c' for a in e[3:])
                                    or any(map(folded, e)))


def grown(body):
    """Whether vFloat x = a * b; is followed at once by x = x + c."""
    return any(p[0] == 'decl' and q[0] == 'set' and p[1] == q[1] and (p[3] or [])[:2] == ['op', 'fmul'] and q[2][0] == 'op' and q[2][1] in ('fadd', 'fsub') and ['v', p[1]] in q[2][3:]
               for p, q in zip(body, body[1:])) or any(grown(b) for q in body for b in lang.bodies(q))


FIXED = ('a lookup with 3 entries', 'a lookup with 6 registers', 'SFPCONFIG', 'SFPSWAP', 'SFPTRANSP')


def under(e):
    """Variables that an operation of an expression takes directly."""
    if not isinstance(e, list) or e[0] != 'op':
        return set()
    return {a[1] for a in e[3:] if a[0] == 'v' and OPS[e[1]].group != 'as'}.union(*map(under, e[3:]))


def wants(q):
    """(which of FIXED a statement needs, the variables that this reads)."""
    e = q[-1]
    if q[0] == 'prgm':
        return 2, {e[1] if e[0] == 'v' else e[3][1] if e[0] == 'op' and e[3][0] == 'v' else None}
    if q[0] in ('swap', 'minmax', 'transp'):
        return (4, set(q[1])) if q[0] == 'transp' else (3, set(q[1:3]))
    if q[0] in ('set', 'st', 'decl') and e and e[0] == 'op' and e[1].startswith('lut'):
        return int(e[1] in ('lut32', 'lut6')), {e[3][1]} if e[3][0] == 'v' else set()
    return None, set()


def early(body):
    """Which of FIXED read a variable that one of the two statements before has changed for another use."""
    out = set()
    for i, q in enumerate(body):
        k, names = wants(q)
        for p in body[max(i - 2, 0):i] if k is not None else ():
            if p[0] in ('set', 'st', 'decl') and names & under(p[-1]) and not (p[0] == 'set' and p[1] in names):
                out.add(k)
    return out.union(*(early(b) for q in body for b in lang.bodies(q)))


def lookup_inside(q, inside=False):
    """Whether a lookup stands inside v_if or v_block. It needs up to 7 of the 8 registers, and the old value of what it sets may need the last."""
    if not isinstance(q, list) or not q:
        return False
    if q[0] == 'op' and str(q[1]).startswith('lut') and inside:
        return True
    return any(lookup_inside(x, inside or q[0] in ('if', 'block')) for x in q)


def pushes(body, inside=False, flow=False):
    """Whether a program pushes an instruction: anywhere, inside a condition, inside a C++ loop or branch. The last of a program does not count."""
    found = [(True, inside, flow) for q in body if q[0] == 'push' and q[1] != 'all'] + \
        [pushes(b, inside or q[0] in ('if', 'block'), flow or q[0] in ('for', 'when')) for q in body for b in lang.bodies(q)]
    return tuple(any(f[i] for f in found) for i in range(3))


WRITTEN = (*(f'{k} after L11 was written by hand' for k in ('-1.0', '1.0', '0', 'a change of sign')), 'a read of L12 to L14 after they were written by hand', 'registers written by hand twice, with code between')


def written(body):
    """Whether a function of the program wrote L11 before -1.0, 1.0, 0 or a change of sign is used, whether one wrote L12 to L14 before one is read, and whether they were written twice."""
    calls = [k for k, q in enumerate(body) if q[0] == 'creg']
    low, high = ([k for k in calls if (body[k][1] == 11) == low and body[k][2] != 0xbf800000] for low in (True, False))
    def has(q, what):
        return isinstance(q, list) and (what(q) or any(has(p, what) for p in q))
    uses = [lambda q, w=w: q[:1] == ['c'] and q[2] == w for w in (0xbf800000, 0x3f800000, 0)] + [lambda q: q[:2] == ['op', 'fneg']]
    return [any(has(q, w) for k in low[:1] for q in body[k:]) for w in uses] + [any(has(q, lambda p: p[:1] == ['pr']) for k in high[:1] for q in body[k:]),
                                                                               any(body[a][0] != 'creg' for a in range(*(calls or [0])[:1], (calls[:-1] or [0])[-1]))]


PLACED = ('seven or eight values from fixed registers', 'SFPTRANSP of values from fixed registers, in another order', 'SFPTRANSP of values from fixed registers, in their order', 'SFPSWAP of values from fixed registers',
          'a lookup of a value from a fixed register', 'a condition and values from fixed registers', 'a C++ loop and values from fixed registers',
          *(f'values held in fixed registers over {k}' for k in ('a store', 'a comparison', 'dst_reg++')), 'values held in fixed registers to the end of the function')


def held_over(body):
    """Whether a register that only a sfpwritelreg holds is read by raw code behind a store, a comparison, dst_reg++ and a write of L12 to L14, and whether one of the
    variables stored there was set by the statement directly in front of the raw code."""
    out, types = [False] * 7, lang.types_of(body)

    def seen(between, before):
        flat = list(statements(between))
        stored = {q[3][1] for q in flat if q[0] == 'st' and q[3][0] == 'v'}
        for k, yes in enumerate((bool(stored), any(q[0] == 'if' for q in flat), any(q[0] == 'step' for q in flat), any(q[0] == 'prgm' for q in flat),
                                 any(q[0] == 'st' and q[3][0] == 'c' for q in flat), any(q[0] == 'if' and any(c[0] == 'cmp' and 'c' in (c[3][0], c[4][0]) for c, _ in q[1]) for q in flat),
                                 bool(before) and before[0] in ('set', 'decl') and before[1] in stored)):
            out[k] |= yes

    def walk(body):
        for before, q in zip([None, *body], body):
            if q[0] == 'out' and len(q) > 2:
                seen(q[2], before)
            if q[0] == 'run':
                for k, (between, front, _, words, _) in enumerate(q[1]):
                    if between and lang.used(words) & lang.held([*q[1][:k], [between, [], [], [], []]], types) - {*front}:
                        seen(between, before)
            for b in lang.bodies(q):
                walk(b)
    walk(body)
    return out


def placed(body):
    """Which of PLACED a program is: values come from fixed registers and go to fixed ones, and what stands between."""
    start = [p for q in body if q[0] == 'in' for p in q[1]]
    if not start or not any(q[0] == 'out' for q in body):
        return [False] * len(PLACED)
    regs, flat = {p[0]: p[2] for p in start}, list(statements(body))
    turned = [[regs[n] for n in q[1] if n in regs] for q in flat if q[0] == 'transp']
    return [len(start) > 6, any(t != sorted(t) for t in turned), any(t == sorted(t) for t in turned), any(q[0] in ('swap', 'minmax') and {*q[1:3]} & {*regs} for q in flat),
            any(wants(q)[0] in (0, 1) and wants(q)[1] & {*regs} for q in flat), any(q[0] == 'if' for q in flat), any(q[0] == 'for' for q in flat),
            *held_over(body)[:3], lang.ends(body)]


RAW = ('a variable alive across raw code that writes L0 to L7', 'raw code and as many variables alive across it as fit', 'a variable given to a register and used after raw code changed it',
       'raw code with a branch or a loop in it', 'raw code that changes the lanes', 'raw code in a condition', 'raw code in a C++ loop or branch',
       'a register held over an operation of the program', 'a run in two parts', 'Dst\'s counter moved by INCRWC', 'Dst\'s counter moved by SETRWC',
       'a variable whose last use is directly in front of raw code', 'a variable first made directly behind raw code',
       'raw code that reads a register behind the last sfpreadlreg of it in the run', 'raw code that writes a register behind the last sfpreadlreg of it in the run',
       *(f'a register that only sfpwritelreg holds over {k}, read by raw code' for k in ('a store', 'a comparison', 'dst_reg++', 'a write of L12 to L14')),
       'a register that only sfpwritelreg holds over a stored constant, read by raw code', 'a register that only sfpwritelreg holds over a comparison with a constant, read by raw code',
       'a value set in front of sfpwritelreg and stored behind it, in front of raw code that reads the register', 'registers held to the end of the function')

CHOSEN = 'a word chosen at run time', 'a word chosen at run time that writes one of two registers', 'two words chosen by one condition'


RECORDED = ('a recording that also runs its words', 'a recording that does not', 'a recording played behind an operation of the program', 'a recording played in a C++ loop',
            'a recording made or played by sfpi\'s lltt', 'a recording made or played by TTI_REPLAY', 'a recording made or played by a store to the instruction buffer', 'a played recording that writes a register which sfpi reads later',
            'a MOP started by a word', 'a MOP started by a store to the instruction buffer', 'a MOP that writes a register which sfpi reads later',
            'raw code as assembly text', 'raw code in a function that is not inlined',
            'a recording of raw code directly behind a sfpwritelreg', 'a recording of one word, which is then played')


CALLS = ('a variable alive across a call of a scalar function', 'a variable alive across a call of a function that uses vectors itself', 'a call in a C++ loop')


def recorded(body):
    """Which of RECORDED a program has."""
    out = [False] * len(RECORDED)

    def walk(words, before, loop, wanted):
        for w in words:
            if w[0] == 'record':
                out[0 if w[2] else 1] = True
                before.append(w[-1])
            elif w[0] == 'play':
                out[2] |= w[-1] not in before
                out[3] |= loop
                out[7] |= bool(lang.written(w[-1]) & wanted)
            if w[0] in ('record', 'play'):
                out[{'lltt': 4, 'word': 5, 'buffer': 6}[w[-2]]] = True
            elif w[0] == 'mop':
                out[9 if w[3] == 'buffer' else 8] = True
                out[10] |= bool(lang.written(w[-1]) & wanted)
            elif w[0] in ('text', 'call'):
                out[11 if w[0] == 'text' else 12] = True
            elif w[0] in ('for', 'when'):
                walk(w[-1], before, loop or w[0] == 'for', wanted)
    for q in statements(body):
        if q[0] == 'run':
            before = []  # recordings since the last operation
            for between, _, given, words, _ in q[1]:
                before = [] if between else before
                out[13] |= bool(given and words and words[0][0] == 'record')
                out[14] |= any(a[0] == 'record' and b[0] == 'play' and len(a[-1]) == 1 and a[-1] == b[-1] for a, b in zip(words, words[1:]))
                walk(words, before, False, {r for *_, r in q[2]})
    return out


def shape(body):
    """The first form that a program with raw code has of those that LLVM got wrong at 06dde0136. It says what is in the program, not why it is wrong."""
    runs = [q[1] for q in statements(body) if q[0] == 'run']
    if any(behind[0] and set(behind[1]) & lang.written(front[3]) for parts in runs for front, behind in zip(parts, parts[1:])):
        return 'what raw code left is held over an operation (point 3)'
    return 'a run with a branch or a loop (point 2)' if by_hand(body)[RAW.index('raw code with a branch or a loop in it')] else 'neither'



def behind_reads(parts, takes):
    """(read, written): registers that raw code wrote, and that its words use again behind the last sfpreadlreg of the same run."""
    runs, seen = [], (set(), set())
    for between, front, given, words, behind in parts:
        if between or not runs:
            runs.append([])
        runs[-1] += [('read', r) for r in front] + [('read', v) for _, v in given if not isinstance(v, str)] + [('word', w) for w in words] + [('read', r) for r in behind]
    runs[-1] += [('read', r) for *_, r in takes]
    for run in runs:
        wrote, read = set(), set()  # read: and written before that. A later read takes the register out of what was seen
        for what, x in run:
            if what == 'read':
                read |= {x} & wrote
            else:
                wrote |= lang.written([x])
        for n in read:
            last = max(i for i, (what, x) in enumerate(run) if what == 'read' and x == n)
            words = [x for what, x in run[last:] if what == 'word']
            if n in lang.used(words):
                seen[0].add(n)
            if n in lang.written(words):
                seen[1].add(n)
    return seen


BRANCHED = ('an if/else around a raw word', 'an if/else around each raw word that touches a register', 'a value of the program alive over an if/else around a raw word',
            'an if/else around the raw word that writes what sfpi reads later')


def branched(body):
    """Which of BRANCHED a program has."""
    out = [False] * len(BRANCHED)

    def names(q):
        return set() if not isinstance(q, (list, tuple)) else {q[1]} if len(q) == 2 and q[0] == 'v' else set().union(*map(names, q))

    def walk(body, known, after):
        known = set(known)
        for k, q in enumerate(body):
            later = after | names(body[k + 1:])
            if q[0] == 'run':
                words = [w for p in q[1] for w in every(p[3])]
                around = [w for w in words if w[0] == 'either']
                out[0] |= bool(around)
                out[1] |= bool(around) and len(around) == sum(w[0] not in (*lang.NESTED, 'cc', 'all') for w in words) / 2  # every() gives the two arms too
                out[2] |= bool(around and known & later)
                out[3] |= bool({r for _, _, r in q[2]} & {w[1] for e in around for w in e[3]})
            for b in lang.bodies(q):
                walk(b, known, later | (names(b) if q[0] == 'for' else set()))
            known |= {q[1]} if q[0] == 'decl' and q[3] else {t[0] for t in q[2]} if q[0] == 'run' else set()
    walk(body, set(), set())
    return out


def calls(body):
    """Which of CALLS a program has."""
    out = [False] * len(CALLS)

    def names(q):
        return set() if not isinstance(q, (list, tuple)) else {q[1]} if len(q) == 2 and q[0] == 'v' else set().union(*map(names, q))

    def walk(body, known, after, loop):
        known = set(known)
        for k, q in enumerate(body):
            later = after | names(body[k + 1:])
            if q[0] == 'callee':
                out[bool(q[1])] |= bool(known & later)
                out[2] |= loop
                continue
            for b in lang.bodies(q):
                walk(b, known, later | (names(b) if q[0] == 'for' else set()), loop or q[0] == 'for')
            if q[0] == 'decl' and q[3]:
                known.add(q[1])
    walk(body, set(), set(), False)
    return out


def callees(body):
    """The bodies of the functions that a program calls."""
    return [q[1] for q in body if q[0] == 'callee'] + [c for q in body for b in lang.bodies(q) for c in callees(b)]


def picked(body):
    """Which of CHOSEN a program has."""
    out = [False] * len(CHOSEN)
    for q in statements(body):
        if q[0] == 'run':
            picks = [w for p in q[1] for w in every(p[3]) if w[0] == 'choose']
            out[0] |= bool(picks)
            out[1] |= any(w[3][0][1] != w[3][1][1] for w in picks)
            out[2] |= len({w[1] for w in picks}) < len(picks)
    return out


def every(words):
    """All words, also those in others."""
    for w in words:
        yield w
        if w[0] in lang.NESTED:
            yield from every(w[-1])


def by_hand(body):
    """Which of RAW a program has."""
    out = [False] * len(RAW)

    def names(q):
        return {q} if isinstance(q, str) else set().union(*map(names, q)) if isinstance(q, list) else set()

    def walk(body, after, inside, flow, known):
        known = set(known)
        for k, q in enumerate(body):
            later = after.union(*map(names, body[k + 1:]))
            if q[0] == 'run':
                # Around a loop everything read in it is read again.
                wrote, live = set().union(*(lang.written(p[3]) for p in q[1])), known & later
                given = {(r, v) for p in q[1] for r, v in p[2] if isinstance(v, str)}
                flat = [w for p in q[1] for w in p[3]]
                out[0] |= bool(wrote and live)
                out[1] |= bool(wrote) and len(live) + len(wrote | {r for r, _ in given}) >= 8
                out[2] |= any(r in lang.written(p[3]) and v in later for p in q[1] for r, v in p[2])
                out[3] |= any(w[0] in ('for', 'when') for w in flat)
                out[4] |= any(w[0] == 'cc' for w in flat)
                out[5] |= inside
                out[6] |= flow
                out[7] |= any(p[0] and set(p[1]) & ({r for r, _ in o[2]} | lang.written(o[3])) for o, p in zip(q[1], q[1][1:]))
                out[8] |= any(not p[0] for p in q[1][1:])
                # The scheduler could move these two into the run.
                out[11] |= bool(wrote) and k > 0 and body[k - 1][0] in ('set', 'st', 'decl') and bool(names(body[k - 1][2:]) & known - later - {v for _, v in given})
                out[12] |= bool(wrote) and k + 1 < len(body) and body[k + 1][0] == 'decl' and body[k + 1][3] is not None
                again = behind_reads(q[1], q[2])
                out[13] |= bool(again[0])
                out[14] |= bool(again[1])
                known |= {t[0] for t in q[2]}
            elif q[0] == 'count':
                out[9 + (q[1] == 'set')] = True
            elif q[0] == 'decl':
                known.add(q[1])
            for b in lang.bodies(q):
                walk(b, later | (names(b) if q[0] == 'for' else set()), inside or q[0] in ('if', 'block'), flow or q[0] in ('for', 'when'), known)
    walk(body, set(), False, False, set())
    return out[:-8] + held_over(body) + [lang.ends(body)]


def statements(body):
    for q in body:
        yield q
        for b in lang.bodies(q):
            yield from statements(b)


def ops(e):
    return ({e[1]} if e[0] == 'op' else set()).union(*(ops(x) for x in e[1:] if isinstance(x, list)))


class Drawn:
    """What the programs of a run contained, so that a run cannot pass for something that it never had."""

    def __init__(self):
        self.n = {'with a condition': 0, 'greatest depth of conditions': 0, 'with an operation under a condition': 0,
                  'with a float multiply or add under a condition': 0, 'with a product of two constants in a sum': 0,
                  'with vFloat x = a * b; x = x + c': 0, **{f'with a pushed instruction{k}': 0 for k in ('', ' in a condition', ' in a C++ loop or branch')},
                  **{f'with {k}': 0 for k in WRITTEN}, **{f'with {k}': 0 for k in PLACED}, **{f'with {k}': 0 for k in RAW}, **{f'with {k}': 0 for k in RECORDED}, **{f'with {k}': 0 for k in CHOSEN}, **{f'with {k}': 0 for k in CALLS}, **{f'with {k}': 0 for k in BRANCHED},
                  **{f'with a value changed just before {k} reads it': 0 for k in FIXED}}

    def add(self, body):
        depth, op, muladd = content(body)
        at = early(body)
        for k, v in zip(self.n, (depth > 0, depth, op, muladd, folded(body), grown(body), *pushes(body), *written(body), *placed(body), *by_hand(body), *recorded(body), *picked(body), *calls(body), *branched(body), *(k in at for k in range(len(FIXED))))):
            self.n[k] = max(self.n[k], v) if k.startswith('greatest') else self.n[k] + v

    def missing(self, depth, pushed=False, creg=False, lreg=False, raw=False, replay=False, chosen=False, call=False, branched=False):
        """Failures: conditions up to this depth were asked for, 0 for none."""
        return [f'branches around raw words were asked for, and no program was one with {k}' for k in BRANCHED if branched and not self.n[f'with {k}']] + [f'calls were asked for, and no program was one with {k}' for k in CALLS if call and not self.n[f'with {k}']] + [f'words chosen at run time were asked for, and no program was one with {k}' for k in CHOSEN if chosen and not self.n[f'with {k}']] + [f'recordings were asked for, and no program was one with {k}' for k in RECORDED if replay and not self.n[f'with {k}']] + [f'raw code was asked for, and no program was one with {k}' for k in RAW if raw and not self.n[f'with {k}']] + [f'values in fixed registers were asked for, and no program was one with {k}' for k in PLACED if lreg and not self.n[f'with {k}']] + [f'config registers written by hand were asked for, and no program was one with {k}' for k in WRITTEN if creg and not self.n[f'with {k}']] + [f'pushed instructions were asked for, and no program was one {k}' for k in self.n if pushed and 'pushed' in k and not self.n[k]] + (
            ['conditions were asked for, and no program had one'] if depth and not self.n['with a condition'] else [])


def defined():
    out = {}
    for f in sorted(glob.glob(SPEC + '/**/*.md', recursive=True) + glob.glob(SPEC + '/*.yaml')):
        for i in DEFINED.findall(open(f).read()):
            out[i] = os.path.basename(f)
    return out


def zero(e):
    return e[0] == 'c' and e[2] == 0


def cond(c, out):
    k = c[0]
    if k == 'not':
        out.add('MSK-030')
    elif k in ('and', 'or'):
        out.add('MSK-031' if k == 'and' else 'MSK-032')
        out.add('BLT-sfpxlogic')
    if k in ('and', 'or', 'not'):
        for x in c[1:]:
            cond(x, out)
        return
    out |= {'BLT-sfpxcmp', 'BLT-sfpxcond', 'BLT-sfpxpred'}
    if k == 'any':
        out.add('MSK-026')
    elif k == 'cmp':
        if c[1] in ('eq', 'ne'):
            out.add('MSK-022')
            if c[1] == 'eq' and c[3][0] != 'c' and c[4][0] != 'c':
                out.add('MRG-024')
        elif c[2] in 'FS':
            out |= {'MSK-020', 'MSK-021'}
        else:
            out |= {'MSK-023', 'MSK-024'} | ({'MSK-025'} if zero(c[3]) or zero(c[4]) else set())
    for e in lang.operands(c):
        if e[0] == 'op':
            out.add('MSK-027')
        expr(e, out)


def expr(e, out):
    if e[0] == 'c':
        out.add('BLT-sfploadi')
    elif e[0] == 'ld':
        out.add('BLT-sfpload')
    elif e[0] == 'op':
        out |= {'BLT-' + b for b in OPS[e[1]].builtins}
        for a in e[3:]:
            expr(a, out)


def body(b, out, nest=0, loop=0, narrowed=False, empty=()):
    empty = set(empty)
    for n, q in enumerate(b):
        k = q[0]
        if k == 'decl' and not q[3]:
            empty.add(q[1])
            out |= {'MSK-042', 'MSK-043'}
        if k in ('decl', 'set', 'st') and q[-1]:
            expr(q[-1], out)
        if k == 'st':
            out.add('BLT-sfpstore')
        if k == 'set':
            out |= {'BLT-sfpassign_lv', 'MSK-040'} | ({'MSK-041', 'MSK-045'} if nest else set())
            if nest and q[2][0] == 'op' and OPS[q[2][1]].tied is not None:
                out.add('MSK-046')
            if nest and loop:
                out.add('MSK-044')
            if nest and q[2][0] == 'op':  # the instruction that made the value also keeps the old lanes
                out |= {f'BLT-{b}_lv' for b in OPS[q[2][1]].builtins}
        if k in ('swap', 'minmax'):
            out.add('BLT-sfpswap')
        if k == 'transp':
            out.add('BLT-sfptransp')
        if k in ('in', 'out'):
            out.add('BLT-sfpreadlreg' if k == 'in' else 'BLT-sfpwritelreg')
        if k == 'kept':
            continue
        if k == 'run':
            out |= {'BLT-sfpreadlreg', 'BLT-sfpwritelreg'}
        if k == 'prgm':
            expr(q[-1], out)
            out.add('BLT-sfpwriteconfig_v')
        if k in ('if', 'block'):
            out |= {'MSK-001', 'MSK-002', 'MSK-013', 'BLT-sfppushc', 'BLT-sfppopc'} | ({'MSK-016'} if nest else {'MSK-050'})
            if nest and n == len(b) - 1:
                out.add('MSK-051')
        if k == 'if':
            out.add('MSK-010')
            if len(q[1]) > 1:
                out |= {'MSK-011', 'BLT-sfpcompc'}
            if q[2] is not None:
                out |= {'MSK-012', 'BLT-sfpcompc'}
                if any(p[0] == 'narrow' for _, part in q[1] for p in part):
                    out.add('MSK-015')
            for c, _ in q[1]:
                cond(c, out)
        elif k == 'narrow':
            out.add('MSK-014')
            cond(q[1], out)
        for inner in lang.bodies(q):
            body(inner, out, nest + (k in ('if', 'block')), loop + (k == 'for'))


def ids(program, runs=(), rules=(), flags=''):
    """runs: the mask model's runs of the two builds. flags: the arguments of the side under test, for the passes it turns off."""
    out = set(rules)
    body(program, out)
    for vec in runs:
        out |= {'INS-' + n for n in vec.count}
        out |= {MADE[m] for m in vec.modes if m in MADE}
        if ('SFPMOV', 2) in vec.modes:
            out.add('MSK-047')
    return out | {'PAS-' + p for p in PASS_OFF.findall(flags)}
