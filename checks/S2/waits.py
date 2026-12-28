#!/usr/bin/env python3
"""Which waits of spec/hazards.md GCC inserts and which it leaves out: rows HAZ-001 to HAZ-017, for SFPI 7.94.0, 7.76.0 and 7.67.0.

Each case is a small program with a late result (spec/hazards.md, "late writers") directly in front of an instruction that may read it. S1's checker,
checks/hazards/check.py, judges the object file. The cases say what must come out:
  wait   GCC inserts the wait. The checker finds nothing, and finds the row when GCC's pass is off, so the program does have such a pair.
  gap    a fault of GCC: the checker finds the row in GCC's finished code.
  chip   the chip waits by itself. The checker finds nothing with the pass on or off.
Compilers that refuse a program are named in the case (`refused`), and must refuse it.

The rules are PAS-rtl_schedule (what GCC covers), _3 (instructions it forgets) and _4 (places it does not see) in spec/passes/rtl-schedule.md.
This check says what GCC does. What is right is in spec/hazards.md. The simulator shows none of it, because it has no late results.
"""
import collections, os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(f'{HERE}/../..')
sys.path[:0] = [HERE, f'{ROOT}/tools/trace']
import evidence, examples as X

GXX = {'7.94.0': X.SFPI + '/compiler/bin/riscv-tt-elf-g++', '7.76.0': '/ref/models/ttlab/sfpi/compiler/bin/riscv-tt-elf-g++', '7.67.0': X.OLD}
OFF = '-fdisable-rtl-rvtt_schedule'
LIST, FORGOTTEN, UNSEEN = 'PAS-rtl_schedule', 'PAS-rtl_schedule_3', 'PAS-rtl_schedule_4'
CASES = []          # (name, ID, kind, row, code, compilers that refuse it)

IN = 'vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2], e = dst_reg[3];\n'
B = '__builtin_rvtt_'
BUF = 'ckernel::instrn_buffer'
L0 = 'l_reg[LRegs::LReg0]'


def case(name, rule, kind, row, code, refused=()):
    CASES.append((name, rule, kind, row, code, refused))


def use(expr, late='a * b', typ='vFloat'):
    """p is the late result, r what the second instruction makes of it."""
    return f'{IN}vFloat p = {late};\n{typ} r = {expr};\ndst_reg[5] = r;'


def bits(x):
    return f'as<vInt>({x})'


# HAZ-001 to HAZ-006, 010, 011: on GCC's list.
# The chip looks at VD and VC, and misses VB. So these two need another register for the result: both inputs are used again afterwards.
KEEP = '\ndst_reg[6] = p;\ndst_reg[7] = c;'
for n, op, row in (('and', '&', 'HAZ-001'), ('or', '|', 'HAZ-002')):
    case(n, LIST, 'wait', row, use(f'{bits("p")} {op} {bits("c")}', typ='vInt') + KEEP)
    case(f'{n}, result in the same register', LIST, 'chip', '', use(f'{bits("p")} {op} {bits("c")}', typ='vInt'))
case('add', LIST, 'wait', 'HAZ-004', use(f'{bits("p")} + {bits("c")}', typ='vInt'))
case('subtract', LIST, 'wait', 'HAZ-004', use(f'{bits("c")} - {bits("p")}', typ='vInt'))
case('subtract, other operand', LIST, 'chip', '', use(f'{bits("p")} - {bits("c")}', typ='vInt'))
case('shift, value', LIST, 'wait', 'HAZ-005', use(f'{bits("p")} << as<vUInt>(c)', typ='vInt'))
case('shift, amount', LIST, 'chip', '', use(f'{bits("c")} << as<vUInt>(p)', typ='vInt'))
case('shift by a number', LIST, 'chip', '', use(f'{bits("p")} << 3', typ='vInt'))
case('config from a vector', LIST, 'wait', 'HAZ-006', f'{IN}vFloat p = a * b;\n{B}sfpwriteconfig_v(p.get(), 0, 12);', ('7.67.0',))
case('config from a vector, 7.67.0', LIST, 'wait', 'HAZ-006', f'{IN}vFloat p = a * b;\n{B}sfpwriteconfig_v(p.get(), 12);', ('7.94.0', '7.76.0'))
for m in range(9):
    for first, second in (('p', 'c'), ('c', 'p')):
        case(f'swap {m}, {first} first', LIST, 'wait' if m else 'chip', 'HAZ-010' if m else '',
             f'{IN}vFloat p = a * b;\nauto g = {B}sfpswap({first}.get(), {second}.get(), {m});\n'
             f'dst_reg[5] = vFloat({B}sfpselect2(g, 0));\ndst_reg[6] = vFloat({B}sfpselect2(g, 1));')
