#!/usr/bin/env python3
"""May a program built by LLVM go to the card? The integrator's rule of 2026-12-28, on the findings of S1's checker, against GCC's build of the same kernel and processor.

  gate_compare.py [--table] [--all-there-is] <gate folder of LLVM> <gate folder of GCC>        all programs, both folders written by gate.sh from the same check
  gate_compare.py --causes [--allowed=<file>] ...     the refusals by cause, and a list of the programs that may run, by the digest of what is loaded. JOBS processors, about 4 minutes for Inkling with 8. In our
                                                    container: without the sources at their places no rule that asks for source lines can hold, and more is refused
  gate_compare.py --one <findings> <path of the program> <gate folder of GCC>       one program, as gate.sh asks at each link

  certain    GCC's build has the same row and the same two instructions as often. The pair may be closer than GCC's if at least 8 instructions stay between.
             They are counted as in condition 4 of `same lines`. No number, or fewer than 8 and than GCC's, and the pair is refused: with a branch between, two instructions can be far apart in
             addresses and close on the way that the program takes (28 December).
             A pair of which the checker knows more in LLVM's build than in GCC's can be certain there and possible here. It is refused.
  same lines A certain pair that the lines above refuse (decided by the integrator on 2026-12-28), if all of these hold:
             1. both halves are hand-written, their source lines are known, and neither line has several instructions of that name;
             2. GCC's build has a certain finding of the same row from the same two lines. Several pairs of LLVM may stand against one of GCC, as in an unrolled loop;
             3. the same instructions and registers. Only the constant that SETDMAREG loads may differ;
             4. LLVM's build has at least as many instructions between the two, RISC-V's included, as the closest of GCC's pairs from these lines. They are counted on the
                shortest way through the program that never goes back. If there is none, as for a pair around a loop, or if it has a call, a MOP or a REPLAY on it, there is no number and the
                pair is refused.
             This shows that GCC's program has the same lack of time, NOT that the pair is safe. It has a verdict of its own, every pair is printed with its operands and counted,
             and if such a program fails on the card it is looked at first.
  possible   GCC's build has the same row and the same two instructions as often. Or all three:
             1. both instructions are hand-written, so the pair is the library's: LLVM neither adds nor reorders those;
             2. GCC's build has the row between the same two opcodes;
             3. the known bits of both sides agree, or GCC's program also holds LLVM's word.
  written    A possible finding of the third kind (decided by the integrator on 2026-12-28): GCC keeps a loop and computes each word, LLVM unrolls it, and then the checker knows LLVM's
             words and not GCC's. Both halves are hand-written, their source lines are named, and GCC's program has the pair if it pushes LLVM's word wherever it pushes an unknown
             word from the same line: the checker is run on GCC's program with those words. So the order is the same, and no wait of GCC's stands between.
             The verdict has a name of its own, since the time between the two is shorter in LLVM's build. A wait that the source forgot can have been hidden by GCC's
             slower code. If such a program hangs or gives another result, these pairs are the first suspects, before the compiler. Every one is printed with its lines.
  source's   A pair that everything above refuses, if both instructions are hand-written and GCC's program has the pair from the same source lines (decided by the integrator on 2026-12-28).
             Neither the distance nor a measurement counts: this project ports the compiler, and the source is the same for both. The library's missing waits are the library's.
  one by one A pair on a way that nobody has shown: the checker took the contents of several places one by one (check.py). It is allowed if nothing above allows it (decided by
             the integrator on 2026-12-28). The last line counts all such pairs, and those that are not hand-written are listed.
  measured   A pair that everything above refuses (decided by the integrator on 2026-12-28), if all of these hold: exactly these two instructions, every bit, stand in the evidence files MEASURED_IN,
             whose runs passed on the card; both are hand-written and named by a source line; GCC's program has the pair from the same lines. The card never showed the old value there, with
             nothing between and the other two threads at work. For HAZ-021 it was never wrong with one STALLWAIT between, so that has to stand on every way between the two. Why it
             is enough is not known: it waits for the matrix unit and not for the vector unit. RDCFG and WRCFG of one register and one word, the address step of llk_unpack_AB_matmul.h, is wrong
             with nothing between. It passes if on every way ADDDMAREG of that register and then STALLWAIT(CFG, THCON) stand between, and RDCFG with this ADDDMAREG was measured: the STALLWAIT
             holds WRCFG until ADDDMAREG is done, and ADDDMAREG has taken RDCFG's value. The card says the same: with ADDDMAREG alone between it was wrong in every case, with the STALLWAIT alone never
             (run of 2026-12-28, 15:43Z). Both are asked for all the same. That says "not seen on one chip" and not "safe". Every such pair is printed and counted.
  outside    SETDMAREG of one half of a register and then WRCFG of that register, if the configuration word does not hold any bit that the SETDMAREG writes (decided by the integrator on
             2026-12-28). An early WRCFG then writes the same word. The bits of the word were read from the card in the runs BITS_IN, and cfg_defines.h names the same ones: if the two differ, or if
             the word is not in these runs, the pair is refused. So is a WRCFG of 128 bits, which writes the next words too. The other half of the register is another pair with a verdict of its own. The checker
             names only the last writer of a register before its reader, so the program is read once more with a NOP in place of this SETDMAREG, and what comes to light is judged.
Everything else is refused. So is a vector instruction in any program but the math program (trisc1) that GCC's build does not have: the vector unit is shared, and an
SFPNOP of another thread moves the schedule of the math thread's SFPLOADMACRO on (SFPLOADMACRO.md:157; seen on the card on 2026-12-28, `where` of V4b, FND-043).
The reason ends where no SFPLOADMACRO can run. --all-there-is says that the folders hold every program that ever runs on a core at the same time as one of them, as with an
engine that is finished as a whole. Then, and if none of them issues, pushes or records an SFPLOADMACRO, or a word that could be one, vector instructions of other threads are
allowed (decided by the integrator on 2026-12-28). Without the flag the same holds for a kernel of tt-metal's cache, whose three compute programs are all in the folder: vector instructions outside
the math program pass if none of the three has an SFPLOADMACRO or a word that could be one, and if each was asked for by a source line for which GCC's program has a vector instruction too,
or is a wait without a line (decided on 2026-12-28 for moe_decode, which runs the vector unit in the pack thread). The output names what the checker could not follow in each program. A single program at its link knows nothing of the others, so there the rule always holds.
A program whose loaded image, the .bin beside the .elf, has the same bytes as GCC's is allowed as it is.
Possible findings count since LLVM's pass is known to miss a pair if the constant of a pushed word was moved out of a loop.
Several programs can come from one kernel. One and the same program of GCC has to allow all findings of LLVM's.
What a pass proves: a pair without a wait stands in the kernel's own text, by the debug information of LLVM's program. What it does not prove: that the wait is unnecessary.
"""
import collections, functools, hashlib, json, multiprocessing, os, re, struct, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'hazards'))
import kernels, loaded
from program import BY_OPCODE, TABLE, Elf, Program, branch_target, jal_target
BETWEEN = 8
SAME_LINES = "certain, from the same lines as in GCC's program"
SAME_LINES_NOTE = "GCC's program has the same lack of time. That does not show that these pairs are safe"
WRITTEN = "written by the source, faster than GCC's"
SOURCES = "the source's, GCC's program has it from the same lines"
ALONE = 'contents taken one by one'
MEASURED = 'measured, not seen on one chip'
# The notes of these runs list the pairs: checks/hw/same_lines/run.py, and checks/hw/hazards/setting.py for HAZ-021, which also names the instruction that has to stand between
MEASURED_IN = 'evidence/same_lines-20261228T152418Z-card-a9f40f6.json', 'evidence/same_lines-20261228T155857Z-card-553ac56.json', 'evidence/hazards_setting-20261228T152942Z-card-797f264.json'
BITS_IN = 'evidence/same_lines-20261228T155206Z-card-802090b.json',
OUTSIDE = 'the word does not hold what the pair changes'
OWN = "the kernel's own vector instructions, and no SFPLOADMACRO beside them"


