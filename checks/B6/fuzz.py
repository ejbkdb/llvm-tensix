#!/usr/bin/env python3
"""Random programs with branches, loops, calls and replays: after B6's pass S1's checker finds no pair in which the compiler had a hand.

  fuzz.py [--count N] [--seed S] [--keep FOLDER] [--only I]

Each program mixes instructions chosen by the compiler with hand-written ones (ttinsn, stores to the instruction buffer, REPLAY). Its
blocks, branches and loops are random too. The word of a stored instruction is made next to the store, or in front of everything, where LLVM
puts it if the store is in a loop. On other paths it can be another word, even another instruction, as after a switch whose cases LLVM has
joined; the checker then judges the program once for each combination of the words, and once more with a copy of each block for the words that
reach it, which shows a store in a loop that pushes another word in the next turn. One program in eight is made for this, and one in eight has many words that
nobody can read, between instructions whose results the hardware does not expect. Five things are asked:
  1. with the pass on, the checker finds no pair with a chosen instruction, or with one that the pass inserted (ADR-015, point 1);
  2. the same with one more hand-written instruction before the return or at the entry, which stands for the caller (point 4);
  3. nearly every inserted wait is needed: without it the checker finds such a pair, with or without that instruction. Those that are not
     are counted and shown as `spare`, see MOST_SPARE. Programs with a call, SFPLOADMACRO or code of unknown content are left out: there
     the pass assumes the worst case;
  4. a program without an instruction of the compiler stays as it is, whatever it pushes: an SFPNOP can move the schedule of an SFPLOADMACRO,
     also of one on another thread;
  5. if the pass refuses a program, as a wait would have to go inside a recording (point 3), the checker finds a pair with the pass off.
The seed is new for each run and printed. The same seed gives the same programs.
What it relies on: checks/hazards/check.py for following every path of the object file. It shares no code with the pass.
What a pass proves: on these programs the pass misses nothing that the checker can see.
What it does not prove: anything the checker does not follow, such as a store to an address it cannot read. rows.py and LLVM's tests
have those. In programs with a call only results that land late and SFPCONFIG are used: the pass follows other hazards in one function only.
"""
import argparse, os, random, re, shutil, sys, tempfile
from mir import KEPT, NOT_KEPT, OFF, ROOT, T, Result, after_pass, build, compilers, c, call, far, flat, h, judge_passed, judge_settled, operands, push, raw, register_store, replay, same, settled, store
sys.path.insert(0, os.path.join(ROOT, 'tools', 'trace'))
import evidence
import pool

LATE = 'SFPMAD', 'SFPADD', 'SFPMUL', 'SFPMUL24', 'SFPADDI', 'SFPMULI', 'SFPLUT', 'SFPLUTFP32'


def vector(r, hand):
    """A vector instruction, most often one that late results are about. Few registers, so that they meet."""
    reg = lambda: r.choice((0, 1, 1, 2, 7))
    name = r.choice(LATE) if r.random() < .4 else r.choice((
        'SFPAND', 'SFPOR', 'SFPARECIP', 'SFPIADD', 'SFPSHFT', 'SFPCONFIG', 'SFPSETEXP', 'SFPSETMAN', 'SFPSETSGN', 'SFPSWAP', 'SFPSHFT2',
        'SFPLOADI', 'SFPLOAD', 'SFPSTORE', 'SFPMOV', 'SFPABS', 'SFPTRANSP', 'SFPPUSHC', 'SFPNOP', 'SFPXOR', 'SFPCAST', 'SFPSTOCHRND', 'SFPLE'))
    f = {}
    for n in (T[name].fields if hand else [x for x in operands()[name][0] + [n for _, n in operands()[name][1]]]):
        if n in ('vd', 'vc', 'vb', 'va'):
            f[n] = reg()
        elif n in ('mod0', 'mod1'):
            f[n] = r.choice((0, 1, 5, 8, 10, 3, 14))
        elif n == 'mod1_mirror' or n == 'imm12' and hand:
            f[n] = r.choice((0, 1, 8))
        elif n == 'rounding':
            f[n] = r.randrange(2)
    if name == 'SFPCONFIG':
        f.update(vd=r.choice((0, 4, 8, 11, 15)), mod1=r.choice((0, 1)))
    if name == 'SFPSWAP' or name == 'SFPSTORE' or name == 'SFPLOAD':
        f.pop('imm12', 0)
    if hand and name in ('SFPMOV', 'SFPABS') and r.random() < .3:
        f['vd'] = 12
    return name, f


