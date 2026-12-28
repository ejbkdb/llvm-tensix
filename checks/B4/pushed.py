#!/usr/bin/env python3
"""Programs that hand instructions to the coprocessor themselves, in between vector code: each result is what the program means.

  pushed.py --count n [--seed n] [--cc compiler] [--keep folder]

The instructions change what vector code depends on: the lanes (SFPSETCC, SFPENCC), L12 to L14 (SFPCONFIG), the address in Dst
(INCRWC, SETRWC) and Dst itself (SFPSTORE). Each is written in one of eight ways: as a store to the instruction buffer with a constant word,
with a field or the whole word only known at run time, or through a pointer that the compiler cannot follow; as sfpi's ttinsn; as
`.ttinsn` in inline assembly; or played from the replay buffer, by sfpi's ttreplay or by a store.
Around them are assignments that need nearly all vector registers, conditions, loops and branches.

What each program means is computed here, statement by statement (class Meaning). GCC cannot be the reference: it gets many of these
wrong (FND-049). It is built all the same, because checks/v3/run.py does so, and its wrong answers are counted for the report.
A program that needs too many vector registers is refused, and counted apart. More than half of them is a failure, because then too
little was tested. Any other refusal and every wrong lane is a failure.
checks/B4/pushed/ has programs that a compiler got wrong once. They run every time.

What a pass proves: for these programs LLVM leaves the right words in Dst and all lanes on, on the simulator.
What it does not prove: that the waits are right. The simulator does not model them (FND-005).
"""
import argparse, collections, glob, json, os, random, re, shutil, subprocess, sys, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE + '/../../tools/trace']

U = np.uint32
LANE = np.arange(32)
# L15 holds twice the number of the lane
LANES = {0x7b000f06: LANE == 0, 0x7b000f02: LANE != 0}      # SFPSETCC L15 == 0 and L15 != 0
ALL_ON = 0x8a00300a                                         # SFPENCC 3, 10
FIX = {0x910000c0 + 16 * i: i for i in range(3)}            # SFPCONFIG 12 to 14, which take the value from L0
STEP = {0x38000000 | 2 * n << 14: n for n in (1, 2)}        # INCRWC: n vectors further in Dst
START = 0x37000004                                          # SETRWC: back to the start of Dst
ZERO = {0x72000000 | 9 << 20 | 4 << 16 | 7 << 13 | 2 * k: k for k in range(32, 40)}  # SFPSTORE L9, which is 0
NAMES = {**dict.fromkeys(LANES, 'lanes'), ALL_ON: 'lanes', **dict.fromkeys(FIX, 'L12 to L14'), **dict.fromkeys(STEP, 'address'),
         START: 'address', **dict.fromkeys(ZERO, 'Dst')}
WAYS = ('store', 'field', 'word', 'pointer', 'ttinsn', 'asm', 'replay', 'replay by store')
REGISTERS = 'more vector values are needed at the same time'
HEAD = 'using namespace sfpi;\n'


class Meaning:
    """Runs a program, a list of statements, on the words of Dst."""

    def __init__(self, dst):
        self.dst = np.concatenate([dst, np.zeros((32, 32), U)])
        self.known = np.zeros((64, 32), bool)
        self.on, self.stack, self.at, self.value, self.fixed, self.l0 = np.ones(32, bool), [], 0, {}, [None] * 3, None

    def assign(self, name, new):
        old = self.value.get(name, np.zeros(32, U))
        self.value[name] = np.where(self.on, new, old).astype(U)

    def push(self, w):
        if w in LANES:
            self.on = self.on & LANES[w]
        elif w == ALL_ON:
            self.on = np.ones(32, bool)
        elif w in FIX:
            self.fixed[FIX[w]], self.l0 = self.l0, None
        elif w in STEP:
            self.at += STEP[w]
        elif w == START:
            self.at = 0
        else:
            self.store(ZERO[w], np.zeros(32, U))

    def store(self, k, v):
        self.dst[k + self.at] = np.where(self.on, v, self.dst[k + self.at])
        self.known[k + self.at] |= self.on

    def run(self, body):
        for s, *x in body:
            v = self.value
            if s == 'set':
                self.assign(x[0], x[1](self))
            elif s == 'fixed':
                self.fixed[x[0]] = U(x[1])
            elif s == 'L0':
                self.l0 = U(x[0])
            elif s == 'push':
                self.push(x[0])
            elif s == 'store':
                self.store(x[0], v[x[1]])
            elif s == 'loop':
                for _ in range(x[0]):
                    self.run(x[1])
            elif s == 'if':
                self.run(x[1] if x[0] else [])
            else:
                self.stack.append(self.on)
                self.on = self.on & (v[x[0]] & U(1) == 0)
                self.run(x[1])
                if x[2] is not None:
                    self.on = self.stack[-1] & ~self.on
                    self.run(x[2])
                self.on = self.stack.pop()


