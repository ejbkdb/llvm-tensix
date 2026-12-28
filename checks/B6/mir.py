"""Writes small programs in LLVM's machine code format, runs B6's pass on them and lets S1's checker judge the object file.

Used by rows.py (one case for each row of spec/hazards.md) and fuzz.py (random programs). Machine code is used and not C++, because a
case has to say exactly which instruction the compiler chose, in which registers, and which the program wrote by hand.

A program is a list of blocks. A block is (items, successors), and falls through to the next one unless it ends in a jump. An item is:
  c(name, **fields)   an instruction the compiler chose
  h(name, **fields)   the same instruction written by hand, with ttinsn
  store(word)         a hand-written instruction pushed by a plain store to __instrn_buffer (ADR-015, point 6)
  raw(text)           a line of machine code that is no Tensix instruction
Each instruction gets a label, c<n> or h<n>, so a finding of the checker can be traced to who wrote it. What the pass inserted has no label.
"""
import functools, itertools, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'hazards'))
from check import Authors, check
from table import ROOT, load

T = load()
TD = os.path.join(os.environ.get('LLVM_SRC', ''), 'llvm/lib/Target/RISCV/RISCVInstrInfoXTTensixGen.td')
OFF = '-riscv-tt-insert-waits=0'


@functools.lru_cache(None)
def operands():
    """Name -> (registers written, operands read, implicit operands), in the order LLVM has them."""
    out = {}
    for m in re.finditer(r'^def (\w+) : TTInst<0x\w+, \(outs([^)]*)\),\s*\(ins(.*?)\),\n(.*?)^}', open(TD).read(), re.M | re.S):
        implicit = [kind + ' $' + r.lower() for key, kind in (('Defs', 'implicit-def'), ('Uses', 'implicit'))
                    for regs in re.findall(rf'let {key} = \[(.*?)\]', m[4]) for r in re.split(r',\s*', regs)]
        out[m[1]] = re.findall(r'\$(\w+)', m[2]), re.findall(r'(\w+)(?:<[^>]*>)?:\$(\w+)', m[3]), implicit
    return out


def c(name, **f):
    outs, ins, implicit = operands()[name]
    unknown = set(f) - set(outs) - {n for _, n in ins}
    assert not unknown, (name, unknown)
    left = ', '.join(f'$l{f.get(n, 0)}' for n in outs)
    right = ', '.join([str(f.get(n, 0)) if re.match('TTU?Imm|TTMode', k) else f'$l{f.get(n, 0)}' for k, n in ins] + implicit)
    return 'c', f'{left + " = " if left else ""}{name} {right}'.rstrip()


def word(name, **f):
    return T[name].encode(f)


def anything():
    """The implicit operands of an instruction that may do anything."""
    return ', '.join(operands()['REPLAY'][2])


def h(name, **f):
    return 'h', f'TTINSN {word(name, **f)}, {anything()}'


def raw(text):
    return '', text


def constant(reg, value):
    hi = (value + 0x800 >> 12) & 0xfffff
    lo = (value & 0xfff) - ((value & 0x800) << 1)
    return [raw(f'${reg} = LUI {hi}'), raw(f'${reg} = ADDI ${reg}, {lo}')]


def push(reg='x11'):
    return [raw('$x12 = LUI target-flags(riscv-hi) @__instrn_buffer'),
            ('h', f'SW ${reg}, $x12, target-flags(riscv-lo) @__instrn_buffer :: (volatile store (s32) into @__instrn_buffer)')]


def store(name, **f):
    return constant('x11', word(name, **f)) + push()


# Registers that nothing else here uses. A call keeps those of the first list.
KEPT, NOT_KEPT = [f'x{i}' for i in (9, *range(18, 28))], [f'x{i}' for i in (5, 6, 7, *range(28, 32))]


def is_stored(item):
    """Whether it is what store() makes."""
    return isinstance(item, list) and bool(item) and item[0][1].startswith('$x11 = LUI')


def far(blocks, registers, pick, begin=0):
    """Takes the constants of stored words away from their stores, as LLVM does when it moves them out of a loop. Each such word gets a register
    of its own, set at the start of block 0. pick(word) is None if a word stays where it is, else a list of (block, word): these blocks set the
    register to something else, so the store has a different word on another path. begin: the first block whose stores are touched."""
    left, front = list(registers), {b: [] for b in range(len(blocks))}

    def change(item):
        if not is_stored(item) or not left:
            return item
        value = (int(item[0][1].split()[-1]) << 12) + int(item[1][1].split()[-1]) & 0xffffffff
        if (others := pick(value)) is None:
            return item
        reg = left.pop()
        front[0] += constant(reg, value)
        for b, w in others:
            front[b] += constant(reg, w)
        return push(reg)
    out = [([change(i) for i in items] if b >= begin else items, succs) for b, (items, succs) in enumerate(blocks)]
    return [([*front[b], *items], succs) for b, (items, succs) in enumerate(out)]