def name(path):
    m = re.search(r'/kernels/([^/]+)/\d+/(\w+)/', path)       # tt-metal's cache: kernels/<name>/<hash>/<processor>/
    if m:
        return m[1], m[2]
    m = re.search(r'/sources/(.+)/(\w+)/elf/(unpack|math|pack)\.elf$', path)      # V4a: one folder for each variant of a test, and its number is the same for both compilers. Some tests lie a folder deeper
    if m:
        return f'{m[1]}/{m[2][:16]}', dict(unpack='trisc0', math='trisc1', pack='trisc2')[m[3]]
    if path.endswith('/shared/elf/brisc.elf'):                     # V4a's starter
        return 'v4a', 'brisc'
    m = re.search(r'/_out/(([a-z]+\d?)\w*)\.elf$', path)          # the user's engine: _out/<processor>_<name>.elf
    if m:
        return m[1], m[2]
    m = re.search(r'/v5-[^/]+/k/\w+/([^/]+)/\d+/(brisc|ncrisc|trisc[012])/', path)      # V5 lays the models' kernels out as tt-metal's cache does, but not in a folder `kernels`
    return m and (m[1], m[2])


def verdict_of(gate, digest, path):
    """The file with what --one said about a program at its link. The same bytes can be linked at two places, for two kernels."""
    return f'{gate}/found/{digest}.{hashlib.sha256((path + chr(10)).encode()).hexdigest()[:12]}.verdict'


def verdicts(gate):
    """For each program that LLVM's gate folder has judged: (name() or None, digest, path, the rows it is refused for)."""
    for line in open(f'{gate}/log'):
        certain, _, digest, path = line.rstrip('\n').split('\t')
        verdict = verdict_of(gate, digest, path)
        rows = {l.split(' | ')[0] for l in open(verdict) if l.startswith(('HAZ-', 'vector unit'))} if os.path.exists(verdict) else set()
        if certain == 'error' or not os.path.exists(verdict):
            rows.add('no verdict')
        yield name(path), digest, path, rows


def load(path):
    with open(f'{path}.json') as f:
        return json.load(f)


def folder(path, only=None):
    """{(kernel, processor): [each program]}. only: nothing but this one is read, since a folder of V4a takes 0.4 GB and two seconds"""
    got = collections.defaultdict(list)
    for line in open(f'{path}/log'):
        certain, possible, digest, file = line.rstrip('\n').split('\t')
        if only and name(file) != only:
            continue
        if not name(file) or certain == 'error':
            sys.exit(f'cannot judge {file}: {certain}')
        got[name(file)].append(dict(load(f'{path}/found/{digest}'), file=file, elf=f'{path}/found/{digest}.elf'))
    return got


def pair(f):
    """The row and the two instructions. One that a store pushes is the same instruction as one that stands in the code."""
    return f['row'], *(re.sub(r' at 0x[0-9a-f]+| \(stored\)', '', h['text']) for h in f['halves'])


UNREAD = 'RISC-V words never reached'


def unread(programs):
    """What `0 certain` does not speak of: words of code that the checker never came to. One text for the summary line."""
    some = {' '.join(who): n for who, v in sorted(programs.items()) if (n := sum(p.get('limits', {}).get(UNREAD, 0) for p in v))}
    old = sum('limits' not in p for v in programs.values() for p in v)
    return ', '.join([f'{n} in {who}' for who, n in some.items()] + [f'not written down for {old} programs'] * bool(old)) or 'none'


def agree(mine, other, words):
    """Rule 3 for one instruction."""
    if mine['op'] != other['op'] or mine['op'] == '?':
        return False
    if 'mask' not in mine:
        return mine['place'] == other['place'] or None in (mine['place'], other['place'])
    return not (mine['value'] ^ other['value']) & mine['mask'] & other['mask'] or mine['mask'] == 0xffffffff and mine['value'] in words


