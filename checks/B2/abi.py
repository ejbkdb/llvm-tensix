#!/usr/bin/env python3
"""Types, object layout, sections and calls of LLVM for Blackhole are those of SFPI's GCC.

  abi.py --cc <clang++> [--count N] [--seed N]

Kernels built by LLVM use headers, firmware and libraries made for GCC, so both must agree on all of these:
- macros: sizes, limits and underlying types of the basic types, as each compiler states them itself
- layout: random structs, unions and bit-fields. Each compiler reports size, alignment and offsets, and lays out an initialised
  object. Numbers and bytes must be equal.
- sections: where variables of each size and kind go. The linker scripts of tt-metal place them by section name.
- calls: random functions with arguments of all these types, some with variable arguments. The caller of one compiler is linked
  with the callee of the other, for all four pairs. An interpreter for the RISC-V instructions runs the program, and the callee
  and the caller compare every value they get.

Calls are tested for both ABIs in use: ilp32 (tt-metal) and ilp32f (tt-lab).
Differences that are known and do no harm are in KNOWN, with the reason. They are counted and printed. Any other one is a failure.

What it does not prove: C++ exceptions, thread-local variables, vector types. Kernels use none of them across a call.
"""
import argparse, os, random, re, struct, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rv32 import elf, run
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--cc', required=True)
ap.add_argument('--count', type=int, default=200)
ap.add_argument('--seed', type=int, default=1)
a = ap.parse_args()
rnd = random.Random(a.seed)
SFPI = '/ref/models/ttlab/sfpi/compiler'
GXX, BIN = f'{SFPI}/bin/riscv-tt-elf-g++', os.path.dirname(a.cc)
V = subprocess.run([GXX, '-dumpfullversion'], capture_output=True, text=True).stdout.strip()
CC = {'gcc': [GXX], 'llvm': [a.cc, '--target=riscv32-unknown-elf', f'--gcc-install-dir={SFPI}/lib/gcc/riscv-tt-elf/{V}', f'--sysroot={SFPI}/riscv-tt-elf']}
ABIS = {'ilp32': ['-mcpu=tt-bh', '-mabi=ilp32'], 'ilp32f': ['-mcpu=tt-bh', '-march=rv32imf_zicsr', '-mabi=ilp32f']}
FLAGS = ['-std=c++17', '-O1', '-ffreestanding', '-fno-exceptions', '-fno-rtti', '-w', '-Wno-narrowing']
W = tempfile.mkdtemp(prefix='abi-')
bad, known_differences = [], {}
KNOWN = {
    'version macro': 'number of the version of the extension i or f; no header of tt-metal, SFPI or tt-lab asks for it',
}


def known(why):
    known_differences[why] = known_differences.get(why, 0) + 1


def cc(who, abi, args):
    r = subprocess.run([*CC[who], *ABIS[abi], *FLAGS, *args], capture_output=True, text=True, cwd=W)
    if r.returncode:
        sys.exit(f'abi FAIL: {who} does not compile {args}: {r.stderr[:600]}')
    return r.stdout


def macros(abi):
    """What each compiler says about its types. A name that only one of them has says nothing about a difference."""
    pat = re.compile(r'^#define (__(?:SIZEOF_\w+|\w+_(?:TYPE|MAX|MIN|WIDTH|DIG|EPSILON|MANT_DIG)|CHAR_UNSIGNED|WCHAR_UNSIGNED|BIGGEST_ALIGNMENT|'
                     r'BYTE_ORDER|riscv_xlen|riscv_flen|riscv_float_abi\w+|riscv_cmodel\w+|GXX_ABI_VERSION)__|__riscv_\w+) (.*)$', re.M)
    m = {w: dict(pat.findall(cc(w, abi, ['-dM', '-E', '-x', 'c++', '/dev/null']))) for w in CC}
    n = 0
    for k in sorted(set(m['gcc']) & set(m['llvm'])):
        g, l = (m[w].get(m[w][k], m[w][k]).strip() for w in CC)     # one macro may name another
        number = [re.fullmatch(r'\(?(-?(?:0[xX][0-9a-fA-F]+|\d+))([uUlL]*)\)?', x) for x in (g, l)]
        n += 1
        if k.endswith('_TYPE__'):       # `long int` and `long` are one type
            words = lambda s: sorted(w for w in s.split() if w != 'int') or ['int']
            g, l = words(g), words(l)
        elif all(number):
            g, l = ((int(x[1], 0), x[2].upper()) for x in number)
        elif re.search(r'\d[.]\d', g):      # written with different numbers of digits
            fmt = '<f' if k.startswith('__FLT_') else '<d'
            g, l = (struct.pack(fmt, float(re.search(r'\d+[.]\d+(e[+-]?\d+)?', x)[0])) for x in (g, l))
        if g != l and k in ('__riscv_i', '__riscv_f'):
            known('version macro')
        elif g != l:
            bad.append(f'{abi} macro {k}: GCC {m["gcc"][k]}, LLVM {m["llvm"][k]}')
    return n


