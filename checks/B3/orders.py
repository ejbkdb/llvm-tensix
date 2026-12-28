#!/usr/bin/env python3
"""orders.py <compiler> [seed]: values go from fixed registers into a group, out of it and from group to group, in every order.

The members of a group are in L0 to L3 or L0 to L7. A program can read those registers itself (sfpreadlreg) and use the values in another
order than they are in. Then values have to change places. That takes a free register, but no more than one.

Eight members (SFPTRANSP): each program is written twice and run on the simulator. The compiler under test gets the builtins. The reference
has only raw instructions: it keeps every value in the destination register and loads what an instruction needs straight into its place. No
compiler chooses a register there, so the reference is right also where GCC refuses the program.

Four members (SFPSHFT2, modes 0 to 2): the simulator does not have these modes. So the generated instructions are followed one by one, with
names for values: SFPSHFT2.md says that L0 to L2 get what was in L1 to L3, and L3 gets zero (mode 0) or something made from the old L0 (mode
1) or from any register (mode 2).
At the end every register must hold the value that the program wrote there.

Both parts can have GCC as the compiler, which shows that the expected values are no invention: it refuses many of the programs, and those
that it builds must pass. The count of what is refused is printed.

What a pass proves: for these programs every member of a group is the right value; for eight members with real inputs in all 32 lanes.
What it does not prove: what the hardware does in modes 0 to 2 of SFPSHFT2.
Spec: ADR-007, BLT-sfpreadlreg, BLT-sfpwritelreg
"""
import collections, itertools, os, random, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
P4 = list(itertools.permutations(range(4)))
NAMES = ('sfpshft2_copy4', 'sfpshft2_subvec_copy4', 'sfpshft2_subvec_shfl1_copy4')
FREE = 40  # first of the vectors of the destination register that hold the values of the reference


class Program:
    """Values are numbered. The forms for the compiler, for the reference and as names grow together."""
    def __init__(self, live):
        self.load = [f'TTI_SFPLOAD({r}, 4, 7, {2 * r});' for r in range(live)]
        self.test, self.raw, self.names, self.want = [], [], [], {}
        self.x = [self.value(f'L{r}') for r in range(live)]
        for r, v in enumerate(self.x):
            self.test.append(f'v{v} = __builtin_rvtt_sfpreadlreg({r});')
            self.raw += [f'TTI_SFPLOAD(0, 4, 7, {2 * r});', self.keep(0, v)]

    def value(self, name=None):
        self.names.append(name)
        return len(self.names) - 1

    def keep(self, reg, v):
        return f'TTI_SFPSTORE({reg}, 4, 7, {2 * (FREE + v)});'

    def group(self, name, args, *mode):
        size = 4 if mode else 8
        out = [self.value() for _ in range(size)]
        self.test.append(f'{{ auto g = __builtin_rvtt_{name}({", ".join([f"v{v}" for v in args] + [str(m) for m in mode])}); ' +
                         ' '.join(f'v{v} = __builtin_rvtt_sfpselect{size}(g, {i});' for i, v in enumerate(out)) + ' }')
        return out

    def copy4(self, args, mode):
        out = self.group(NAMES[mode], args[:3] if mode == 0 else args, mode)
        for v, a in zip(out, args):
            self.names[v] = self.names[a]
        self.names[out[3]] = moved(mode, self.names[args[3]])
        return out

    def transp(self, args):
        out = self.group('sfptransp', args)
        self.raw += [f'TTI_SFPLOAD({i}, 4, 7, {2 * (FREE + v)});' for i, v in enumerate(args)] + ['TTI_SFPTRANSP(0, 0, 0, 0);']
        self.raw += [self.keep(i, v) for i, v in enumerate(out)]
        return out

    def write(self, v, reg):
        self.want[reg] = self.names[v]
        self.test.append(f'__builtin_rvtt_sfpwritelreg(v{v}, {reg}); STORE({reg})')
        self.raw += [f'TTI_SFPLOAD(0, 4, 7, {2 * (FREE + v)});', f'TTI_SFPSTORE(0, 4, 7, {2 * (32 + reg)});']

    def body(self):
        return [f'__xtt_vector {", ".join(f"v{v}" for v in range(len(self.names)))};'] + self.test

    def followed(self):
        return '#define STORE(r)\n' + block('f', self.body())

    def run(self):
        assert FREE + len(self.names) <= 64
        clear = [f'TTI_SFPSTORE(9, 4, 7, {2 * (FREE + v)});' for v in range(len(self.names))]
        return ('// Covers: BLT-sfpreadlreg, BLT-sfpwritelreg, BLT-sfptransp\n#define STORE(r) TTI_SFPSTORE(r, 4, 7, 2 * (32 + r));\n#ifdef BUILTINS\n' +
                block('program', self.load + self.body() + clear) + '#else\n' + block('program', self.raw + clear) + '#endif\n')


def block(name, lines):
    return f'void {name}() {{\n' + ''.join(f'  {l}\n' for l in lines) + '}\n'


def moved(mode, name):
    return 'zero' if mode == 0 else f'{("chained", "rotated")[mode - 1]}({name})'


def text(p):
    return ''.join(map(str, p))


def four():
    for name, q in groups_of_four():
        for r in range(4, len(q.x)):
            q.write(q.x[r], r)
        yield name, q