# Word 7 of the configuration is one that SFPLOAD and SFPSTORE read (VECTOR_READS of checks/hazards/rules.py). The pass waits for every word, so another
# one would count as a wait that is not needed. REG2FLOP reaches none of them.
OTHERS = [('MVMUL', {}), ('ELWADD', {}), ('MOVD2A', {}), ('ZEROACC', {}), ('PACR', {}), ('UNPACR', {}), ('UNPACR', dict(Unpack_block_selection=1)), ('SEMPOST', {}),
          ('SEMGET', {}), ('INCRWC', {}), ('NOP', {}), ('WRCFG', dict(CfgReg=7)), ('WRCFG', dict(CfgReg=184, wr128b=1)), ('CFGSHIFTMASK', dict(CfgReg=7)),
          ('STREAMWRCFG', dict(CfgReg=7)), ('SETC16', {}), ('SETC16', dict(setc16_reg=5)),
          *[('STALLWAIT', dict(stall_res=s, wait_res=w)) for s, w in ((256, 2), (256, 0x800), (2, 0x800), (0, 0), (256, 0x7fff), (64, 16))]]


def tensix(r, kind):
    """One instruction, written by somebody."""
    x = r.random()
    if kind == 'unread' and x < .35:
        # HAZ-017 is the only late result that a word which is not known does not hide: the pass waits behind such a word for each read that the hardware does not see.
        return push('x10') if x < .15 else h('MOP', mop_type=1) if x < .2 else h('SFPLUTFP32', vd=r.choice((0, 1, 2)), mod1=r.choice((8, 10)), mod1_mirror=r.choice((0, 0, 8)))
    if x < .5 or kind == 'unread' and x < .6:
        n, f = vector(r, False)
        return c(n, **f)
    if x < .6 and kind == 'macro':
        return h('SFPLOADMACRO', vd=r.randrange(4), macro=r.randrange(4))
    n, f = r.choice(OTHERS) if kind != 'call' and x < .8 else vector(r, True)
    if x > .97 and kind == 'macro':
        return push('x10')          # the word is not known
    return store(n, **f) if r.random() < (.7 if kind == 'words' else .3) else h(n, **f)


def block(r, kind):
    out = []
    for _ in range(r.randrange(1, 7)):
        x = r.random()
        if x < .1:
            out.append(raw('$x0 = ADDI $x0, 0'))
        elif x < .15 and kind != 'call':
            # The seed (0xffef02e8) comes with a store to word 7. Alone, the pass's STALLWAIT for it is one that no row asks for in front of an
            # SFPLOAD. It makes sure that the seed has arrived before its 800 cycles count, and the checker does not follow that.
            out += [register_store(a) for a in r.choice(((0xffef001c,), (0xffb00000,), (0xffef02e8, 0xffef001c)))]
        elif x < .3 and kind == 'call':
            out.append(call())
        elif x < .4 and kind == 'replay':
            n, start = r.randrange(1, 5), r.randrange(0, 30)
            if r.random() < .6:
                body = [tensix(r, kind) for _ in range(n)]
                out += [replay(start, n, r.randrange(2), 1), *body]
                if r.random() < .5:
                    out.append(tensix(r, kind))
            # What was only recorded is played, or the checker would not see a pair inside that the pass refuses.
            out += [replay(start, n, 0, 0)] * r.randrange(1, 3)
        else:
            out.append(tensix(r, kind))
    return out


def program(r, kind):
    n = r.choice((1, 1, 2, 3, 4, 5) if kind != 'words' else (2, 3, 4))
    blocks = []
    for b in range(n):
        items, succs = block(r, kind), [b + 1] if b + 1 < n else []
        if b + 1 < n and r.random() < (.7 if kind != 'words' else .95):
            t = r.randrange(n if kind != 'words' or r.random() < .3 else b + 1)      # mostly loops, so that another block's word comes back
            items.append(raw(f'BNE $x8, $x0, %bb.{t}'))
            succs.append(t)
        blocks.append((items, succs))
    if kind == 'replay':
        # Fills the whole buffer, so that no REPLAY plays what this function has not recorded. The pass assumes the worst of that.
        blocks[0] = [replay(0, 32, 0, 1), *[h('NOP')] * 32, *blocks[0][0]], blocks[0][1]
        if n > 1 and any(0 in s for _, s in blocks):
            blocks = [([*blocks[0][0][:33]], [1])] + [([x if not isinstance(x, tuple) else (x[0], bump(x[1])) for x in i], [t + 1 for t in s])
                                                     for i, s in [(blocks[0][0][33:], blocks[0][1])] + blocks[1:]]
    return blocks