MADE = re.compile(r'\$(' + '|'.join(KEPT + NOT_KEPT) + r') = LUI (\d+)\n( *)\$\1 = ADDI \$\1, (-?\d+)')


def reaching(text):
    """{register of far(): the (LUI, ADDI) immediates that can be in it where it is stored}, for the machine code of one function."""
    blocks = {int(b): code for b, code in re.findall(r'^  bb\.(\d+):?.*?\n(.*?)(?=^  bb\.|^\.\.\.|\Z)', text, re.M | re.S)}
    before = {b: [p for p, code in blocks.items() if re.search(rf'^ *successors: .*%bb\.{b}\b', code, re.M)] for b in blocks}
    out = {}
    for b, code in blocks.items():
        for m in re.finditer(r'\bSW \$(\w+), \$x12, target-flags', code):
            seen, todo = set(), [(b, code[:m.start()])]
            while todo:
                at, part = todo.pop()
                if made := [(hi, lo) for reg, hi, _, lo in MADE.findall(part) if reg == m[1]]:
                    out.setdefault(m[1], {})[made[-1]] = None
                    continue
                todo += [(p, blocks[p]) for p in before[at] if p not in seen]
                seen.update(before[at])
    return out


def settled(text):
    """Programs in which no word depends on the path: in each, every register that far() took holds one of its words on all paths. The checker
    cannot read a word that has another opcode on another path, and these it can. The pass has to be right for each path with each word, because
    it does not follow which path leads to which word. One program means that the text has no such word. See by_paths() for what they leave out."""
    words = {reg: list(w) for f in re.split(r'^---$', text, flags=re.M) for reg, w in reaching(f).items() if len(w) > 1}
    every = list(itertools.product(*words.values()))
    if len(every) > 16:
        raise ValueError(f'{len(every)} programs, one for each choice of words, are too many to judge')
    return [MADE.sub(lambda m, now=dict(zip(words, now)): f'${m[1]} = LUI {now[m[1]][0]}\n{m[3]}${m[1]} = ADDI ${m[1]}, {now[m[1]][1]}'
                     if m[1] in now else m[0], text) for now in every]


def by_paths(text):
    """The same program with a copy of each block for every set of words that the registers of far() can hold there, so each copy knows its words. It
    follows the paths exactly: one store in a loop can push one word in one turn and another in the next, which no settled program shows."""
    split = re.compile(r'^---$', re.M)
    parts, at = split.split(text), 0
    for p, part in enumerate(parts):
        regs = [reg for reg, words in reaching(part).items() if len(words) > 1]
        if not regs:
            continue
        head, first = part[:(m := re.search(r'^  bb\.', part, re.M)).start()], int(re.match(r'  bb\.(\d+)', part[m.start():])[1])
        found = [(int(b), code) for b, code in re.findall(r'^  bb\.(\d+):?.*?\n(.*?)(?=^  bb\.|^\.\.\.|\Z)', part, re.M | re.S)]
        code, behind = dict(found), {b: n for (b, _), (n, _) in zip(found, found[1:])}
        number, todo, out = {}, [(first, (None,) * len(regs))], []
        name = lambda key: number.setdefault(key, len(number))
        name(todo[0])
        done = set()
        while todo:
            if (key := todo.pop()) in done:
                continue
            done.add(key)
            block, words = key
            words = dict(zip(regs, words))
            words.update({reg: (hi, lo) for reg, hi, _, lo in MADE.findall(code[block]) if reg in words})
            now, copy = tuple(words[reg] for reg in regs), len(done)
            lines = [x for x in code[block].rstrip('\n').split('\n')]
            succs = [int(x) for x in re.findall(r'%bb\.(\d+)', next((x for x in lines if x.strip().startswith('successors:')), ''))]
            lines = [x for x in lines if not x.strip().startswith('successors:')]
            jumps = {int(x) for line in lines for x in re.findall(r'%bb\.(\d+)', line)}
            lines = [re.sub(r'%bb\.(\d+)', lambda m: f'%bb.{name((int(m[1]), now))}', x) for x in lines]
            # Labels are symbols, so each copy has its own.
            lines = [re.sub(r'mcsymbol ([ch])(\d+)>', lambda m: f'mcsymbol {m[1]}{copy * 100000 + int(m[2])}>', x) for x in lines]
            todo += [(b, now) for b in succs if b in jumps]
            falls = behind.get(block)
            if falls in succs and not any('PseudoRET' in x for x in lines):
                if (falls, now) in done:                        # else it is the next one here
                    lines.append(f'    PseudoBR %bb.{name((falls, now))}')
                todo.append((falls, now))
            succs = ', '.join(f'%bb.{name((b, now))}' for b in dict.fromkeys(succs))
            out.append(f'  bb.{name(key)}:\n' + (f'    successors: {succs}\n' if succs else '') + '\n'.join(lines) + '\n')
        parts[p] = head + '\n'.join(out) + '...\n'
        at += 1
    return '---'.join(parts) if at else None