@functools.lru_cache(None)
def assumed(elf, words, rows):
    """The pairs that GCC's program has if it pushes these words at these addresses: [(row, instruction, instruction)], with at least one half from there."""
    prog = Program(elf)
    prog.assume({a: list(w) for a, w in words})
    prog, found, where = kernels.read(elf, prog, set(rows))
    if prog.limits.get('states not followed'):
        return []
    at = {a for a, _ in words}
    half = lambda n: dict(op=n.tt.name, mask=n.tt.mask, value=n.tt.value, line=kernels.key(kernels.naming_line(n.text(), where.get(n.addr, []))))
    return [(f.haz, half(f.first), half(f.second)) for f in found if f.first.tt and f.second.tt and {f.first.addr, f.second.addr} & at]


def written(refused, gcc):
    """Which of these refused findings the source itself writes, by GCC's program. The positions in the list."""
    ask = {i: f for i, f in enumerate(refused) if not f['certain'] and all(h['origin'] == 'hand-written' and h.get('line') and 'mask' in h for h in f['halves'])}
    words = collections.defaultdict(set)
    for a, lines in gcc.get('unknown', {}).items():
        for f in ask.values():
            words[int(a)] |= {(h['mask'], h['value']) for h in f['halves'] if h['line'] in lines and h['line'] not in gcc['several']}
    words = tuple((a, tuple(sorted(w))) for a, w in sorted(words.items()) if w)
    if not words:
        return set()
    have = assumed(gcc['elf'], words, tuple(sorted({f['row'] for f in ask.values()})))
    same = lambda x, y: x['op'] == y['op'] and x['line'] == y['line'] and not (x['value'] ^ y['value']) & x['mask'] & y['mask']
    return {i for i, f in ask.items() if any(row == f['row'] and same(f['halves'][0], a) and same(f['halves'][1], b) for row, a, b in have)}


@functools.lru_cache(None)
def between(elf, first, second, hidden=frozenset()):
    """How many instructions stand between two of a program, RISC-V's included, on the shortest way that never goes back. None: no such way, or one of these ways, not only the
    shortest, has an instruction on it that stands for others: MOP, REPLAY, or a call. Leaving out just that way would give the length of another one, and that can be too much.
    hidden: the places where the program pushes a word that is or could be a MOP or a REPLAY, from gate_read.py. The code itself shows only those that are written in it."""
    code = code_of(elf)
    step, stands_for = {}, set(hidden)
    now, seen = [first], {first}
    while now:
        a = now.pop()
        if a == second:
            continue
        w = code.get(a, 0)
        op, to, word = w & 0x7f, [a + 4], (w >> 2 | w << 30) & 0xffffffff
        if w & 3 != 3:
            if (t := BY_OPCODE.get(word >> 24)) and t.name in ('MOP', 'REPLAY'):
                stands_for.add(a)
        elif op == 0x63:
            to.append(branch_target(w, a))
        elif op == 0x6f and w >> 7 & 31 or op == 0x67 and (w >> 7 & 31 or w >> 15 & 31 != 1):      # a call comes back behind itself. A jump to a place in a register can go anywhere
            stands_for.add(a)
        elif op == 0x6f:
            to = [jal_target(w, a)]
        elif op == 0x67:        # a return
            to = []
        step[a] = [x for x in to if a < x <= second and x in code]
        now += [x for x in step[a] if not (x in seen or seen.add(x))]
    reach = {second}
    for a in sorted(step, reverse=True):        # every step goes to a higher address
        if reach & set(step[a]):
            reach.add(a)
    if first not in reach or stands_for & reach:
        return None
    n, now = 0, set(step[first])
    while second not in now:
        n, now = n + 1, {x for a in now for x in step[a]}
    return n


@functools.lru_cache(8)
def code_of(elf):
    return Elf(elf).code


def one_name(h):
    """Does the line name this instruction once?"""
    names = [m.replace('_', '').lower() for m in re.findall(r'\bTTI?_(?:OP_)?(\w+)', h['line'].split(' ', 1)[-1], re.I)]
    return names.count(h['op'].lower()) == 1


def way(program, f):
    """Instructions between the two halves of a finding, or None. A record of an older gate_read.py does not say where a MOP or a REPLAY is pushed, so it gives no number."""
    return between(program['elf'], *(h['addr'] for h in f['halves']), frozenset(program['hidden'])) if 'hidden' in program else None


def same_lines(f, program, gcc):
    """The rule `same lines` for one certain finding: (allowed, the reason against it, instructions between here, and in GCC's closest pair)"""
    if not all(h['origin'] == 'hand-written' and h.get('line') and 'mask' in h for h in f['halves']):
        return False, 'a half that is not hand-written or has no line', None, None
    if not all(map(one_name, f['halves'])):
        return False, 'a line with several instructions of this name: ' + ' / '.join(h['line'] for h in f['halves'] if not one_name(h)), None, None
    there = [g for g in gcc['found'] if g['certain'] and g['row'] == f['row'] and [h.get('line') for h in g['halves']] == [h['line'] for h in f['halves']]
             and all(h['origin'] == 'hand-written' for h in g['halves'])]
    if not there:
        return False, 'GCC\'s has no certain pair from these lines', None, None
    loads = lambda h: 0xffff00 if h['op'] == 'SETDMAREG' and not h['value'] & 0x80 else 0
    like = lambda a, b: a['op'] == b['op'] and a['mask'] == b.get('mask') == 0xffffffff and not (a['value'] ^ b['value']) & ~loads(a)
    there = [g for g in there if all(map(like, f['halves'], g['halves']))]
    if not there:
        return False, 'other instructions or registers than in GCC\'s pair from these lines', None, None
    mine, near = way(program, f), [way(gcc, g) for g in there]
    if mine is None or None in near:
        return False, 'no number for the instructions between: a way around a loop, or through a call, a MOP or a REPLAY', mine, min((n for n in near if n is not None), default=None)
    return mine >= min(near), f'{mine} instructions between, {min(near)} in GCC\'s', mine, min(near)


