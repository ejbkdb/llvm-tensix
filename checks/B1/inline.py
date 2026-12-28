#!/usr/bin/env python3
"""Every inline assembly statement in the headers, kernels and firmware for Blackhole means the same to both assemblers.

  inline.py [--cc <clang>] [--count n] [--seed n]    every statement, n times with random operands
  inline.py --all                                    a hundred times

It reads `asm` statements out of the C++ sources of tt-metal, both models, recursive_tbd, tt-lab and SFPI, without running a preprocessor, so
it also finds those that no program of V5 uses. An operand becomes a random register, or a random number. If the number goes to
`.ttinsn` it is a random word, negative from opcode 0x80 on, as the compiler writes it. Both assemblers get the text, and the linked
bytes must be the same, or both must refuse it. A macro in the text is replaced by a number, which makes a few statements meaningless.
Those that both refuse are listed with the reason.

One difference is known, and both forms are right: `li reg, 2048` is lui and addi in GNU's assembler, addi and slli in LLVM. Of 3184 constants
tried it was the only one. Tenstorrent's assembler gets LLVM's form of that line written out, and every byte must be the same again.

What a pass proves: neither compiler's kernels lose an inline assembly statement to the assembler.
What it does not prove: that the compiler puts the right operands in. That is for the checks that run programs.
Evidence covers BLT-ttinsn, because the statement that all instructions of tt-metal go through is one of them.
"""
import ast, collections, os, random, re, shutil, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
import both
from both import JOBS, SFPI, T, differences, errors, evidence, image, sh, undefined