def judge_settled(path, text, how=lambda r: r.judge(mixed=True)):
    """What the checker finds in the settled programs of a text and in the one that follows the paths, with the pass off."""
    out, programs = [], settled(text)
    if len(programs) > 1:
        programs.append(by_paths(text))
    for i, t in enumerate(programs):
        p = f'{path[:-4]}-s{i}.mir'
        open(p, 'w').write(t)
        out += how(Result(p, OFF))
    return out


def judge_passed(on, path, how=lambda r: r.judge(mixed=True)):
    """What the checker finds in `on`, a program after the pass. If a word depends on the path, only the programs of judge_settled() can say it: in the
    program itself the checker does not know the conditions of such a STALLWAIT, and reports a pair that has its wait."""
    text = after_pass(path)
    return judge_settled(path, text, how) if len(settled(text)) > 1 else how(on)


def register_store(address):
    """A RISC-V store to a fixed address."""
    return constant('x13', address) + [('h', 'SW $x10, $x13, 0')]


def call():
    """A call of f. What it destroys is set again, so that the program stays well-formed."""
    return [raw('PseudoCALL target-flags(riscv-call) @f, csr_ilp32_lp64, implicit-def dead $x1, implicit-def $x2'),
            *[raw(f'$l{i} = IMPLICIT_DEF') for i in range(8)], *[raw(f'$x{i} = IMPLICIT_DEF') for i in range(10, 18)]]


def replay(start, count, execute, load):
    return 'h', f'REPLAY {start}, {count}, {execute}, {load}, {anything()}'


def flat(items):
    return [x for i in items for x in (i if isinstance(i, list) else [i])]


def body(blocks, n):
    """The blocks of one function, and the number the next instruction gets."""
    if not isinstance(blocks[0], tuple) or not isinstance(blocks[0][0], list):
        blocks = [(blocks, [])]
    out = []
    used = [r for r in KEPT + NOT_KEPT if any(re.search(rf'\${r}\b', line) for items, _ in blocks for _, line in flat(items))]
    for b, (items, succs) in enumerate(blocks):
        out.append(f'  bb.{b}:')
        if succs:
            out.append('    successors: ' + ', '.join(f'%bb.{s}' for s in dict.fromkeys(succs)))
        out.append('    liveins: ' + ', '.join(f'$l{i}' for i in range(8)) + ', ' + ', '.join(f'$x{i}' for i in [8, *range(10, 18)])
                   + ''.join(f', ${r}' for r in used) + '\n')
        for who, line in flat(items):
            if who:
                left, sep, mem = line.partition(' ::')
                comma = '' if left.split(' = ')[-1].count(' ') == 0 else ','
                line = f'{left}{comma} pre-instr-symbol <mcsymbol {who}{n}>{sep}{mem}'
                n += 1
            out.append('    ' + line)
        if not succs:
            out.append('    PseudoRET')
    return '\n'.join(out), n


def text(blocks, callee=None):
    """main, and a function f that it can call."""
    main, n = body(blocks, 0)
    names = [('main', main)] + ([('f', body(callee, n)[0])] if callee else [])
    return ('--- |\n  target triple = "riscv32"\n  @__instrn_buffer = external global [0 x i32]\n'
            + ''.join(f'  define void @{f}() {{ ret void }}\n' for f, _ in names) + '...\n'
            + ''.join(f'---\nname: {f}\ntracksRegLiveness: true\nbody: |\n{b}\n...\n' for f, b in names))


def labels(prog):
    """Address -> c<n> or h<n>."""
    if not hasattr(prog, 'labels'):
        prog.labels = {a: n for n, a in prog.elf.symbols.items() if re.fullmatch(r'[ch]\d+', n)}
        prog.owners = {a: n[0] for a, n in prog.labels.items()}
    return prog.labels


def owners(prog):
    """Address -> c or h, from the labels."""
    labels(prog)
    return prog.owners


def recorded(path):
    """The labels of what stands inside a recording, RISC-V stores included."""
    out, left = set(), 0
    for line in open(path):
        if not (m := re.search(r'mcsymbol ([ch]\d+)>', line)):
            continue
        if r := re.search(r'REPLAY \d+, (\d+), \d+, (\d)', line):
            left = int(r[1]) if r[2] == '1' else 0
        elif left:
            out.add(m[1])
            left -= 'SW $x10' not in line
    return out