BASIC = ['bool', 'char', 'signed char', 'unsigned char', 'short', 'unsigned short', 'int', 'unsigned', 'long', 'unsigned long',
         'long long', 'unsigned long long', 'float', 'double', 'void *', 'E8', 'E32', 'Small', 'wchar_t']
BITS = {'bool': 1, 'char': 8, 'signed char': 8, 'unsigned char': 8, 'short': 16, 'unsigned short': 16, 'int': 32, 'unsigned': 32,
        'unsigned long': 32, 'unsigned long long': 64}
PRE = 'enum class E8 : unsigned char { A = 200 }; enum E32 { B = -70000, C = 70000 }; enum Small { D = 1, E = 3 };\n'


def value(t):
    """A literal of basic type `t` with all its bits in use."""
    if t == 'bool': return rnd.choice(['true', 'false'])
    if t == 'E8': return f'(E8){rnd.randrange(256)}'
    if t == 'E32': return rnd.choice(['B', 'C'])
    if t == 'Small': return rnd.choice(['D', 'E'])
    if t == 'void *': return f'(void *)0x{rnd.getrandbits(32):x}u'
    if t in ('float', 'double'): return f'({t}){rnd.randrange(-2**20, 2**20) / 64}'
    return f'({t})0x{rnd.getrandbits(64 if "long long" in t else 32):x}ull'


class Struct:
    """A random struct or union: its text, and an initialiser. Members of a union are written through the first one."""
    def __init__(self, name, small=False, bitfields=True, known=()):
        self.name, self.members = name, []
        self.kind = 'union' if rnd.random() < .1 else 'struct'
        lines = []
        for i in range(rnd.randint(1, 3 if small else 7)):
            m, r = f'm{i}', rnd.random()
            t = rnd.choice(BASIC)
            if bitfields and r < .3:
                t = rnd.choice(list(BITS))
                lines.append(f'{t} {m} : {rnd.randint(1, BITS[t])};')
                self.members.append((m, t, 0, True))
                if rnd.random() < .15: lines.append(f'{t} : 0;')
            elif r < .45:
                k = rnd.randint(1, 3)
                lines.append(f'{t} {m}[{k}];')
                self.members.append((m, t, k, False))
            elif r < .55 and known:
                lines.append(f'{rnd.choice(known).name} {m};')
                self.members.append((m, None, 0, False))
            else:
                al = f'alignas({rnd.choice([8, 16])}) ' if rnd.random() < .07 and not small else ''
                lines.append(f'{al}{t} {m};')
                self.members.append((m, t, 0, False))
        packed = ' __attribute__((packed))' if rnd.random() < .12 else ''
        self.text = f'{self.kind}{packed} {name} {{ {" ".join(lines)} }};'


def layout(abi, count):
    earlier, text, tail = [], [PRE], []
    for i in range(count):
        s = Struct(f'S{i}', known=earlier[-5:])
        text.append(s.text)
        parts = [f'sizeof({s.name})', f'alignof({s.name})'] + [f'__builtin_offsetof({s.name}, {m})' for m, t, k, bit in s.members if not bit]
        tail.append(f'extern const unsigned n{i}[] = {{ {", ".join(parts)} }};')
        first = s.members[:1] if s.kind == 'union' else s.members
        init = ', '.join('{}' if t is None else '{' + ', '.join(value(t) for _ in range(k)) + '}' if k else value(t) for _, t, k, _ in first)
        tail.append(f'extern {s.name} o{i}; {s.name} o{i} = {{ {init} }};')
        earlier.append(s)
    open(f'{W}/layout.cc', 'w').write('\n'.join(text + tail))
    got = {}
    for w in CC:
        cc(w, abi, ['-c', 'layout.cc', '-o', f'layout-{w}.o', '-fdata-sections'])
        got[w] = objects(f'{W}/layout-{w}.o')
    for i in range(count):
        for k, what in ((f'n{i}', 'size, alignment, offsets'), (f'o{i}', 'bytes of an object')):
            if got['gcc'].get(k) != got['llvm'].get(k) or k not in got['gcc']:
                bad.append(f'{abi} layout, {what}: {earlier[i].text} GCC {got["gcc"].get(k)}, LLVM {got["llvm"].get(k)}')
    return count