case('shift across lanes', LIST, 'wait', 'HAZ-011', use(f'subvec_shflror1({bits("p")})', typ='vInt'))

# Every late writer that GCC has, in front of a listed instruction and in front of a forgotten one.
LATE = {'multiply': 'a * b', 'add': 'a + b', 'multiply-add': 'a * b + c', 'multiply by a number': 'a * 3.0f', 'add a number': 'a + 3.0f',
        'multiply 24 bits': f'vFloat({B}sfpmul24(a.get(), b.get(), 0))',
        'table': f'vFloat({B}sfplut(a.get(), b.get(), c.get(), e.get(), 0))',
        'table of six': f'vFloat({B}sfplutfp32_6r(a.get(), b.get(), c.get(), e.get(), a.get(), b.get(), c.get(), 0))'}
for n, late in LATE.items():
    no = ('7.67.0',) if n == 'table of six' else ()
    case(f'{n}, then add integers', LIST, 'wait', 'HAZ-004', use(f'{bits("p")} + {bits("e")}', late, 'vInt'), no)
    case(f'{n}, then copy a sign', FORGOTTEN, 'gap', 'HAZ-009', use('copysgn(e, p)', late), no)

# A late result as a condition.
for c in ('as<vInt>(p) < as<vInt>(c)', 'as<vInt>(c) < as<vInt>(p)', 'c < p', 'as<vUInt>(c) >= as<vUInt>(p)', 'as<vInt>(p) < 5', 'p < c', 'p > c', 'p < 0.0f', 'p == 0.0f', 'p == c', 'as<vInt>(p) == as<vInt>(c)',
          'as<vUInt>(p) >= as<vUInt>(c)', 'as<vInt>(p)', '(as<vInt>(p) & as<vInt>(c)) != 0', 'exexp(p) < 0'):
    late_is_second = c.startswith(('as<vInt>(c) <', 'as<vUInt>(c) >='))      # c - p, in the register of p
    case(f'condition {c}', LIST, *(('wait', 'HAZ-004') if late_is_second else ('chip', '')), f'{IN}vFloat p = a * b;\nv_if ({c}) {{ dst_reg[5] = e; }} v_endif;')

# Not on GCC's list.
case('conditional reciprocal, L0 late', FORGOTTEN, 'gap', 'HAZ-003', f'{IN}{L0} = a * b;\nvFloat r = approx_recip(c, RecipMode::IfNegative);\ndst_reg[5] = r;')
case('conditional reciprocal of a late value', FORGOTTEN, 'chip', '', f'{IN}l_reg[LRegs::LReg3] = a * b;\nvFloat r = approx_recip(vFloat(l_reg[LRegs::LReg3]), RecipMode::IfNegative);\ndst_reg[5] = r;')
case('reciprocal', FORGOTTEN, 'chip', '', use('approx_recip(p)'))
for n in (0, 1, 2, 3):
    case(f'config {n} from L0', FORGOTTEN, 'gap', 'HAZ-006', f'{IN}{L0} = a * b;\n({B}sfpwriteconfig_i)({BUF}, 5, 0, 0, 0, {n});', ('7.67.0',))