@functools.lru_cache(None)
def measured_pairs(files=MEASURED_IN):
    """{(row, first word, second word): the word that has to stand between or None} of the pairs that the card never showed wrong. Nothing from a run that failed or was not on the card."""
    got = {}
    for file in files:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', file)) as f:
                r = json.load(f)
        except OSError:
            continue
        if r.get('result') == 'pass' and r.get('target') == 'card' and r.get('check') in ('same_lines', 'hazards_setting'):
            for row, a, b, need in re.findall(r'(HAZ-\d+) (0x[0-9a-f]+) (0x[0-9a-f]+)(?: if [^,]*?(0x[0-9a-f]+) stand between)?', r.get('notes', '')):
                got[row, int(a, 16), int(b, 16)] = int(need, 16) if need else None
    return got


def bits_on_card(files=BITS_IN):
    """{configuration word: the bits that it holds}, from runs that passed on the card, where cfg_defines.h names the same bits."""
    got = collections.defaultdict(set)
    for file in files:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', file)) as f:
                r = json.load(f)
        except OSError:
            continue
        if (r.get('result'), r.get('target'), r.get('check')) == ('pass', 'card', 'same_lines'):
            for word, card, header in re.findall(r'word (0x[0-9a-f]+) holds (0x[0-9a-f]+), cfg_defines.h names (0x[0-9a-f]+)', r.get('notes', '')):
                got[int(word, 16)] |= {int(card, 16), int(header, 16)}
    return {w: v.pop() for w, v in got.items() if len(v) == 1}


def outside(f):
    """Does the SETDMAREG of this pair write only bits that the configuration word of its WRCFG does not hold?"""
    a, b = f['halves']
    if f['row'] != 'HAZ-084' or a.get('mask') != 0xffffffff or b.get('mask') != 0xffffffff:
        return False
    a, b, holds = a['value'], b['value'], bits_on_card()
    half, word = a & 0x7f, b & 0x7fff
    if a >> 24 != 0x45 or a & 0x80 or b >> 24 != 0xb0 or b & 0x8000 or half // 2 != b >> 16 & 0xff or word not in holds:      # 0x80: SETDMAREG of signals, 0x8000: WRCFG of 128 bits
        return False
    return not 0xffff << 16 * (half % 2) & holds[word]


NOP = 0x08000000      # TTNOP, as .ttinsn puts it into the code


@functools.lru_cache(None)
def uncovered(elf, addrs, row):
    """The findings of this row in the program with a NOP at each of these addresses, or None if one of them does not hold a Tensix instruction. The checker names only the last writer of a
    register before its reader: a wait for that one covers the earlier ones. If the last one is let pass without a wait, the earlier ones have to be asked about on their own."""
    with open(elf, 'rb') as f:
        b = bytearray(f.read())
    shoff, (size, n) = struct.unpack_from('<I', b, 32)[0], struct.unpack_from('<HH', b, 46)
    for a in addrs:
        at = [h[4] + a - h[3] for i in range(n) for h in [struct.unpack_from('<10I', b, shoff + i * size)] if h[1] == 1 and h[2] & 4 and h[3] <= a < h[3] + h[5]]
        if len(at) != 1 or struct.unpack_from('<I', b, at[0])[0] & 3 == 3:
            return None
        struct.pack_into('<I', b, at[0], NOP)
    with tempfile.NamedTemporaryFile(suffix='.elf') as f:
        f.write(b)
        f.flush()
        prog, found, where = kernels.read(f.name, None, {row})
    if prog.limits.get('states not followed'):
        return None
    def half(x):
        src = where.get(x.addr, [])
        d = dict(text=x.text(), addr=x.addr, origin=kernels.origin(x.text(), src), line=kernels.key(kernels.naming_line(x.text(), src)))
        return dict(d, op=x.tt.name, mask=x.tt.mask, value=x.tt.value) if x.tt else d
    return [dict(row=f.haz, certain=f.certain, alone=f.alone, distance=f.second.addr - f.first.addr, halves=[half(f.first), half(f.second)]) for f in found]


def behind(f, program, gcc, gone=()):
    """The pairs that `f` covers, which passes for its bits alone, each with its own verdict: the earlier writers of the same register before the same WRCFG. [(finding, allowed, reason)]"""
    gone = tuple(sorted({*gone, f['halves'][0]['addr']}))
    words = {(h['value'], h.get('line')) for g in gone for h in [next((x['halves'][0] for x in [*program['found'], f] if x['halves'][0]['addr'] == g), None)] if h}
    mine = uncovered(program['elf'], gone, f['row'])
    if mine is None:
        return [(f, False, 'nobody can say what this pair covers: its first half does not stand in the code')]
    theirs = uncovered(gcc['elf'], tuple(sorted({g['halves'][0]['addr'] for g in gcc['found'] if g['row'] == f['row'] and (g['halves'][0].get('value'), g['halves'][0].get('line')) in words})), f['row']) or []
    out = []
    for g in mine:
        if g['halves'][1]['addr'] != f['halves'][1]['addr'] or g['halves'][0]['addr'] in gone:
            continue
        if measured(g, program, dict(found=theirs)):
            out.append((g, True, MEASURED))
        elif outside(g):
            out += [(g, True, OUTSIDE), *behind(g, program, gcc, gone)]
        else:
            out.append((g, False, 'an earlier writer of the same register, behind a pair that the word does not hold'))
    return out


