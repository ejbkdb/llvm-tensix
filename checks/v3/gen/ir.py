"""Prints a program of the generator as LLVM IR, for check V3 and the mask model with an LLVM compiler.

Four styles, named like the profiles they are made for. The caller says which: the shrinker's programs have other names.
  profile ir    ordinary vector arithmetic (fmul, add, shl, sitofp, ...) as Mojo and other front ends write it. Only loads and stores are
                intrinsics. fadd, fsub and fmul carry `contract`: LLVM may then form a multiply-add, which MRG-017 needs (ADR-014).
  profile mask  every operation is an intrinsic, one for each of GCC's builtins, in the order SFPI's headers call them: v_if is
                sfppushc, sfpxpred, the comparisons and sfpxcond (MSK-010 to MSK-014), and an assignment is sfpassign_lv (MSK-040). So it
                tests condition lowering without a C++ front end. It has no multiply or add of floats, so nothing here says `contract`.
  profile ircond  both: conditions and assignments as in mask, constants and arithmetic as in ir, floats included. A plain operation has no mask. It
                gives a value in every lane, and sfpassign_lv takes the lanes that are on.
  profile irpush  as ircond, with stores to __instrn_buffer in between that push SFPSETCC or SFPENCC. No intrinsic says that the lanes change.
Control flow is written as blocks with phi nodes and never uses memory, because vectors cannot live there.
Names, types and operands of the intrinsics come from the table of checks/K1/gen.py, which also writes LLVM's own definitions
(spec/interfaces.md, sections 2, 4 and 10). Only call() uses it.
test_ir.py runs printed programs on the host to prove that they mean what lang.py says.
Leaves out: sign-magnitude values, v_if tests such as isnan, and operations that LLVM IR has no instruction for; those programs come from C++.
"""
import importlib.util, os, shlex, subprocess
import lang
from lang import OPS

_spec = importlib.util.spec_from_file_location('k1_gen', os.path.dirname(os.path.abspath(__file__)) + '/../../K1/gen.py')  # not our own gen.py
K1 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(K1)
TABLE = K1.builtins()
NAME = K1.llvm_name('')    # what all names start with
TYPES = {'v32i32': '<32 x i32>', 'v32f32': '<32 x float>'}
VECTOR = TYPES['v32i32']   # the vector type of all intrinsics but multiply and add
LLVM = {'F': '<32 x float>', 'I': '<32 x i32>', 'U': '<32 x i32>', 'S': '<32 x i32>'}
SPLAT = '<32 x i32> splat (i32 {})'
MODE = {'Default': 0, 'F32': 3, 'I32': 4, 'U32': 4, 'SM32': 4}  # SM32: a vSMag, stored as it is
RELATION = {'lt': 0, 'ge': 1, 'eq': 2, 'ne': 3, 'gt': 4, 'le': 5}   # SFPXCMP_MOD1_CC in sfpi_constants.h
TYPE = {'U': 0, 'I': 1, 'S': 2, 'F': 3}                             # SFPXCMP_MOD1_TYPE, from bit 4
IF, ELSE, PUSH, DEPTH = 1, 2, 4, 4                                  # SFPXPRED_MOD1
STYLES = ('ir', 'mask', 'ircond', 'irpush')
PLAIN = {'fadd': 'fadd contract', 'fsub': 'fsub contract', 'fmul': 'fmul contract', 'add': 'add', 'sub': 'sub', 'and': 'and', 'or': 'or',
         'xor': 'xor', 'shl': 'shl', 'ashr': 'ashr', 'lshr': 'lshr'}


def assigned(body):
    out = set()
    for q in body:
        if q[0] == 'set':
            out.add(q[1])
        elif q[0] in ('swap', 'transp'):
            out |= set(q[1] if q[0] == 'transp' else q[1:])
        for b in lang.bodies(q):
            out |= assigned(b)
    return out