def move_constants(r, blocks, registers, kind):
    """Half of the stored words are not made next to the store. Some of them differ between paths. Of the kind `words` at most two stores are taken
    away from their constants, each with up to three words: more combinations are too many to judge."""
    many = kind == 'words'

    def pick(word):
        if not many and r.random() < .5:
            return None
        if len(blocks) == 1 or not many and r.random() < .6:
            return []
        # The same instruction with another field, or other instructions, as a switch leaves them whose cases LLVM has joined. OTHERS are not
        # for programs with a call.
        if r.random() < (.3 if many else .5):
            return [(r.randrange(1, len(blocks)), word ^ 1 << r.randrange(23))]
        out = []
        for _ in range(r.randrange(1, 3 if many else 4)):
            n, f = r.choice(OTHERS) if kind != 'call' and r.random() < .5 else vector(r, True)
            out.append((r.randrange(1, len(blocks)), T[n].encode(f)))
        return out
    # What only block 0 pushes can have no other word.
    return far(blocks, registers[:2] if many else registers, pick, begin=int(many))


def by_hand(r, item):
    """The same program without an instruction of the compiler."""
    if isinstance(item, list):
        return [by_hand(r, x) for x in item]
    if item[0] != 'c':
        return item
    name, fields = vector(r, True)
    return h(name, **fields)


def bump(line):
    """The line, after a block was put in front."""
    return re.sub(r'%bb\.(\d+)', lambda m: f'%bb.{int(m[1]) + 1}', line)


# A wait too many costs a cycle and is no wrong result. The pass joins what it knows of several paths and of several contents of a replay
# slot, so a few are left: 13 of 19700 when this was written. Removing them needs a second solution of the data flow, and that is not worth
# a more difficult proof. More than this part of all waits means that the pass has become worse. One program can have five of them, so the part is judged over
# at least this many programs: of ten runs with 2000, one had 11 of 1758 and all together 45 of 18248. A missing wait fails a run of any size.
MOST_SPARE, ENOUGH = 1 / 200, 10000
# What the message of a refused program is about, for the counts.
MESSAGES = {"a wait after (a store to|'tt)": 'code that cannot be read', 'a wait between': 'semaphore, or what SFPCONFIG set',
            'a wait after (a|an) .* by': 'hazard that takes longer', 'a RISC-V': 'SETC16', '(an|a vector) instruction between': 'late result',
            'a vector instruction behind': 'result at the end of the function that the hardware does not expect'}
AT_END = "'sfplutfp32' may need a vector instruction behind it before the function ends, but the compiler inserts nothing next to a hand-written instruction"
AUTHORS = {'c': 'chosen', 'h': 'hand', '?': 'unlabelled'}
KINDS = 'plain', 'plain', 'call', 'replay', 'macro', 'hand', 'words', 'unread'
WAIT = re.compile(r'^    (SFPNOP|STALLWAIT|\$x0 = ADDI \$x0, 0)(?!.*pre-instr-symbol)')


# What a caller can go on with that needs a wait: a reader of each register, a template and SFPLOADMACRO.
TAILS = [h('SFPIADD', vd=i, vc=11)[1] for i in range(8)] + [h('SFPMOV', vd=12)[1], h('SFPLOADMACRO')[1]]


# What a caller can leave behind: a late result in each register.
HEADS = [h('SFPMUL', vd=i)[1] for i in range(8)]


def open_outside(path, lines):
    """Pairs of a chosen instruction with what a caller may go on with or have left behind. The caller's instruction has no label."""
    out, first = [], next(i for i, x in enumerate(lines) if x.startswith('    liveins:'))
    for tail in TAILS:
        open(path, 'w').write('\n'.join(x.replace('PseudoRET', f'{tail}\n    PseudoRET') for x in lines))
        out += [f'at the return: {f[3]}' for f in Result(path, OFF).judge(mixed=True) if (f[1], f[2]) == ('c', '')]
    for head in HEADS:
        # In a block of its own: the first block of the function can be a loop, and the caller runs once.
        begin = next(i for i, x in enumerate(lines) if re.match(r'  bb\.0\b', x))
        body = [re.sub(r'\bbb\.(\d+)', lambda m: f'bb.{int(m[1]) + 1}', x) for x in lines[begin:]]
        open(path, 'w').write('\n'.join([*lines[:begin], '  bb.0:', '    successors: %bb.1', lines[first], '', f'    {head}', '', *body]))
        # The caller's result is one half of the pair, or it holds back a store of this function that the matrix unit then overtakes.
        out += [f'at the entry: {f[3]}' for f in Result(path, OFF).judge(mixed=True)
                if (f[1], f[2]) == ('', 'c') and f[0] <= 'HAZ-017' or f[0] == 'HAZ-048' and 'c' in f[1:3]]
    return out