class Program:
    """Draws one program: self.text is C++ and self.body the same for Meaning."""

    def __init__(self, r):
        self.r, self.slots, self.used, self.depth, self.steps, self.names = r, {}, collections.Counter(), 0, 0, []
        self.fixed = r.random() < .4
        lines, self.body = [], []
        self.ways = WAYS
        if self.fixed:
            for i in range(3):
                c = r.randint(1, 1 << 20)
                self.add(lines, self.body, f'vConstIntPrgm{i} = {c};', ('fixed', i, c))
        # A tight program has more values than registers in its own order. Only then does LLVM look for another order.
        self.tight = r.random() < .35
        # A store is the one way that is no instruction of the coprocessor for LLVM, so most tight programs use only stores.
        self.ways = [w for w in WAYS if w not in ('ttinsn', 'asm', 'replay')] if self.tight and r.random() < .8 else WAYS
        for _ in range(2 if self.tight else r.randint(1, 2)):
            self.load(lines, self.body)
        for _ in range(r.randint(5, 7) if self.tight else r.randint(1, 5)):
            self.new(lines, self.body)
        self.block(lines, self.body, r.randint(3, 8))
        self.push(lines, self.body, ALL_ON)
        self.push(lines, self.body, START)
        for i, n in enumerate(r.sample(self.names, len(self.names))):
            self.add(lines, self.body, f'dst_reg[{48 + i}] = {n};', ('store', 48 + i, n))
        # Recording does not execute the instruction.
        record = [f'  __builtin_rvtt_ttreplay({i}, 1, 0, 1); ' + (f'__builtin_rvtt_ttinsn(__instrn_buffer, {w:#x}u, 0, 0, 0);' if i % 2 else
                                                                 f'asm volatile (".ttinsn %0" : : "n" ({w:#x}u));') for w, i in self.slots.items()]
        lines = ['  int on = 1, off = 0, twice = 2; asm ("" : "+r" (on), "+r" (off), "+r" (twice));'] + record + lines
        self.text = HEAD + 'void program() {\n' + '\n'.join(lines) + '\n}\n'

    def add(self, lines, body, text, step):
        lines.append('  ' + '  ' * self.depth + text)
        body.append(step)

    def load(self, lines, body):
        k, n = self.r.randint(0, 23), f'v{len(self.names)}'
        self.names.append(n)
        self.add(lines, body, f'vInt {n} = dst_reg[{k}];', ('set', n, lambda m: m.dst[k + m.at]))

    def value(self):
        """An expression, as text and as a function."""
        a, c, kind = self.r.choice(self.names[:2] if self.tight else self.names), self.r.randint(1, 99), self.r.random()
        if self.fixed and kind < .35:
            i = self.r.randrange(3)
            return f'{a} + vConstIntPrgm{i}', lambda m: m.value[a] + m.fixed[i]
        if kind < .55 and not self.tight:
            b = self.r.choice(self.names)
            return f'{a} + {b}', lambda m: m.value[a] + m.value[b]
        return f'{a} + {c}', lambda m: m.value[a] + U(c)

    def new(self, lines, body):
        text, f = self.value()
        n = f'v{len(self.names)}'
        self.names.append(n)
        self.add(lines, body, f'vInt {n} = {text};', ('set', n, f))

    def push(self, lines, body, w):
        way = self.r.choice(self.ways)
        self.used[f'{NAMES[w]} by {way}'] += 1
        h = f'{w:#x}u'
        if way.startswith('replay'):
            i = self.slots.setdefault(w, len(self.slots))
            text = f'__builtin_rvtt_ttreplay({i}, 1, 0, 0);' if way == 'replay' else f'__instrn_buffer[0] = {0x04000010 | i << 14:#x}u;'
        else:
            text = {'store': f'__instrn_buffer[0] = {h};',
                    'field': f'__instrn_buffer[0] = {h} + (unsigned(off) << 12);',
                    'word': f'{{ unsigned w = {h}; asm ("" : "+r" (w)); __instrn_buffer[0] = w; }}',
                    'pointer': f'{{ auto p = &__instrn_buffer[0]; asm ("" : "+r" (p)); *p = {h}; }}',
                    'ttinsn': f'__builtin_rvtt_ttinsn(__instrn_buffer, {h}, 0, 0, 0);',
                    'asm': f'asm volatile (".ttinsn %0" : : "n" ({h}));'}[way]
        self.add(lines, body, text, ('push', w))

    def block(self, lines, body, n):
        r = self.r
        for _ in range(n):
            kind = r.random()
            if kind < .4:
                text, f = self.value()
                n = r.choice(self.names[2:] if self.tight else self.names)
                self.add(lines, body, f'{n} = {text};', ('set', n, f))
            elif kind < .75:
                what = r.random()
                if what < .3:
                    self.push(lines, body, r.choice(list(LANES)))
                elif what < .55:
                    self.push(lines, body, ALL_ON)
                elif what < .7 and self.fixed:
                    # Lanes that are off would keep the old value of L12 to L14.
                    self.push(lines, body, ALL_ON)
                    # L0 has the value until the next vector instruction that the compiler chooses (spec/interfaces.md), so nothing may
                    # stand in between.
                    c = r.randint(1, 1 << 20)
                    self.add(lines, body, f'l_reg[LRegs::LReg0] = vInt({c});', ('L0', c))
                    self.push(lines, body, r.choice(list(FIX)))
                elif what < .85 and self.steps < 3 and not self.depth:
                    self.steps += 1
                    self.push(lines, body, r.choice(list(STEP)))
                else:
                    self.push(lines, body, r.choice(list(ZERO)))
            elif kind < (.97 if self.tight else .87) or self.depth > 1:
                k, n = r.randint(32, 41), r.choice(self.names)
                self.add(lines, body, f'dst_reg[{k}] = {n};', ('store', k, n))
            else:
                self.nest(lines, body)

    def nest(self, lines, body):
        r, kind, one, two = self.r, self.r.random(), [], None
        size = r.randint(1, 4)
        if kind < .3:
            step, text = ('loop', 2, one), 'for (int i = 0; i < twice; i++) {'
        elif kind < .5:
            c = r.random() < .7
            step, text = ('if', c, one), f'if ({"on" if c else "off"}) {{'
        else:
            n = r.choice(self.names)
            two = [] if r.random() < .4 else None
            step, text = ('v_if', n, one, two), f'v_if (({n} & 1) == 0) {{'
        self.add(lines, body, text, step)
        self.depth += 1
        self.block(lines, one, size)
        if two is not None:
            lines.append('  ' * self.depth + '} v_else {')
            self.block(lines, two, size)
        self.depth -= 1
        lines.append('  ' + '  ' * self.depth + ('} v_endif;' if step[0] == 'v_if' else '}'))