def always_between(elf, first, second, words):
    """Does every way from first to second come by these Tensix instructions, in this order? No, if a call, a return or a jump to a place in a register comes before the last of them:
    nobody knows where that goes. What a store pushes is not seen, so it does not count."""
    code = code_of(elf)
    now, seen = [(first + 4, 0)], set()
    while now:
        a, i = now.pop()
        if (a, i) in seen:
            continue
        seen.add((a, i))
        w = code.get(a)
        if a == second or w is None:
            return False
        op = w & 0x7f
        if w & 3 != 3:
            i += (w >> 2 | w << 30) & 0xffffffff == words[i]
            if i < len(words):
                now.append((a + 4, i))
        elif op == 0x67 or op == 0x6f and w >> 7 & 31:
            return False
        elif op == 0x6f:
            now.append((jal_target(w, a), i))
        else:
            now += [(x, i) for x in [a + 4] + [branch_target(w, a)] * (op == 0x63)]
    return True


STALL_CFG_THCON = 0xa2400001


def measured(f, program, gcc):
    """May this pair pass because it was measured? Every bit of both instructions, both named by a source line, and GCC's program has the pair from the same lines."""
    words = lambda x: [(h.get('mask'), h.get('value'), h['origin'], h.get('line')) for h in x['halves']]
    mine, pairs = words(f), measured_pairs()
    if not (all(m == 0xffffffff and o == 'hand-written' and line for m, _, o, line in mine) and any(g['row'] == f['row'] and words(g) == mine for g in gcc['found'])):
        return False
    row, a, b = f['row'], mine[0][1], mine[1][1]
    at = [h['addr'] for h in f['halves']]
    if (row, a, b) in pairs:
        need = pairs[row, a, b]
        return need is None or always_between(program['elf'], *at, [need])
    # RDCFG r, w; ADDDMAREG r, r, size; STALLWAIT(CFG, THCON); WRCFG r, w
    if row == 'HAZ-083' and (a >> 24, b >> 24) == (0xb1, 0xb0) and a & 0xffffff == b & 0xffffff:
        r = a >> 16 & 0xff
        adds = [y for x, z, y in pairs if x == row and z == a and y >> 24 == 0x58 and y >> 12 & 0x3f == y >> 6 & 0x3f == r]
        return any(always_between(program['elf'], *at, [y, STALL_CFG_THCON]) for y in adds)
    return False


def place(h):
    """The source line of a half: the one that names the instruction, or else the innermost one, as for a RISC-V store. None if there is no line number."""
    loc = h['src'][0][1] if h.get('src') else ''
    return h.get('line') or (kernels.short(loc) if re.search(r':[1-9]\d*$', loc) else None)


def from_source(f, gcc):
    """The pairs of GCC's program from the same source lines as this one, if both halves are hand-written. Then the pair is the source's, whatever the distance."""
    at = [(h['op'], place(h)) for h in f['halves']]
    if not all(h['origin'] == 'hand-written' for h in f['halves']) or not all(p and op != '?' for op, p in at):
        return []
    return [g for g in gcc['found'] if g['row'] == f['row'] and [(h['op'], place(h)) for h in g['halves']] == at]


def judge(program, gcc):
    """[(finding, allowed, reason)] against one program of GCC"""
    count = lambda p, certain: collections.Counter(pair(f) for f in p['found'] if f['certain'] or not certain)
    mine, theirs, out = {c: count(program, c) for c in (True, False)}, {c: count(gcc, c) for c in (True, False)}, []
    for f in program['found']:
        k, c = pair(f), f['certain']
        same = 0 < mine[c][k] <= theirs[c][k]
        if c:
            near = min((abs(g['distance']) for g in gcc['found'] if g['certain'] and pair(g) == k), default=0)
            if not same:
                out.append((f, False, f'certain, {mine[c][k]} times, {theirs[c][k]} times in GCC\'s'))
            elif abs(f['distance']) < near and ((n := way(program, f)) is None or n < BETWEEN):
                out.append((f, False, f'certain, {f["distance"]} bytes apart, {near} in GCC\'s, ' + ('no number for the instructions between' if n is None else f'{n} instructions between')))
            else:
                out.append((f, True, 'certain, the same in GCC\'s'))
            continue
        ops = [g for g in gcc['found'] if g['row'] == f['row'] and all(a['op'] == b['op'] for a, b in zip(f['halves'], g['halves']))]
        if same:
            out.append((f, True, 'the same in GCC\'s'))
        elif not ops:
            out.append((f, False, 'GCC\'s has no pair of this row and these opcodes'))
        elif any(h['origin'] != 'hand-written' for h in f['halves']):
            out.append((f, False, f'not hand-written, {mine[c][k]} times, {theirs[c][k]} times in GCC\'s'))
        elif any(all(agree(a, b, gcc['words']) for a, b in zip(f['halves'], g['halves'])) for g in ops):
            out.append((f, True, 'hand-written, and GCC\'s has the pair'))
        else:
            out.append((f, False, 'the operands differ from GCC\'s'))
    no = [i for i, (_, ok, _) in enumerate(out) if not ok]
    for i in written([out[i][0] for i in no], gcc):
        out[no[i]] = out[no[i]][0], True, WRITTEN
    for i, (f, ok, why) in enumerate(out):
        if f['certain'] and not ok:
            may, reason, mine, near = same_lines(f, program, gcc)
            out[i] = dict(f, between=(mine, near)), may, SAME_LINES if may else f'{why}; {reason}'
    out = [(f, True, MEASURED) if not ok and measured(f, program, gcc) else (f, ok, why) for f, ok, why in out]
    for i, (f, ok, _) in enumerate(out):
        if not ok and outside(f):
            out[i] = f, True, OUTSIDE
            out += behind(f, program, gcc)
    for i, (f, ok, _) in enumerate(out):
        if not ok and (there := from_source(f, gcc)):
            out[i] = dict(f, between=(way(program, f), min((n for g in there if (n := way(gcc, g)) is not None), default=None))), True, SOURCES
    return [(f, True, ALONE) if not ok and f.get('alone') else (f, ok, why) for f, ok, why in out]