def extra(path, text):
    """Pairs with the caller, and inserted waits without which the checker still finds nothing."""
    lines, out = after_pass(path).split('\n'), []
    out += [f'open {x}' for t in settled('\n'.join(lines)) for x in open_outside(f'{path[:-4]}-tail.mir', t.split('\n'))]
    mine = [i for i, x in enumerate(lines) if WAIT.match(x)]
    written = text.count('$x0 = ADDI $x0, 0')
    for i in mine:
        if 'ADDI' in lines[i] and written:
            continue
        rest = next(x for x in lines[i + 1:] if x.strip() and not WAIT.match(x))
        p = f'{path[:-4]}-{i}.mir'
        left = lines[:i] + lines[i + 1:]
        left = '\n'.join(left)
        if not judge_settled(p, left) and not any(open_outside(p, t.split('\n')) for t in settled(left)):
            out.append(f'line {i + 1} is not needed: {lines[i].strip()} before {rest.strip()}')
    return out, len(mine)


def run(job):
    seed, i, folder = job
    r = random.Random(f'{seed}-{i}')
    kind = KINDS[i % len(KINDS)]
    hand, kind = kind == 'hand', r.choice(('macro', 'call', 'replay')) if kind == 'hand' else kind
    blocks, callee = program(r, kind), program(r, kind) if kind == 'call' else None
    if hand:
        blocks, callee = [[(by_hand(r, items), succs) for items, succs in f] if f else None for f in (blocks, callee)]
    blocks = move_constants(r, blocks, KEPT, kind)
    # f saves no registers, so it has only those that a call destroys, and none if it calls itself.
    if callee and not any('PseudoCALL' in line for items, _ in callee for _, line in flat(items)):
        callee = move_constants(r, callee, NOT_KEPT, kind)
    name = f'p{i}'
    tally = dict(programs=1, refused=0, found_off=0, waits=0, spare=0, several=0)
    try:
        off, on = build(folder, name, blocks, OFF, callee=callee), build(folder, name, blocks, callee=callee)
        if hand:
            return tally, [] if same(off, on) else [f'{i} {kind}: the pass changed a program without an instruction of the compiler']
        tally['several'] = int(len(settled(open(f'{folder}/{name}.mir').read())) > 1)
        return judged(str(i), kind, f'{folder}/{name}.mir', off, on, tally)
    except Exception as e:
        return tally, [f'{i} {kind}: {type(e).__name__}: {str(e)[:700]}']


def judged(i, kind, path, off, on, tally):
    """What the checker says of a program without and with the waits: (counts, faults, waits that are not needed)."""
    notes = []
    before = judge_settled(path, open(path).read())
    tally['found_off'] = bool(before)
    if on.messages:
        tally['refused'] = 1
        for severity, text in re.findall(r"^(error|warning): .*?' (?:may need|needs) (.*?), but ", on.messages, re.M):
            what = next(name for pattern, name in MESSAGES.items() if re.match(pattern, text))
            tally[f'{severity}: {what}'] = tally.get(f'{severity}: {what}', 0) + 1
        for who in off.authors_inside():
            tally[f'refused, a pair {AUTHORS[who[0]]}-{AUTHORS[who[1]]}'] = 1
        if on.refused:
            return tally, [] if before else [f'{i} {kind}: refused without a reason: {on.messages}']
        # A warning excuses a pair inside a recording, and the one about HAZ-017 a pair over the end of a function. Nothing else.
        left = [x for x in judge_settled(path, after_pass(path), Result.outside) if not (AT_END in on.messages and x.startswith('HAZ-017'))]
        return tally, [f'{i} {kind}: warned, but not about this: {x}' for x in left][:3]
    wrong = [f'{i} {kind}: {f[3]}' for f in judge_passed(on, path)]
    if kind in ('plain', 'replay', 'words') and not wrong:
        left, tally['waits'] = extra(path, open(path).read())
        spare = [x for x in left if 'is not needed' in x]
        tally['spare'] = len(spare)
        wrong += [f'{i} {kind}: {x}' for x in left if x not in spare]
        notes = [f'{i} {kind}: {x}' for x in spare]
    return tally, wrong[:3], notes