case('config 12 from a number', FORGOTTEN, 'chip', '', f'{IN}{L0} = a * b;\n({B}sfpwriteconfig_i)({BUF}, 5, 0, 0, 0, 12);', ('7.67.0',))
case('setexp from an integer', FORGOTTEN, 'gap', 'HAZ-007', use('setexp(c, as<vInt>(p))'))
case('copyexp', FORGOTTEN, 'gap', 'HAZ-007', use('copyexp(c, p)'))
case('setman from an integer', FORGOTTEN, 'gap', 'HAZ-008', use('setman(c, as<vUInt>(p))'))
case('copyman', FORGOTTEN, 'gap', 'HAZ-008', use('copyman(c, p)'))
case('copysgn', FORGOTTEN, 'gap', 'HAZ-009', use('copysgn(c, p)'))
for n, x in {'exponent into it': 'copyexp(p, c)', 'mantissa into it': 'copyman(p, c)', 'sign into it': 'copysgn(p, c)', 'exponent 5 into it': 'setexp(p, 5)',
             'mantissa 5 into it': 'setman(p, 5)', 'sign 1 into it': 'setsgn(p, 1)'}.items():
    case(n, FORGOTTEN, 'chip', '', use(x))
for m in (8, 10):
    case(f'half of a register from a number, mode {m}', FORGOTTEN, 'gap', 'HAZ-014', use(f'vFloat({B}sfploadi_lv({BUF}, p.get(), 5, 0, 0, {m}))'), ('7.67.0',))
for m in (14, 15):
    case(f'half of a register from Dst, mode {m}', FORGOTTEN, 'gap', 'HAZ-015', use(f'vFloat({B}sfpload_lv({BUF}, p.get(), 8, 0, 0, {m}, 7))'))

# Places. Words: SFPMUL L0, L1, L2, 0. SFPIADD L0, L1, 0, 4. SFPSHFT2 L1, L2, 0, 5, which GCC cannot make itself. SFPNOP.
MUL, ADD, SHFT2, NOP = 0x86012900, 0x79000104, 0x94000215, 0x8f000000
def asm(word): return f'asm volatile(".ttinsn %0" :: "i"({word:#x}));\n'
def builtin(word): return f'{B}ttinsn({BUF}, {word:#x}, 0, 0, 0);\n'
def replay(run, record): return f'{B}ttreplay({BUF}, 1, 0, 0, 0, {run}, {record});\n'
SUM = f'dst_reg[5] = {bits(f"vFloat({L0})")} + {bits("c")};\n'
for form, word, no in (('asm', asm, ()), ('builtin', builtin, ('7.76.0', '7.67.0'))):
    case(f'{form} ttinsn reads', UNSEEN, 'gap', 'HAZ-004', f'{IN}{L0} = a * b;\n{word(ADD)}', no)
    case(f'{form} ttinsn reads, SFPSHFT2 mode 5', UNSEEN, 'gap', 'HAZ-012', f'{IN}{L0} = a * b;\n{word(SHFT2)}', no)
    case(f'{form} ttinsn multiplies', UNSEEN, 'gap', 'HAZ-004', f'{IN}{word(MUL)}{SUM}', no)
    case(f'{form} ttinsn twice', UNSEEN, 'gap', 'HAZ-004', f'{IN}{word(MUL)}{word(ADD)}', no)
HAND = f'{IN}l_reg[LRegs::LReg1] = a; l_reg[LRegs::LReg2] = b;\n{replay(1, 1)}'
case('replay by hand ends with the product', UNSEEN, 'gap', 'HAZ-004', f'{HAND}{L0} = vFloat(l_reg[LRegs::LReg1]) * vFloat(l_reg[LRegs::LReg2]);\n'
     f'dst_reg[7] = vFloat({L0});\nvFloat d = dst_reg[2];\n{replay(0, 0)}dst_reg[5] = {bits(f"vFloat({L0})")} + {bits("d")};')
case('replay by hand starts with the reader', UNSEEN, 'gap', 'HAZ-004', f'{HAND}{asm(ADD)}{L0} = a * b;\n{replay(0, 0)}')
G, F = '[[gnu::noinline]] void g() {\n', '}\nvoid f() {\n'
L3 = 'l_reg[LRegs::LReg3]'
READ = f'dst_reg[5] = {bits(f"vFloat({L0})")} + {bits(f"vFloat({L3})")};\n'
case('called function ends with the product', UNSEEN, 'gap', 'HAZ-004', f'{G}{IN}{L0} = a * b;\n{F}vFloat c = dst_reg[2];\n{L3} = c;\ng();\n{READ}}}')
case('called function starts with the reader', UNSEEN, 'gap', 'HAZ-004', f'{G}{READ}{F}{IN}{L3} = c;\n{L0} = a * b;\ng();\n}}')