def groups_of_four():
    for mode in range(3):
        for more in range(4):       # values that only live through it: 4 to 7 registers in use
            for p in P4:
                q = Program(4 + more)
                for i, v in enumerate(q.copy4([q.x[i] for i in p], mode)):
                    q.write(v, i)
                yield f'in_{mode}_{more}_{text(p)}', q
                q = Program(4 + more)
                for i, v in enumerate(q.copy4([q.x[i] for i in (1, 2, 3, 0)], mode)):
                    q.write(v, p[i])
                yield f'out_{mode}_{more}_{text(p)}', q
                q = Program(4 + more)
                g = q.copy4([q.x[i] for i in (1, 2, 3, 0)], mode)
                for i, v in enumerate(q.copy4([g[i] for i in p], mode)):
                    q.write(v, i)
                yield f'chain_{mode}_{more}_{text(p)}', q


def eight(seed):
    """The group has all registers. One of the values is two members, or one result is not used, so that a register is free."""
    rng = random.Random(seed)
    perms = [p + (4, 5, 6, 7) for p in P4] + [(0, 1, 2, 3) + tuple(4 + i for i in p) for p in P4[1:]]
    perms += [tuple(rng.sample(range(8), 8)) for _ in range(40)]
    for p in dict.fromkeys(perms):
        twice = rng.randrange(7)
        q = Program(7)
        for i, v in enumerate(q.transp([q.x[i if i < 7 else twice] for i in p])):
            q.write(v, i)
        yield f'transp_in_{text(p)}_{twice}', q
        q = Program(8)
        g = q.transp(q.x)
        for r in range(7):
            q.write(g[p[r]], r)
        yield f'transp_out_{text(p)}', q


def follow(assembly):
    """What is in L0 to L7 at the end."""
    reg = [f'L{r}' for r in range(8)]
    for line in assembly.lower().splitlines():
        w = line.split('#')[0].replace(',', ' ').split()
        if not w or not w[0].startswith('sfp') or w[0] == 'sfpnop':
            continue
        if w[0] == 'sfpmov' and w[3] == '2':
            reg[int(w[1][1])] = reg[int(w[2][1])]
        elif w[0] == 'sfpshft2' and w[1] == 'l0' and w[3] == '0' and (w[4] == '2' or w[2] == 'l0' and w[4] in '01'):
            reg[:4] = reg[1:4] + [moved(int(w[4]), reg[int(w[2][1])])]       # mode 2 has a field for this operand
        else:
            return f'unknown instruction: {line.strip()}'
    return reg


def wrong(q, assembly):
    reg = follow(assembly)
    if isinstance(reg, str):
        return reg
    return ', '.join(f'L{r} is {reg[r]}, not {w}' for r, w in q.want.items() if reg[r] != w)


def main():
    cc, seed = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1
    clang = 'clang' in subprocess.run([cc, '--version'], capture_output=True, text=True).stdout
    bad, refused, planted = [], 0, None
    with tempfile.TemporaryDirectory(prefix='orders-') as d:
        def build(x):
            with open(f'{d}/{x[0]}.cc', 'w') as f:
                f.write(x[1].followed())
            return subprocess.run([cc, *(['--target=riscv32-unknown-elf'] if clang else []), '-mcpu=tt-bh-tensix', '-O2', '-S', '-o', '-', f'{d}/{x[0]}.cc'],
                                  capture_output=True, text=True)
        programs = list(four())
        with ThreadPoolExecutor(int(os.environ.get('JOBS', 16))) as ex:
            for (name, q), r in zip(programs, ex.map(build, programs)):
                if r.returncode:
                    if clang or 'too few lregs' not in r.stderr:
                        bad.append(f'{name}: does not build: {r.stderr[:200]}')
                    refused += 1
                    continue
                if why := wrong(q, r.stdout):
                    bad.append(f'{name}: {why}')
                if planted is None and 'sfpmov' in r.stdout.lower():
                    lines = r.stdout.splitlines()
                    lines.pop(next(i for i, l in enumerate(lines) if 'sfpmov' in l.lower()))
                    planted = bool(wrong(q, '\n'.join(lines)))
    for x in bad[:15]:
        print('FAIL', x)
    print(f'four members: {len(programs)} programs, {refused} refused, {len(bad)} failures')
    if not planted:
        print('FAIL a missing SFPMOV is not noticed')
    sys.stdout.flush()
    with tempfile.TemporaryDirectory(prefix='orders-') as d:
        for name, q in eight(seed):
            with open(f'{d}/{name}.cc', 'w') as f:
                f.write(q.run())
        r = subprocess.run([f'{HERE}/../v3/run.py', d, '--cc', cc, '--seed', str(seed), '--test-args=-DBUILTINS'], capture_output=not clang, text=True)
    if clang:
        eights = r.returncode == 0
    else:      # GCC refuses many of them. No other failure may be there.
        n = collections.Counter('refused' if 'too few lregs' in l else 'other' for l in r.stdout.splitlines() if l.startswith('FAIL'))
        print(r.stdout[-700:])
        eights = n['other'] == 0
    ok = not bad and planted and eights
    print(f'orders {"PASS" if ok else "FAIL"}, seed {seed}')
    return not ok


if __name__ == '__main__':
    sys.exit(main())