def own(program, gcc, beside):
    """Are all vector instructions the kernel's own, and does no program on the core have an SFPLOADMACRO, or a word that could be one? beside: the three programs of the kernel, or None if
    they are not all known. Own: asked for by a source line for which GCC's program has a vector instruction too. An SFPNOP without a line is a wait that the compiler put between them."""
    if not beside or any(p.get('macro', True) or 'maybe_macro' not in p or not all(named(p, a) for a in p['maybe_macro']) for p in beside) or 'asked_by' not in program:
        return False
    lines = {x for x in gcc.get('asked_by', {}).values() if x}
    return all(program['asked_by'][str(at)] in lines or op == 'SFPNOP' and not program['asked_by'][str(at)] for op, at, *_ in program['vector'])


def foreign(program, gcc, beside=None):
    """The same for vector instructions outside the math thread. A record without `vector` counts as one without them."""
    kernels_own = own(program, gcc, beside)
    have, lines, also = collections.Counter(), collections.defaultdict(set), {x for v in gcc.get('unknown', {}).values() for x in v}
    for op, _, *line in gcc.get('vector', []):
        have[op] += 1
        lines[op] |= {*line}
    for op, n in sorted(collections.Counter(op for op, *_ in program['vector']).items()):
        if n > have[op]:
            at, named = ', '.join(hex(x) for o, x, *_ in program['vector'] if o == op), {l for o, _, *line in program['vector'] if o == op for l in line or ['']}
            if '' not in named and named <= lines[op] | also:       # more copies of what the source writes: an unrolled loop, or a function in more callers
                yield dict(row='vector unit', certain=False, halves=[dict(text=op.lower(), origin='hand-written', line=f'{len(named)} lines'), dict(text='', origin='')]), True, WRITTEN
                continue
            if kernels_own:
                yield dict(row='vector unit', certain=False, halves=[dict(text=op.lower(), origin='hand-written'), dict(text='', origin='')]), True, OWN
                continue
            yield dict(row='vector unit', certain=False, halves=[dict(text=op.lower(), origin='compiler'), dict(text='', origin='')]), False, f'another thread\'s vector instruction, {n} times at {at[:60]}, {have[op]} times in GCC\'s'


def shifts(who, program, theirs):
    """SFPNOP that GCC's build lacks in a math program with SFPLOADMACRO: written down and not judged. The same shift can happen inside one thread."""
    count = lambda p: sum(op == 'SFPNOP' for op, *_ in p.get('vector', []))
    n, gcc = count(program), max(map(count, theirs))
    if who[1] == 'trisc1' and program.get('macro') and n > gcc:
        return f'note: {" ".join(who)} uses SFPLOADMACRO and has {n} SFPNOP, at most {gcc} in GCC\'s: ' + ', '.join(hex(x) for op, x, *_ in program['vector'] if op == 'SFPNOP')


def image(program):
    """The bytes that are loaded, if the build keeps them beside the ELF file"""
    try:
        with open(re.sub(r'\.elf$', '.bin', program['file']), 'rb') as f:
            return f.read() if program['file'].endswith('.elf') else None
    except OSError:
        return None


def macros(programs):
    """Why an SFPLOADMACRO can run beside these programs, one line each. Empty: it cannot."""
    for who, v in sorted(programs.items()):
        for p in v:
            if p['macro']:
                yield f'{" ".join(who)} uses SFPLOADMACRO'
            if 'maybe_macro' not in p:
                yield f'{" ".join(who)} issues words that could be SFPLOADMACRO at places an older gate_read.py did not write down'
            elif maybe := [a for a in p['maybe_macro'] if not named(p, a)]:
                yield f'{" ".join(who)} issues words that could be SFPLOADMACRO at ' + ', '.join(map(hex, maybe[:8]))


OPCODES = {v.name.replace('_', ''): op for op, v in BY_OPCODE.items()}


def named(program, at):
    """Whether the source says that the word pushed at this address is another instruction: each line that names an instruction there names the same one, by its macro. The library
    pushes TT_ZEROACC(..., i) in a loop. LLVM counts the finished word up, and then its opcode is not known to the checker (B6's request 5, decided by the integrator on 2026-12-28).
    TT_OP_ adds the operands to the opcode, so a large operand can carry into it: the instruction whose opcode lies directly below SFPLOADMACRO's is not taken."""
    lines = program.get('unknown', {}).get(str(at)) or ()
    names = {m.replace('_', '').upper() for x in lines for m in re.findall(r'\bTTI?_(?:OP_)?(\w+)', x)}
    return len(names) == 1 and names <= {n.replace('_', '') for n in TABLE} and OPCODES[min(names)] not in (OPCODES['SFPLOADMACRO'], OPCODES['SFPLOADMACRO'] - 1)


def variants(programs):
    """{variant of a V4a test: why an SFPLOADMACRO can run beside its programs, as macros()}. V4a starts one variant after the other, and each core runs nothing but its three programs
    and the starter. So a variant is all there is, if none of its programs is missing here."""
    starter = {k: v for k, v in programs.items() if k == ('v4a', 'brisc')}
    out = {}
    for test in sorted({k for k, _ in programs if '/' in k}):
        mine = {k: v for k, v in programs.items() if k[0] == test}
        gone = sorted({'trisc0', 'trisc1', 'trisc2'} - {p for _, p in mine}) + ['starter'] * (not starter)
        out[test] = [f'{test}: {", ".join(gone)} not here'] if gone else list(macros({**mine, **starter}))
    return out


def best(who, program, theirs, alone=False, beside=None):
    """The verdict against the program of GCC that refuses least. alone: no SFPLOADMACRO can run at the same time."""
    mine = image(program) if 'file' in program else None
    if mine and any(mine == image(g) for g in theirs):
        return []
    return min((judge(program, g) + (list(foreign(program, g, beside)) if who[1] != 'trisc1' and not alone else []) for g in theirs), key=lambda v: sum(not ok for _, ok, _ in v))