# Programs that random runs have found, kept as they were unless it says otherwise. File: how many of its waits are not needed, and whether the checker
# finds a pair with the pass off.
#   conditions   seed 4068064488, program 321: two paths push a STALLWAIT with different conditions, and both cover the pair behind it. This check
#                itself called that a missing wait, because it asked the checker about the program with both words.
#   slots        seed 1985271554, program 1527: SFPLOADMACRO, and a slot of the replay buffer with several contents. The most waits too many in one
#                program: eight. The number may fall.
#   turns        written for this: a loop with one store that pushes an SFPMAD in the first turn and an MVMUL in the second. The chosen SFPSTORE between
#                them is held back by the one, and the other overtakes it (HAZ-048). Each word alone shows nothing.
#   unexpected   seed 1501007355, program 648, cut down to the pair: SFPLUTFP32 with a target that the hardware does not expect (HAZ-017), a word that nobody can read, a chosen
#                reader. The pass took the word for the instruction between them.
FIXED = {'conditions.mir': (0, False), 'slots.mir': (8, True), 'turns.mir': (0, True), 'unexpected.mir': (0, True)}


def run_fixed(folder):
    """The faults in the kept programs."""
    wrong = []
    for f, (most, found) in FIXED.items():
        path = shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'programs', f), folder)
        tally, faults, _ = judged(f, 'replay', path, Result(path, OFF), Result(path), dict(waits=0, spare=0))
        if tally['found_off'] != found:
            faults.append(f'{f}: with the pass off the checker finds {"nothing" if found else "a pair"}')
        wrong += faults + [f'{f}: {tally["spare"]} waits are not needed, more than {most}'] * (tally['spare'] > most)
    return wrong


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--count', type=int, default=ENOUGH)
    ap.add_argument('--seed', type=int, default=random.SystemRandom().randrange(1 << 32))
    ap.add_argument('--only', type=int)
    ap.add_argument('--keep')
    a = ap.parse_args()
    evidence.start('b6.fuzz', target='none')
    print(f'fuzz: seed {a.seed}')
    total, wrong, spare = {}, [], []
    with tempfile.TemporaryDirectory() as t:
        folder = a.keep or t
        os.makedirs(folder, exist_ok=True)
        if a.only is None:
            wrong += run_fixed(folder)
        jobs = [(a.seed, i, folder) for i in (range(a.count) if a.only is None else [a.only])]
        done = sorted(pool.each(run, jobs, int(os.environ.get('CPUS', 8)), name=lambda j: f'program {j[1]}'), key=lambda x: x[0])
        for _, (tally, w, *n) in done:
            wrong += w
            spare += [x for y in n for x in y]
            for k, v in tally.items():
                total[k] = total.get(k, 0) + v
    if a.only is None:
        print(f'fuzz: {len(FIXED)} kept programs')
    if a.only is None and a.count >= 100 and not total['found_off']:
        wrong.append('the checker finds nothing with the pass off, so this shows nothing')
    if a.only is None and a.count >= ENOUGH and len(spare) > total['waits'] * MOST_SPARE:
        wrong.append(f'{len(spare)} of {total["waits"]} waits are not needed, more than one in {round(1 / MOST_SPARE)}')
    for w in wrong[:40]:
        print('   ', w)
    for x in spare[:20]:
        print('    slower than necessary, not wrong:', x.split(', implicit')[0])
    plain = ('programs', 'several', 'refused', 'found_off', 'waits', 'spare')
    print('fuzz: ' + ', '.join(f'{total[k]} {k}' for k in plain if k in total) + f', {len(wrong)} wrong')
    for k in sorted(set(total) - set(plain)):
        print(f'fuzz: refused, {total[k]} x {k.removeprefix("refused, ")}')
    print(('fuzz FAIL' if wrong else 'fuzz PASS') + f', {total.get("spare", 0)} of {total.get("waits", 0)} waits not needed'
          + ('' if a.count >= ENOUGH else f'. That part is judged from {ENOUGH} programs on'))
    evidence.write('b6.fuzz', target='none', ids=['ADR-015'], failures=wrong, seed=a.seed, counts=total, compilers=compilers(),
                   notes='several: programs with a store whose word depends on the path. '
                   'found_off: programs in which the checker finds a pair of the compiler with the pass off. refused: a wait would '
                   'have to go inside a recording.')
    sys.exit(bool(wrong))