ap = both.options(__doc__)
ap.add_argument('--count', type=int, default=3)
a = ap.parse_args()
WHEEL = '/opt/venv/lib/python3.10/site-packages/ttnn'
ROOTS = [WHEEL, '/ref/models/inkling', '/ref/models/qwen', '/ref/models/ttlab/source', '/ref/kernels/recursive_tbd', f'{SFPI}/include', '/ref/models/helpers']
# Code for other chips and for the host.
OTHER = re.compile(r'wormhole|quasar|tt-2xx|grayskull|gtest|x86|arm64|/compiler/|third_party|ttnop/native|catch|/umd/', re.I)
ASM = re.compile(r'\b(?:asm|__asm__|__asm)\b\s*(?:(?:volatile|__volatile__|inline|goto|__inline__)\s*)*\(')
TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|::|[:,()\[\]]|[^":,()\[\]/]+|/')
REGS = [f'{k}{i}' for k, n in (('a', range(8)), ('t', range(3, 7)), ('s', range(2, 12))) for i in n]
W, t0 = tempfile.mkdtemp(prefix='inline-'), time.time()
evidence.start('b1.inline', target='none')


def statements(t):
    """What is between the parentheses of each asm statement."""
    t = re.sub(r'R"(\w*)\((.*?)\)\1"', lambda m: '"' + m[2].replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n') + '"', t, flags=re.S)
    for m in ASM.finditer(t):
        if t[t.rfind('\n', 0, m.start()) + 1:m.start()].lstrip().startswith(('//', '*')):
            continue
        depth, out = 1, []
        for k in TOKEN.finditer(t, m.end()):
            depth += (k[0] == '(') - (k[0] == ')')
            if not depth:
                break
            if not k[0].startswith('//'):
                out.append(k[0])
        yield out


def split(tokens):
    """The template, and (name, constraint) of each operand. A macro in the template becomes the number 4."""
    parts, depth = [[]], 0
    for t in tokens:
        depth += (t in '([') - (t in ')]')
        if not depth and t in (':', '::'):
            parts += [[] for _ in t]
        else:
            parts[-1].append(t)
    tmpl, macro = '', False
    for t in parts[0]:
        if t[0] == '"':
            tmpl, macro = tmpl + ast.literal_eval(t), False
        elif t.strip() and not macro:
            tmpl, macro = tmpl + '4', True
    ops = [(m[1], m[2]) for p in parts[1:3] for m in re.finditer(r'(?:\[\s*(\w+)\s*\]\s*)?"([^"]*)"\s*\(', ''.join(p))]
    return tmpl, ops


def fill(tmpl, ops, rng, high):
    """The text the compiler would hand over, with random operands. `high` asks for words from opcode 0x80 on."""
    regs = rng.sample(REGS, len(REGS))
    word = [bool(re.search(rf'\.ttinsn\s+%[a-z]?(?:{i}\b|\[{n}\])', tmpl)) for i, (n, _) in enumerate(ops)]
    val = []
    for i, (_, c) in enumerate(ops):
        if word[i] and re.search('[in]', c):
            w = rng.randrange(0x80000000, 0xc0000000) if high else rng.randrange(0x80000000)
            val.append(str(w - (w >> 31 << 32)))                # a C int, as in the source
        elif 'r' not in c and 'm' not in c:
            val.append(str(rng.randrange(8)))
        else:
            val.append(regs[i] if 'm' not in c else f'{4 * rng.randrange(8)}({regs[i]})')
    names = {n: i for i, (n, _) in enumerate(ops) if n}

    def one(m):
        if m[0] in ('%%', '%='):
            return '%' if m[0] == '%%' else '77'
        if m[0].startswith('%l'):
            return '.L0'
        i = names.get(m[1]) if m[1] else int(m[2])
        return val[i] if i is not None and i < len(val) else m[0]
    return re.sub(r'%(?:%|=|[a-z]?\[(\w+)\]|[a-z]?(\d))', one, tmpl)


def find():
    found, bad = {}, []
    for root in ROOTS:
        for d, _, fs in os.walk(root):
            if OTHER.search(d + '/'):
                continue
            for f in fs:
                if not f.endswith(('.h', '.hpp', '.cpp', '.cc', '.c', '.inl')):
                    continue
                with open(f'{d}/{f}', errors='replace') as g:
                    t = g.read()
                if 'asm' in t:
                    for s in statements(t):
                        try:
                            tmpl, ops = split(s)
                        except (ValueError, SyntaxError) as e:
                            bad.append(f'{d}/{f}: not understood: {e}: {"".join(s)[:80]!r}')
                            continue
                        if tmpl.strip():
                            found.setdefault((tmpl, tuple(ops)), f'{d}/{f}')
    return found, bad


OK = 'same', 'same with li 2048 written out'
LI = re.compile(r'\bli\s+(\w+)\s*,\s*2048\b')


def one(job):
    n, text = job
    # An instruction before and after, so that an alignment has something to do and a label has a place. GNU's assembler fills the last
    # section up to its alignment and LLVM does not, so the text does it itself. Without `norelax` it would leave the filling to the linker.
    lines = f'.option norelax\n.L0:\nnop\n{text}\nnop\n.p2align 8\n'
    st, why = both_ways(n, lines, lines)
    if st == 'other bytes' and LI.search(text):
        st, why = both_ways(n, LI.sub(r'addi \1, zero, 1; slli \1, \1, 11', lines), lines)
        st = 'same with li 2048 written out' if st == 'same' else st
    return st, why


def both_ways(n, reference, test):
    o = []
    for k, cmd, s in (('r', [T + 'g++', '-mcpu=tt-bh-tensix', '-c'], reference), ('t', both.llvm(a.cc, 'tt-bh-tensix', '-c'), test)):
        with open(f'{W}/{n}.s', 'w') as f:
            f.write(s)
        r = sh([*cmd, '-o', f'{W}/{n}.{k}.o', f'{W}/{n}.s'])
        o.append(errors(r.stderr)[0] if r.returncode else None)
    if o[0] or o[1]:
        return ('refused by both' if o[0] and o[1] else 'refused by Tenstorrent only' if o[0] else 'refused by the assembler under test only'), o[1] or o[0]
    s = undefined(f'{W}/{n}.r.o')
    d = differences(image(f'{W}/{n}.r.o', s), image(f'{W}/{n}.t.o', s))
    return ('other bytes', '; '.join(d)) if d else ('same', '')


found, fail = find()
rng = random.Random(a.seed)
jobs = [(s, fill(*s, rng, k % 2 == 0)) for s in found for k in range(100 if a.all else a.count)]
state, seen = collections.defaultdict(collections.Counter), collections.Counter()
negative = sum(bool(re.search(r'\.ttinsn\s+-', t)) for _, t in jobs)
with ThreadPoolExecutor(JOBS) as ex:
    for (s, text), (st, why) in zip(jobs, ex.map(one, enumerate(t for _, t in jobs))):
        state[s][st, why] += 1
        seen[st] += 1
        if st not in OK + ('refused by both',):
            fail.append(f'{found[s]}: {st}: {why}: {text[:200]!r}')
never = {s: next(iter(c))[1] for s, c in state.items() if all(st == 'refused by both' for st, _ in c)}
print(f'inline: {len(found)} different statements, {len(jobs)} texts, {negative} with a negative .ttinsn, seed {a.seed}: '
      + ', '.join(f'{n} {k}' for k, n in seen.most_common()))
for s, why in never.items():
    print(f'inline: both refuse every text of {os.path.basename(found[s])}: {" ".join(s[0].split())[:60]!r}: {why[:100]}')
if not negative:
    fail.append('no statement with a negative .ttinsn was tried')
for x in fail[:8]:
    print('FAIL', x[:500])
who = both.compilers(a.cc, W)
shutil.rmtree(W, ignore_errors=True)
print(f'inline {f"FAIL: {len(fail)}" if fail else "PASS"} in {time.time() - t0:.0f} s')
evidence.write('b1.inline', target='none', seed=a.seed, failures=fail, ids=['BLT-ttinsn'], compilers=who,
               counts={'statements': len(found), 'texts': len(jobs), 'same': seen[OK[0]], 'same_li_2048': seen[OK[1]], 'refused_by_both': seen['refused by both']})
sys.exit(bool(fail) or not seen['same'])