def draw(name):
    return Program(random.Random(f'pushed {name}'))


def expected(program):
    """For checks/v3/run.py --expect: {vector: words}. A vector that the program has not written in all lanes is left out."""
    def f(x):
        m = Meaning(x.astype(U))
        with np.errstate(over='ignore'):
            m.run(program.body)
        assert m.on.all() and not m.stack
        return {k: m.dst[k] for k in range(64) if m.known[k].all()}
    return f


def fixed_cases():
    """pushed/<name>.cc says what it means itself, one line per vector of Dst: // dst_reg[k]: lane 0, other lanes."""
    found = {}
    for f in sorted(os.listdir(HERE + '/pushed')):
        text = open(f'{HERE}/pushed/{f}').read()
        want = re.findall(r'^// dst_reg\[(\d+)\]: (.*), (.*)$', text, re.M)
        assert want, f'{f} does not say what it means'

        def g(x, want=want):
            see = {'x': x[0].astype(U), 'y': x[1].astype(U)}
            with np.errstate(over='ignore'):
                return {int(k): np.where(LANE == 0, *(see[t.split(' + ')[0]] + U(int(t.split(' + ')[1])) for t in (a, b))) for k, a, b in want}
        found['fixed_' + f[:-3]] = text, g
    return found


def main():
    import evidence
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--count', type=int, default=1000)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--cc', default=os.environ.get('LLVM_BUILD', '') + '/bin/clang++')
    ap.add_argument('--keep', help='new folder for the programs, the inputs and the results')
    a = ap.parse_args()
    evidence.start('b4.pushed', target='simulator')
    work = a.keep or tempfile.mkdtemp(prefix='pushed-')
    os.makedirs(work + '/cc')
    os.makedirs(work + '/out')
    used, names = collections.Counter(), [f'p_{a.seed}_{i}' for i in range(a.count)]
    for n in names:
        p = draw(n)
        used += p.used
        open(f'{work}/cc/{n}.cc', 'w').write(p.text)
    for n, (text, _) in fixed_cases().items():
        names.append(n)
        open(f'{work}/cc/{n}.cc', 'w').write(text)
    open(work + '/expect.py', 'w').write(
        f'import sys\nsys.path.insert(0, {HERE!r})\nimport pushed\n'
        f'EXPECT = {{n: pushed.expected(pushed.draw(n)) for n in {[n for n in names if n[0] == "p"]!r}}}\n'
        'EXPECT |= {n: g for n, (_, g) in pushed.fixed_cases().items()}\n')
    r = subprocess.run([sys.executable, f'{HERE}/../v3/run.py', work + '/cc', '--cc', a.cc, '--seed', str(a.seed), '--expect', work + '/expect.py'],
                       env={k: v for k, v in os.environ.items() if k != 'EVIDENCE'} | {'OUT': work + '/out'}, capture_output=True, text=True)
    if not re.search(r'^V3: \d+ of \d+ programs agree', r.stdout, re.M):
        sys.exit(f'checks/v3/run.py did not finish:\n{r.stdout[-2000:]}\n{r.stderr[-3000:]}')
    # Its own record says which compiler the binaries name.
    records = glob.glob(work + '/out/evidence/v3*.json')
    built = json.load(open(records[0]))['compilers']['test']['named_in_binaries'] if records else {}
    # It prints only some of its failures. All of them are in this file.
    where = re.search(r'results of the failures are in (.*)', r.stdout)
    failures, registers, gcc_wrong, gcc_not, unjudged = [], [], set(), set(), []
    for line in open(where[1] + '/failures.txt') if where else []:
        name, text = line.strip().split(': ', 1)
        if ' (seed ' in name:
            continue  # The two compilers differ. Another line says which of them is wrong.
        if both := re.match(r'GCC: (.*); under test: (.*)', text):
            if REGISTERS in both[2]:
                registers.append(name)
                if both[1] != 'ok':
                    gcc_not.add(name)
            elif both[2] != 'ok':
                failures.append(f'{name}: {both[2]}')
            else:
                unjudged.append(name)
        elif text.startswith('GCC: '):
            gcc_wrong.add(name)
        else:
            failures.append(f'{name}: {text}')
    good = len(names) - len({f.split(':')[0] for f in failures}) - len(registers) - len(unjudged)
    # A refused program that GCC gets right is a failure. If GCC has no right result either, it is counted apart.
    neither = [x for x in registers if x in gcc_wrong | gcc_not]
    registers = [x for x in registers if x not in neither]
    failures += [f'{x}: under test refuses: {REGISTERS}' for x in registers]
    if len(registers) + len(neither) + len(unjudged) > len(names) / 2:
        failures.append(f'only {good} of {len(names)} programs were tested')
    for f in failures[:20]:
        print('FAIL', f[:400])
    if len(failures) > 20:
        print(f'and {len(failures) - 20} more failures')
    print('pushed:', ', '.join(f'{k} {v}' for k, v in sorted(used.items())))
    if failures:
        print(f'programs and results: {where[1]}' if a.keep and where else 'run again with --keep <folder> for the programs and results')
    print(f'pushed instructions {"FAIL" if failures else "PASS"}: {good} of {len(names)} programs are right in every lane, {len(registers)} refused '
          f'for registers, {len(neither)} more that GCC gets wrong too, {len(unjudged)} not run because GCC refuses them, {len(failures)} failures, seed {a.seed}. GCC gets {len(gcc_wrong)} wrong')
    evidence.write('b4.pushed', target='simulator', seed=a.seed, failures=failures, compilers={'test': (a.cc, built)},
                   counts={'programs': len(names), 'passed': good, 'refused for registers': len(registers), 'refused for registers, GCC not right either': len(neither), 'refused by GCC': len(unjudged),
                           'wrong with GCC': len(gcc_wrong)}, ids=['MSK-001', 'MSK-002', 'MSK-062'])
    if not a.keep:
        shutil.rmtree(work, ignore_errors=True)
    return bool(failures)


if __name__ == '__main__':
    sys.exit(main())