def objects(path):
    secs, syms, _ = elf(path)
    return {k: secs[i][4][v:v + n].hex() for k, (i, v, n) in syms.items() if 0 < i < len(secs) and n}


def sections(abi):
    """The section of variables of each size and kind."""
    text = []
    for n in (1, 2, 4, 7, 8, 9, 12, 16, 64):
        text += [f'char data{n}[{n}] = {{1}};', f'char zero{n}[{n}];', f'extern const char ro{n}[{n}] = {{1}};',
                 f'char __attribute__((section(".mine"))) mine{n}[{n}] = {{1}};', f'const char *str{n}() {{ return "{"x" * (n - 1)}"; }}',
                 f'extern const char *const ptr{n}; const char *const ptr{n} = data{n};']
    text += ['template <int N> int tmpl() { static int v = N; return v++; } int use() { return tmpl<3>(); }',
             'inline int shared = 4; int *addr() { return &shared; }', '__attribute__((section(".fn"))) void placed() {}',
             'struct C { C(); int x; }; C object; ', 'volatile int vol = 1; int __attribute__((aligned(64))) wide = 1;']
    open(f'{W}/sec.cc', 'w').write('\n'.join(text))
    n = 0
    for extra in ([], ['-ffunction-sections', '-fdata-sections']):
        got = {}
        for w in CC:
            cc(w, abi, ['-c', 'sec.cc', '-o', f'sec-{w}.o', *extra])
            secs, syms, _ = elf(f'{W}/sec-{w}.o')
            got[w] = {k: (secs[i][0], secs[i][1], secs[i][2] & 0x7) for k, (i, _, size) in syms.items() if 0 < i < len(secs) and size}
        for k in sorted(set(got['gcc']) & set(got['llvm'])):
            n += 1
            g, l = got['gcc'][k], got['llvm'][k]
            if g != l:
                bad.append(f'{abi} section {" ".join(extra)} of {k}: GCC {got["gcc"][k]}, LLVM {got["llvm"][k]}')
    return n