class Labels(Authors):
    """Authors by the labels. The checker then goes on past a hand-written pair, which could hide one with a chosen instruction behind it."""

    def __init__(self, prog):
        self.hand = lambda n: owners(prog).get(n.addr) == 'h'

    def blameless(self, haz, first, second):
        return self.hand(first) and self.hand(second)

    def hides(self, haz, first, again):
        return self.hand(first) or not self.hand(again)


UNCOUNTED = ', which the compiler chose; how many instructions it makes of the source is not fixed'


class Result:
    """What the pass made of a program: .refused is the text of the errors, or None. The rest exists only without errors."""

    def __init__(self, path, *flags):
        llc = os.path.join(os.environ['LLVM_BUILD'], 'bin', 'llc')
        self.object = path[:-4] + ('.off' if OFF in flags else '.on') + '.o'
        r = subprocess.run([llc, '-mtriple=riscv32', '-mcpu=tt-bh-tensix', '-start-before=riscv-tensix-hazards', '-filetype=obj', path,
                            '-o', self.object, *flags], capture_output=True, text=True)
        # The warning that nobody counts what the compiler chose in a recording (PAS-replay_8) says nothing about a wait, so it excuses no pair. It is kept apart.
        lines = r.stderr.splitlines(keepends=True)
        self.uncounted = [x for x in lines if UNCOUNTED in x]
        self.messages = ''.join(x for x in lines if UNCOUNTED not in x).strip('\n')
        self.refused = r.stderr if r.returncode else None
        self.object_made = not r.returncode
        if r.returncode and not re.search(r'^error: .*(inserts nothing|does not count the wait)', r.stderr, re.M):
            raise RuntimeError(f'{path}: ' + (r.stderr.partition('*** Bad machine code')[2] or r.stderr)[:500])

    def outside(self):
        """Pairs of the compiler that are not inside one recording, as text. Only for those can a wait be placed."""
        prog, found = check(self.object, authors=Labels)
        inside, name = recorded(self.object[:self.object.rindex('.o')].rpartition('.')[0] + '.mir'), lambda n: labels(prog).get(n.addr, '')
        return [f.line() for f in found if {name(f.first)[:1], name(f.second)[:1]} != {'h'}
                and not {name(f.first), name(f.second)} <= inside]

    def authors_inside(self):
        """Who wrote the two of each pair inside one recording, for example {'cc', 'ch'}. For a program made with the pass off."""
        prog, found = check(self.object, authors=Labels)
        inside, name = recorded(self.object[:self.object.rindex('.o')].rpartition('.')[0] + '.mir'), lambda n: labels(prog).get(n.addr, '?')
        return {name(f.first)[0] + name(f.second)[0] for f in found if {name(f.first), name(f.second)} <= inside} - {'hh'}

    def judge(self, rows=None, mixed=False):
        """Findings of S1's checker as (row, who wrote the first, who wrote the second, line). '' is an instruction the pass inserted.
        mixed: only those that are not hand-written on both sides."""
        prog, found = check(self.object, rows, Labels if mixed else None)
        who = lambda n: owners(prog).get(n.addr, '')
        return [(f.haz, who(f.first), who(f.second), f.line()) for f in found if not mixed or (who(f.first), who(f.second)) != ('h', 'h')]


def after_pass(path):
    """The program with the waits, as text."""
    llc = os.path.join(os.environ['LLVM_BUILD'], 'bin', 'llc')
    return subprocess.run([llc, '-mtriple=riscv32', '-mcpu=tt-bh-tensix', '-run-pass=riscv-tensix-hazards', path, '-o', '-'],
                          capture_output=True, text=True, check=True).stdout


def build(folder, name, blocks, *flags, callee=None):
    path = os.path.join(folder, name + '.mir')
    open(path, 'w').write(text(blocks, callee))
    return Result(path, *flags)


def same(a, b):
    """Two object files made from one program. They differ as soon as an instruction is added."""
    return open(a.object, 'rb').read() == open(b.object, 'rb').read()


HEAD = """# One pair for each row of the project's list of hazards, without and with the wait
# in the program. If the compiler can choose one of the two instructions it does so
# here, and the pass adds the wait. Rows whose two instructions are always
# hand-written (TTINSN) stay as they are. Written by checks/B6/rows.py of the
# project, which also lets a second tool judge the result.
# HAZ-030 and HAZ-031 need 800 and 1800 instructions and have no second function.
# Spec: ADR-015, HAZ-001 to HAZ-103
# RUN: llc -mtriple=riscv32 -mcpu=tt-bh-tensix -run-pass=riscv-tensix-hazards \\
# RUN:   -verify-machineinstrs %s -o - | FileCheck %s
"""


def compilers():
    """For the evidence: which llc ran. An object file made from machine code does not name its compiler, so there is no list of names."""
    return {'test': (os.path.join(os.environ['LLVM_BUILD'], 'bin', 'llc'), None)}