def sources(judged):
    """Every pair that passes because the source writes it, with its lines: the first suspects if the program fails."""
    n = collections.Counter((' '.join(who), *pair(f), *(h.get('line') or '' for h in f['halves'])) for who, v in judged for f, ok, why in v if ok and why == WRITTEN)
    for (who, row, a, b, x, y), k in sorted(n.items()):
        print(f'{WRITTEN}: {who} | {row} | {a} at {x} | {b} at {y} | {k} times')
    return sum(n.values())


def from_same_lines(judged):
    """Every certain pair that passes because GCC's program has it from the same lines. If the program fails, these are looked at first."""
    n = collections.Counter((' '.join(who), *pair(f), *(h['line'] for h in f['halves']), *f['between']) for who, v in judged for f, ok, why in v if ok and why == SAME_LINES)
    for (who, row, a, b, x, y, mine, near), k in sorted(n.items()):
        print(f'{SAME_LINES}: {who} | {row} | {a} at {x} | {b} at {y} | {k} times, {mine} instructions between, {near} in GCC\'s')
    if n:
        print(SAME_LINES_NOTE)
    return sum(n.values())


def by_measuring(judged):
    """Every pair that passes because the card never showed it wrong. If a program fails, these are looked at too."""
    n = collections.Counter((' '.join(who), *pair(f), *(h['line'] for h in f['halves'])) for who, v in judged for f, ok, why in v if ok and why == MEASURED)
    for (who, row, a, b, x, y), k in sorted(n.items()):
        print(f'{MEASURED}: {who} | {row} | {a} at {x} | {b} at {y} | {k} times')
    if n:
        print(f'{MEASURED}: the runs are {", ".join(MEASURED_IN)}')
    if any(k[1] == 'HAZ-021' for k in n):
        print(f'{MEASURED}: for HAZ-021 nobody knows why the STALLWAIT between is enough, since it does not name the vector unit')
    return sum(n.values())


def by_bits(judged):
    """Every pair that passes because the configuration word does not hold what the pair changes."""
    n = collections.Counter((' '.join(who), *pair(f), *(h.get('line') or 'no line' for h in f['halves']), f['halves'][1]['value'] & 0x7fff) for who, v in judged for f, ok, why in v if ok and why == OUTSIDE)
    for (who, row, a, b, x, y, word), k in sorted(n.items()):
        print(f'{OUTSIDE}: {who} | {row} | {a} at {x} | {b} at {y} | {k} times, word {word:#x} holds {bits_on_card()[word]:#x}')
    if n:
        print(f'{OUTSIDE}: the runs are {", ".join(BITS_IN)}')
    return sum(n.values())


def by_source(judged):
    """Every pair that passes only because the source writes it. A note says where LLVM's program has fewer instructions between: there to look first if an answer differs on the card."""
    n = collections.Counter((' '.join(who), *pair(f), *map(place, f['halves']), f['between']) for who, v in judged for f, ok, why in v if ok and why == SOURCES)
    for (who, row, a, b, x, y, (mine, near)), k in sorted(n.items(), key=str):
        print(f'{SOURCES}: {who} | {row} | {a} at {x} | {b} at {y} | {k} times' + (f' | closer than in GCC\'s: {mine} instructions between, {near} there' if None not in (mine, near) and mine < near else ''))
    return sum(n.values())


def not_shown(judged):
    """Every pair whose way nobody has shown, whatever allows it: how many, and how many of them are not hand-written. Those are printed."""
    all_ = [(who, f) for who, v in judged for f, _, _ in v if f.get('alone')]
    n = collections.Counter((' '.join(who), *pair(f), *(h['origin'] for h in f['halves'])) for who, f in all_ if any(h['origin'] != 'hand-written' for h in f['halves']))
    for (who, row, a, b, x, y), k in sorted(n.items()):
        print(f'{ALONE}: {who} | {row} | {a} ({x}) | {b} ({y}) | {k} times')
    return len(all_), sum(n.values())


def table(judged):
    """One line for each kernel, pair and verdict, leaving out what GCC's build has in the same way"""
    n = collections.Counter()
    for who, verdict in judged:
        for f, ok, why in verdict:
            if not ok or not why.endswith('the same in GCC\'s'):
                n[(*who, *pair(f), *(h['origin'] for h in f['halves']), 'allowed' if ok else 'REFUSED', why)] += 1
    print('| Kernel | Row | First | Second | Origins | Times | Verdict | Why |\n|---|---|---|---|---|---|---|---|')
    for (kernel, proc, row, a, b, x, y, ok, why), k in sorted(n.items()):
        print(f'| {kernel} {proc} | {row} | `{a}` | `{b}` | {x}, {y} | {k} | {ok} | {why} |')


def causes(judged):
    """The refusals by cause: the row, the two instructions by their names, and the reason without its numbers. A pair of two source lines in many programs is one cause, not many."""
    n, programs, lines = collections.Counter(), collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    for i, (who, v) in enumerate(judged):
        for f, ok, why in v:
            if not ok:
                k = f['row'], 'certain' if f['certain'] else 'possible', ' -> '.join(filter(None, (h.get('op') or re.split(r' at 0x| \(', re.sub(r'\s*\d+ times', '', h['text']))[0].split(' ')[0] for h in f['halves']))), re.sub(r'-?\d+', 'N', re.sub(r'at 0x.*?, (?=\d+ times in)', 'at .., ', why))
                n[k] += 1
                programs[k][i] += 1
                lines[k][' -> '.join(re.sub(r':\d+ .*', '', h.get('line') or 'no line') + ' ' + h['origin'] for h in f['halves'])] += 1
    print(f'refused, {sum(any(not ok for _, ok, _ in v) for _, v in judged)} of {len(judged)} programs, {len(n)} causes. A program can have several:')
    for k, c in sorted(n.items(), key=lambda x: (x[0][0], -x[1])):
        kernels_ = collections.Counter(' '.join(judged[i][0]) if not judged[i][0][0].count('/') else re.sub(r'/[0-9a-f]+$', '', judged[i][0][0]) + ' ' + judged[i][0][1] for i in programs[k])
        print(f'  {" | ".join(k)} | {c} pairs in {len(programs[k])} programs: {", ".join(f"{x} {m}" for x, m in kernels_.most_common(6))}{" ..." if len(kernels_) > 6 else ""} | from {"; ".join(x for x, _ in lines[k].most_common(3))}')