class Printer:
    def __init__(self, style):
        self.masked = style != 'ir'    # assignments keep the lanes that are off
        self.calls = style == 'mask'   # arithmetic and constants are intrinsics
        self.out, self.n, self.vars, self.declared, self.block = [], 0, {}, {}, 'entry'

    def new(self, prefix='x'):
        self.n += 1
        return f'%{prefix}{self.n}'

    def emit(self, text):
        x = self.new()
        self.out.append(f'  {x} = {text}')
        return x

    def label(self, name):
        self.block = name
        self.out.append(f'{name}:')

    def call(self, builtin, *args):
        """Calls the intrinsic of a builtin. args: 'type value' strings, the builtin's operands without sum and id. A builtin and its _lv twin are
        one intrinsic, so the one without _lv gets poison as old value. If the mode does not touch the mask, the name has no .cc."""
        b = TABLE.get(builtin) or TABLE[builtin.removesuffix('_lv')]
        old, args = b.arg('old'), list(args)
        if old is not None and not builtin.endswith('_lv'):
            args.insert(old, f'{VECTOR} poison')
        types = [TYPES.get(t, t) for a in b.args for t in K1.ir_type(b, a['type'])]
        ret = [TYPES.get(t, t) for t in K1.ir_type(b, b.returns)]
        ret = f'{{ {", ".join(ret)} }}' if len(ret) > 1 else ''.join(ret) or 'void'
        if len(args) != len(types) or not all(a.startswith(t + ' ') for a, t in zip(args, types)):
            raise lang.Bad(f'{builtin} takes {types}, not {args}')
        kinds = K1.variants(b)  # one, or two whose modes differ
        suffix = kinds[0][0] if len(kinds) == 1 else next(s for s, _, modes in kinds if int(args[b.arg('mode')].split()[1]) in modes)
        name = K1.llvm_name(b.name + suffix)
        self.declared[name] = f'declare {ret} @{name}({", ".join(types)})'
        text = f'call {ret} @{name}({", ".join(args)})'
        if ret == 'void':
            self.out.append('  ' + text)
        else:
            return self.emit(text)

    def cast(self, x, a, b):
        """Value x of LLVM type a as type b."""
        return x if a == b else self.emit(f'bitcast {a} {x} to {b}')

    def const(self, t, w):
        w = w - (1 << 32) if w >> 31 else w
        if self.calls:
            if -32768 <= w < 65536:
                return self.call('sfploadi', 'ptr null', f'i32 {w & 0xffff}', f'i32 {2 if w >= 0 else 4}')
            low = self.call('sfploadi', 'ptr null', f'i32 {w & 0xffff}', 'i32 2')
            return self.call('sfploadi_lv', 'ptr null', f'{VECTOR} {low}', f'i32 {w >> 16 & 0xffff}', 'i32 8')
        return f'splat (i32 {w})' if t != 'F' else f'bitcast ({SPLAT.format(w)} to <32 x float>)'

    def var(self, name):
        if name not in self.vars:
            raise lang.Bad(f'{name} is not in scope')  # also in a branch that never runs, where lang.py does not look
        return self.vars[name]

    def expr(self, e):
        """The value, in LLVM[type of e]."""
        k = e[0]
        if k == 'v':
            return self.var(e[1])[1]
        if k == 'c':
            return self.const(e[1], e[2])
        if k == 'pr':
            return self.call('sfpreadlreg', f'i32 {12 + e[1]}')  # as SFPI reads it
        if k == 'ld':
            x = self.call('sfpload', 'ptr null', f'i32 {2 * e[3]}', f'i32 {MODE[e[2]]}', 'i32 7')
            return self.cast(x, VECTOR, LLVM[e[1]])
        name, i, args = e[1], e[2], [self.expr(a) for a in e[3:]]
        op = OPS[name]
        ty, ret = LLVM[op.args[0]], LLVM[op.ret]
        if op.ir == 'lut':
            return self.cast(self.lookup(name, i, self.cast(args[0], ty, VECTOR)), VECTOR, ret)
        if op.group == 'as':
            return self.cast(args[0], ty, ret)
        return self.intrinsic(name, i, [f'{VECTOR} {a}' for a in args]) if self.calls else self.plain(op, i, ty, ret, args)

    def lookup(self, name, k, x):
        pairs = {'lut8': lambda: [k[j] << 8 | k[j + 1] for j in (0, 2, 4)], 'lut6': lambda: [k[j + 1] << 16 | k[j] for j in range(0, 12, 2)], 'lut32': lambda: k}[name]()
        table = [f'{VECTOR} {self.const("U", w)}' for w in pairs]
        return self.call('sfplut' if name == 'lut8' else 'sfplutfp32_6r', *table, f'{VECTOR} {x}', f'i32 {6 if name == "lut6" else 4}')

    def group(self, builtin, names, *more):
        """Replaces the variables by the results of an intrinsic that takes them all. Lanes that are off keep their value."""
        types = [LLVM[self.var(n)[0]] for n in names]
        old = [self.cast(self.var(n)[1], t, VECTOR) for n, t in zip(names, types)]
        r = self.call(builtin, *[f'{VECTOR} {x}' for x in old], *more)
        whole = f'{{ {", ".join([VECTOR] * len(names))} }}'
        for i, n in enumerate(names):
            self.put(n, self.cast(self.emit(f'extractvalue {whole} {r}, {i}'), VECTOR, types[i]))

    def put(self, name, x):
        t, old = self.var(name)
        if self.masked:
            old, x = (self.cast(y, LLVM[t], VECTOR) for y in (old, x))
            x = self.cast(self.call('sfpassign_lv', f'{VECTOR} {old}', f'{VECTOR} {x}'), VECTOR, LLVM[t])
        self.vars[name] = t, x

    def plain(self, op, i, ty, ret, a):
        if op.ir in PLAIN:
            return self.emit(f'{PLAIN[op.ir]} {ty} {a[0]}, ' + (a[1] if len(a) > 1 else f'splat (i32 {i})'))
        if op.ir == 'fneg':
            return self.emit(f'fneg {ty} {a[0]}')
        if op.ir == 'neg':
            return self.emit(f'sub {ty} zeroinitializer, {a[0]}')
        if op.ir == 'not':
            return self.emit(f'xor {ty} {a[0]}, splat (i32 -1)')
        if op.ir == 'sitofp':
            return self.emit(f'sitofp {ty} {a[0]} to {ret}')
        self.declared[op.ir] = f'declare {ret} @llvm.{op.ir}.v32i32({ty}, i1)'  # ctlz and abs, both defined for all values
        return self.emit(f'call {ret} @llvm.{op.ir}.v32i32({ty} {a[0]}, i1 false)')

    def intrinsic(self, name, i, a):
        two = {'iadd': ('sfpiadd_v', a[0], a[-1], 'i32 4'), 'isub': ('sfpiadd_v', a[-1], a[0], 'i32 6'), 'iand': ('sfpand', *a),
               'ior': ('sfpor', *a), 'ixor': ('sfpxor', *a), 'inot': ('sfpnot', *a), 'iabs': ('sfpabs', *a, 'i32 0'),
               'ilz': ('sfplz', *a, 'i32 0'), 'ishft': ('sfpshft_v', *a, 'i32 2')}
        if name == 'ineg':
            return self.call('sfpiadd_v', a[0], f'{VECTOR} {self.call("sfpreadlreg", "i32 9")}', 'i32 6')
        if name in ('ishl', 'ishr'):
            return self.call('sfpshft_i', 'ptr null', a[0], f'i32 {i if name == "ishl" else -i}', 'i32 2')
        return self.call(two[name][0], *two[name][1:])

    def cond(self, c):
        k = c[0]
        if k == 'cmp':
            a, b = (self.cast(self.expr(e), LLVM[c[2]], VECTOR) for e in c[3:5])
            return self.call('sfpxcmp', f'{VECTOR} {a}', f'{VECTOR} {b}', f'i32 {RELATION[c[1]] | TYPE[c[2]] << 4}')
        if k == 'any':
            t = lang.type_of(c[1], self.types)
            return self.cond(['cmp', 'ne', t, c[1], ['c', t, 0]])
        a = self.cond(c[1])
        b = a if k == 'not' else self.cond(c[2])
        return self.call('sfpxlogic', f'i32 {("and", "or", "not").index(k)}', f'i32 {a}', f'i32 {b}')

    def pred(self, s, mode, c=None):
        """CC::pred and CC::cond of sfpi_funcs.h. s: [depth, token]."""
        if mode & ELSE:
            self.call('sfpcompc')
        if mode & PUSH:
            s[0] += 1
            self.call('sfppushc', 'i32 0')
        s[1] = self.call('sfpxpred', f'i32 {mode | s[0] << DEPTH}', f'i32 {s[1]}')
        if c:
            s[1] = self.call('sfpxcond', 'i32 0', f'i32 {s[1]}', f'i32 {self.cond(c)}')
        if not mode:
            for _ in range(s[0]):
                self.call('sfppopc', 'i32 0')

    def scope(self, body, s=None):
        names = set(self.vars)
        self.body(body, s)
        self.vars = {n: v for n, v in self.vars.items() if n in names}

    def hidden(self, n):
        return self.emit(f'call i32 asm "", "=r,0"(i32 {n})')

    def body(self, body, s=None):
        for q in body:
            k = q[0]
            if k == 'decl':
                self.vars[q[1]] = q[2], self.expr(q[3]) if q[3] else 'poison'
            elif k == 'set':
                self.put(q[1], self.expr(q[2]))
            elif k == 'swap':
                self.group('sfpswap', q[1:], 'i32 0')
            elif k == 'transp':
                self.group('sfptransp', q[1])
            elif k == 'push':
                w = lang.PUSHED[q[1]][0]
                self.declared['push'] = '@__instrn_buffer = external global [0 x i32]'
                if q[2] == 'ttinsn':
                    self.call('ttinsn', 'ptr @__instrn_buffer', f'i32 {w}', 'i32 0', 'i32 0', 'i32 0')
                else:
                    self.out.append(f'  store volatile i32 {self.hidden(w) if q[2] == "word" else w}, ptr @__instrn_buffer')
            elif k == 'prgm':
                self.call('sfpwriteconfig_v', f'{VECTOR} {self.expr(q[2])}', 'i32 0', f'i32 {12 + q[1]}')
            elif k == 'st':
                x = self.cast(self.expr(q[3]), LLVM[lang.type_of(q[3], self.types)], VECTOR)
                self.call('sfpstore', 'ptr null', f'{VECTOR} {x}', f'i32 {2 * q[2]}', f'i32 {MODE[q[1]]}', 'i32 7')
            elif k == 'if':
                s2 = [0, '0']
                for i, (c, b) in enumerate(q[1]):
                    self.pred(s2, IF | PUSH | (ELSE if i else 0), c)
                    self.scope(b, s2)
                if q[2] is not None:
                    self.pred(s2, ELSE)
                    self.scope(q[2], s2)
                self.pred(s2, 0)
            elif k == 'block':
                s2 = [0, '0']
                self.pred(s2, PUSH)
                self.scope(q[1], s2)
                self.pred(s2, 0)
            elif k == 'narrow':
                if s is None:
                    raise lang.Bad('a v_and in a C++ if or loop has no LLVM IR here: its token would need a phi. The generator makes none')
                self.pred(s, IF, q[1])
            elif k == 'for':
                self.loop(q)
            elif k == 'when':
                self.branch(q)
            else:
                raise lang.Bad(f'{k} has no LLVM IR here')

    def loop(self, q):
        self.n += 1
        n, times, before = self.n, self.hidden(q[2]) if q[3] else q[2], self.block
        changed = sorted(assigned(q[4]) & set(self.vars))
        self.out += [f'  br label %head{n}']
        self.label(f'head{n}')
        phis = [len(self.out)]
        start = dict(self.vars)
        self.out.append('')
        for v in changed:
            phis.append(len(self.out))
            self.out.append('')
            self.vars[v] = start[v][0], f'%{v}.{n}'
        self.out += [f'  %go{n} = icmp slt i32 %i{n}, {times}', f'  br i1 %go{n}, label %body{n}, label %end{n}']
        head = dict(self.vars)
        self.label(f'body{n}')
        self.scope(q[4])
        self.out += [f'  %j{n} = add i32 %i{n}, 1', f'  br label %head{n}']
        self.out[phis[0]] = f'  %i{n} = phi i32 [ 0, %{before} ], [ %j{n}, %{self.block} ]'
        for at, v in zip(phis[1:], changed):
            self.out[at] = f'  %{v}.{n} = phi {LLVM[start[v][0]]} [ {start[v][1]}, %{before} ], [ {self.vars[v][1]}, %{self.block} ]'
        self.vars = head
        self.label(f'end{n}')

    def branch(self, q):
        self.n += 1
        n = self.n
        value = f'%again{int(q[1])}' if len(q) > 4 else self.hidden(int(q[1]))
        self.out += [f'  %t{n} = icmp ne i32 {value}, 0', f'  br i1 %t{n}, label %then{n}, label %else{n}']
        start, ends = dict(self.vars), []
        for part, name in ((q[2], 'then'), (q[3], 'else')):
            self.vars = dict(start)
            self.label(f'{name}{n}')
            self.scope(part)
            ends.append((self.vars, self.block))
            self.out.append(f'  br label %join{n}')
        self.label(f'join{n}')
        (a, x), (b, y) = ends
        for v in sorted((assigned(q[2]) | assigned(q[3])) & set(start)):
            a[v] = a[v][0], self.emit(f'phi {LLVM[a[v][0]]} [ {a[v][1]}, %{x} ], [ {b[v][1]}, %{y} ]')
        self.vars = a


def compiler_name(cc):
    """What a compiler calls itself. It puts this into objects from C++, but not into those from LLVM IR."""
    return subprocess.run([*shlex.split(cc), '--version'], capture_output=True, text=True, check=True).stdout.splitlines()[0]


def module(body, title, style, compiler=''):
    """style: one of STYLES, see the top. compiler: compiler_name() of the one that will build it, so that the object says who made it."""
    p = Printer(style)
    p.types = lang.types_of(body)
    p.body(body)
    p.out[:0] = [f'  %again{k} = call i32 asm "", "=r,0"(i32 {k})' for k in (0, 1) if any(f'%again{k},' in x for x in p.out)]
    return '\n'.join([f'; {title}, written by checks/v3/gen/ir.py', *sorted(p.declared.values()), '', 'define void @program() {', 'entry:', *p.out,
                      '  ret void', '}', '', *([f'!llvm.ident = !{{!0}}', f'!0 = !{{!"{compiler}"}}', ''] if compiler else [])])