def calls(abi, count):
    """One pair of files with `count` functions. Each has a number, so that a wrong value names it."""
    head, callee, caller, structs = [PRE], [], [], []
    head.append('template <class T> bool same(T a, T b) { return __builtin_memcmp(&a, &b, sizeof(T)) == 0; }')
    for i in range(count // 2):
        s = Struct(f'S{i}', small=True, bitfields=rnd.random() < .3)
        while not all(t for _, t, _, _ in s.members): s = Struct(f'S{i}', small=True)
        structs.append(s)
        head.append(s.text)

    def init(s):
        first = s.members[:1] if s.kind == 'union' else s.members
        vals = [[value(t) for _ in range(k or 1)] for _, t, k, _ in first]
        return vals, '{ ' + ', '.join('{' + ', '.join(v) + '}' if k else v[0] for (_, _, k, _), v in zip(first, vals)) + ' }'

    def compare(expr, t, val):
        if not isinstance(t, Struct): return f'same<{t}>({expr}, {val[1]})'
        return f'eq({expr}, {t.name} {val[1]})'
    for s in structs:
        first = s.members[:1] if s.kind == 'union' else s.members
        tests = [f'a.{m}[{j}] == b.{m}[{j}]' for m, _, k, _ in first for j in range(k)] + [f'a.{m} == b.{m}' for m, _, k, _ in first if not k]
        # As bits, so that no function for floating point is needed.
        tests = [re.sub(r'(\S+) == (\S+)', r'same(\1, \2)', c) if t in ('float', 'double') else c
                 for c, t in zip(tests, [t for _, t, k, _ in first for _ in range(k)] + [t for _, t, k, _ in first if not k])]
        head.append(f'inline bool eq(const {s.name} &a, const {s.name} &b) {{ return {" && ".join(tests)}; }}')
    pick = lambda: rnd.choice(structs) if rnd.random() < .35 else rnd.choice(BASIC)
    val = lambda t: init(t) if isinstance(t, Struct) else (None, value(t))
    nm = lambda t: t.name if isinstance(t, Struct) else t
    lit = lambda t, v: f'{t.name} {v[1]}' if isinstance(t, Struct) else v[1]
    PROMOTED = ['int', 'unsigned', 'long long', 'unsigned long long', 'double', 'void *']
    for i in range(count):
        ret, args = pick(), [pick() for _ in range(rnd.randint(0, 11))]
        rv, av = val(ret), [val(t) for t in args]
        var = [rnd.choice(structs) if rnd.random() < .25 else rnd.choice(PROMOTED) for _ in range(rnd.randint(1, 8))] if rnd.random() < .3 else []
        vv = [val(t) for t in var]
        fixed = [nm(t) for t in args]
        if var and not fixed: args, av, fixed = ['int'], [(None, '7')], ['int']
        sig = f'{nm(ret)} f{i}(' + ', '.join(f'{t} p{j}' for j, t in enumerate(fixed)) + (', ...' if var else '') + ')'
        head.append(f'extern "C" {sig};')
        body = [f'if (!({compare(f"p{j}", t, v)})) wrong = {i * 100 + j + 1};' for j, (t, v) in enumerate(zip(args, av))]
        if var:
            body.append(f'__builtin_va_list l; __builtin_va_start(l, p{len(args) - 1});')
            body += [f'{{ {nm(t)} q = __builtin_va_arg(l, {nm(t)}); if (!({compare("q", t, v)})) wrong = {i * 100 + 50 + j}; }}' for j, (t, v) in enumerate(zip(var, vv))]
            body.append('__builtin_va_end(l);')
        callee.append(f'extern "C" {sig} {{ {" ".join(body)} return {lit(ret, rv)}; }}')
        given = ', '.join(lit(t, v) for t, v in zip(args + var, av + vv))
        caller.append(f'{{ {nm(ret)} r = f{i}({given}); if (!({compare("r", ret, rv)})) wrong = {i * 100 + 99}; }}')
    head.append('extern int wrong;')
    open(f'{W}/callee.cc', 'w').write('\n'.join(head + ['int wrong = 0;'] + callee))
    open(f'{W}/caller.cc', 'w').write('\n'.join(head + ['extern "C" int _start() {'] + caller + ['return wrong; }']))
    for w in CC:
        for part in ('caller', 'callee'): cc(w, abi, ['-c', f'{part}.cc', '-o', f'{part}-{w}.o'])
    # The toolchain has no C library for ilp32f.
    open(f'{W}/lib.cc', 'w').write('''typedef unsigned char B; extern "C" {
int memcmp(const void *a, const void *b, unsigned n) { for (unsigned i = 0; i < n; ++i) if (((B *)a)[i] != ((B *)b)[i]) return 1; return 0; }
void *memcpy(void *a, const void *b, unsigned n) { for (unsigned i = 0; i < n; ++i) ((B *)a)[i] = ((B *)b)[i]; return a; }
void *memset(void *a, int v, unsigned n) { for (unsigned i = 0; i < n; ++i) ((B *)a)[i] = v; return a; } }''')
    cc('gcc', abi, ['-fno-builtin', '-fno-tree-loop-distribute-patterns', '-c', 'lib.cc', '-o', 'lib.o'])
    for x in CC:
        for y in CC:
            out = f'{x}-{y}.elf'
            cc('gcc', abi, ['-nostdlib', '-Wl,-Ttext=0x1000', '-Wl,--no-warn-rwx-segments', f'caller-{x}.o', f'callee-{y}.o', 'lib.o', '-o', out])
            r = run(f'{W}/{out}')
            if r:
                where = f'function f{r // 100}, ' + ('result' if r % 100 == 99 else f'variable argument {r % 100 - 50}' if r % 100 >= 50 else f'argument {r % 100 - 1}') if isinstance(r, int) else r
                text = re.search(rf'^extern "C" .* f{r // 100}\(.*;$', '\n'.join(head), re.M) if isinstance(r, int) else None
                bad.append(f'{abi} call from {x} to {y}: {where}: {text[0] if text else ""}')
    return count


total = {}
for abi in ABIS:
    for name, n in (('macros', macros(abi)), ('layouts', layout(abi, a.count)), ('sections', sections(abi)),
                    ('functions called', sum(calls(abi, 20) for _ in range(a.count // 20)))):
        total[name] = total.get(name, 0) + n
for b in bad[:30]:
    print('FAIL', b[:700])
for why, n in known_differences.items():
    print(f'known, {n} times: {KNOWN[why]}')
print(f'abi {"FAIL" if bad else "PASS"}: ' + ', '.join(f'{n} {k}' for k, n in total.items()) + f', seed {a.seed}, {len(bad)} differ')
if bad: print('files:', W)
sys.exit(bool(bad))