def main():
    if sys.argv[1] == '--one':
        found, path, gcc = sys.argv[2:]
        theirs = folder(gcc, name(path)).get(name(path)) if name(path) else None
        if not theirs:
            sys.exit(f'no program of GCC to compare {path} with')
        verdict = best(name(path), dict(load(found), elf=f'{found}.elf'), theirs)
        bad = [(f, why) for f, ok, why in verdict if not ok]
        from_same_lines([(name(path), verdict)])
        by_measuring([(name(path), verdict)])
        by_bits([(name(path), verdict)])
        sources([(name(path), verdict)])
        by_source([(name(path), verdict)])
        not_shown([(name(path), verdict)])
        for f, why in bad:
            print(' | '.join(pair(f)), '|', ', '.join(h['origin'] for h in f['halves']), '|', why)
        left = unread({name(path): [load(found)]})
        if left != 'none':
            print(f'gate: words of code that the checker never came to, so nothing is said about them: {left}')
        return bool(bad)
    args = [x for x in sys.argv[1:] if not x.startswith('--')]
    llvm, gcc = map(folder, args)
    if {k: len(v) for k, v in llvm.items()} != {k: len(v) for k, v in gcc.items()} or not llvm:
        print('not the same programs')
        if not set(llvm) <= set(gcc) or not llvm:
            return 1
    alone = False
    if '--all-there-is' in sys.argv:
        why = list(macros(llvm))
        alone = not why
        print('SFPLOADMACRO: ' + ('; '.join(why) if why else f'none of the {sum(map(len, llvm.values()))} programs issues, pushes or records one, or a word that could be one. So the vector instructions of other threads are not judged'))
        print('Where the checker lost sight of a program. An SFPLOADMACRO there would not be seen, so this needs a search through the sources beside it:')
        for who, v in sorted(llvm.items()):
            for p in v:
                left = p.get('limits', {'not written down by an older gate_read.py': 1})
                print(f'  {" ".join(who)}: ' + (', '.join(f'{n} {k}' for k, n in sorted(left.items())) or 'nothing'))
    # each program against every one that GCC made from the same kernel: 410,000 comparisons for Inkling's 4,158 programs. Processes that share the read files, results in the same order
    kernels_of = collections.defaultdict(dict)      # tt-metal's cache: <kernel>/<hash>/<processor>/<file>. The three compute programs of one hash run on a core together, and nothing else does
    for (_, proc), v in llvm.items():
        for p in v:
            kernels_of[os.path.dirname(os.path.dirname(p['file']))][os.path.basename(os.path.dirname(p['file']))] = p
    def beside(p):
        three = kernels_of[os.path.dirname(os.path.dirname(p['file']))]
        return [three[t] for t in ('trisc0', 'trisc1', 'trisc2')] if {'trisc0', 'trisc1', 'trisc2'} <= set(three) else None
    each = variants(llvm)
    global judge_one
    def judge_one(x):
        who, i = x
        return who, best(who, llvm[who][i], gcc[who], alone or each.get(who[0]) == [], beside(llvm[who][i]))
    work = [(k, i) for k, v in sorted(llvm.items()) for i in range(len(v))]
    with multiprocessing.get_context('fork').Pool(int(os.environ.get('JOBS', 1))) as pool:
        judged = pool.map(judge_one, work, chunksize=4)
    if '--table' in sys.argv:
        table(judged)
    if '--causes' in sys.argv:
        causes(judged)
    for x in sys.argv[1:]:
        if x.startswith('--allowed='):      # for a server that builds its programs itself: only_judged.sh lets it link nothing else
            with open(x[10:], 'w') as f:
                f.writelines(f'{d}\n' for d in sorted({loaded.loaded(llvm[who][i]['elf']) for (who, i), (_, v) in zip(work, judged) if all(ok for _, ok, _ in v)}))
    for x in filter(None, (shifts(k, p, gcc[k]) for k, v in sorted(llvm.items()) for p in v)):
        print(x)
    same = [' '.join(k) for k, v in sorted(llvm.items()) for p in v if image(p) and any(image(p) == image(g) for g in gcc[k])]
    if same:
        print(f'the same bytes as GCC\'s, so nothing to judge: {", ".join(same)}')
    n = [collections.Counter('certain' if f['certain'] else 'possible' for v in x.values() for p in v for f in p['found']) for x in (llvm, gcc)]
    certain, on_card, no_bits, first_suspects, the_sources, alone_ = from_same_lines(judged), by_measuring(judged), by_bits(judged), sources(judged), by_source(judged), not_shown(judged)
    bad = collections.Counter(who for who, v in judged for _, ok, _ in v if not ok)
    why = collections.Counter(re.sub(r'\d+', 'N', why) for _, v in judged for _, ok, why in v if ok)
    print('allowed:', dict(why))
    print(f'Gate {"FAIL" if bad else "PASS"}: {len(judged)} programs, findings: LLVM {n[0]["certain"]} certain and {n[0]["possible"]} possible, GCC {n[1]["certain"]} and '
          f'{n[1]["possible"]}, refused {sum(bad.values())}' + (' in ' + ', '.join(' '.join(k) for k in bad) if bad else '')
          + f'; {SAME_LINES}: {certain}; {MEASURED}: {on_card}; {OUTSIDE}: {no_bits}; {WRITTEN}: {first_suspects}; {SOURCES}: {the_sources}; {ALONE}: {alone_[0]}, {alone_[1]} of them not hand-written; words not read: LLVM {unread(llvm)}; GCC {unread(gcc)}')
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