# Branches, loops and automatic replay: seen. A forgotten instruction is forgotten there too.
def fn(body): return f'extern int n;\nvoid f() {{\n{IN}{body}\n}}'
STEP = {'wait': (LIST, 'HAZ-004', f'as<vFloat>({bits("p")} + {bits("c")})'), 'gap': (FORGOTTEN, 'HAZ-009', 'copysgn(c, p)')}
for kind, (rule, row, x) in STEP.items():
    case(f'branch, {row}', rule, kind, row, fn(f'vFloat p = a * b;\nif (n) p = {x};\ndst_reg[6] = p;'))
    case(f'loop, {row}', rule, kind, row, fn(f'vFloat p = a;\nint i = 0;\ndo {{ p = {x}; p = p * b; }} while (++i < n);\ndst_reg[6] = p;'))
    case(f'automatic replay, {row}', rule, kind, row, 'void f() {\n' + f'{{ vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2]; vFloat p = a * b; dst_reg[3] = {x}; dst_reg++; }}\n' * 4 + '}')


def rows(gxx, code, *flags):
    """The certain rows S1's checker finds in GCC's object file, or None if GCC refuses the program."""
    if not re.search(r'void \w+\(', code):
        code = f'void f() {{\n{code}\n}}'
    with tempfile.TemporaryDirectory() as d:
        with open(f'{d}/x.cc', 'w') as f:
            f.write(f'{X.PRELUDE}#line 1\n{code}\n')
        r = subprocess.run([gxx, *X.FLAGS, *flags, '-I' + os.path.realpath(os.path.dirname(gxx) + '/../../include'), '-c', '-o', f'{d}/x.o', f'{d}/x.cc'],
                           capture_output=True, text=True)
        if r.returncode:
            return None
        r = subprocess.run([sys.executable, f'{ROOT}/checks/hazards/check.py', '--certain', f'{d}/x.o'], capture_output=True, text=True)
        if r.returncode not in (0, 1) or r.stderr:
            sys.exit(f'S2 FAIL: the checker stopped: {r.stdout}{r.stderr}')
        return sorted(set(re.findall(r'^HAZ-\d+', r.stdout, re.M)))


def judge(job):
    (name, rule, kind, row, code, refused), version = job
    on, off = rows(GXX[version], code), rows(GXX[version], code, OFF)
    if version in refused:
        return None if on is None else 'should be refused'
    want = {'wait': ([], [row]), 'gap': ([row], [row]), 'chip': ([], [])}[kind]
    return None if (on, off) == want else f'{kind} {row}: found {on}, with the pass off {off}'


if __name__ == '__main__':
    evidence.start('s2.waits', target='none')
    jobs = [(c, v) for c in CASES for v in GXX]
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        got = list(pool.map(judge, jobs))
    failures = [f'{c[0]} ({v}): {g}' for (c, v), g in zip(jobs, got) if g]
    bad = {c[1] for (c, v), g in zip(jobs, got) if g}
    ids = {c[1] for c in CASES} - bad
    for f in failures:
        print('FAIL', f)
    kinds = collections.Counter(c[2] for c in CASES)
    print(f'GCC\'s waits: {len(jobs) - len(failures)} of {len(jobs)} as the spec says ({len(CASES)} programs, {len(GXX)} compilers; '
          f'{kinds["wait"]} with a wait, {kinds["gap"]} without one that is needed)')
    built = {v: collections.Counter({subprocess.run([g, '--version'], capture_output=True, text=True).stdout.splitlines()[0]: len(CASES)}) for v, g in GXX.items()}
    evidence.write('s2.waits', target='none', seed='', counts={'programs': len(jobs), 'as the spec says': len(jobs) - len(failures)}, failures=failures, ids=ids,
                   compilers={'reference': (GXX['7.94.0'], built['7.94.0']), **{f'sfpi_{v}': (GXX[v], built[v]) for v in ('7.76.0', '7.67.0')}})
    sys.exit(bool(failures))
