#!/usr/bin/env python3
"""V1: the assembler and disassembler under test agree with Tenstorrent's on every Tensix instruction.

  run.py [--cc <compiler>] [--objdump <tool>] [--count n] [--seed n]
  run.py --elfs <folder>...  [--cc ...]     compare the disassembly of finished kernels instead

For each of the 137 instructions in assembly.yaml: random operands in every operand bit that Tenstorrent's disassembler knows. Half of the
words hold only values that the mnemonic accepts. spec/instructions.yaml says which, so that valid words are drawn and not hit by
luck. It decides only what is tried. What is right is always what Tenstorrent's assembler and disassembler say.
  words   `.ttinsn <word>` gives the same bytes
  read    the disassembly is the same instruction with the same operands
  write   assembling Tenstorrent's text gives the same word, and assembling our own text gives that word back
  refuse  text that Tenstorrent's assembler refuses, one operand out of range included, is refused, and nothing else is

What a pass proves: for the words and texts tried, assembler and disassembler do what Tenstorrent's do, for every operand field that
Tenstorrent's disassembler prints.
What it does not prove: what an instruction does, or anything about the fields listed as unknown to Tenstorrent's disassembler.
Evidence covers the `id` in spec/instructions.yaml of each instruction tried, and REQ-011 if LLVM is under test. With --elfs it names no IDs.
"""
import argparse, collections, glob, hashlib, os, random, re, shutil, struct, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append('/opt/llk-venv/lib/python3.10/site-packages')
sys.path.insert(0, f'{HERE}/../../tools/trace')
sys.path.insert(0, f'{HERE}/../hazards')
import evidence, yaml
from encoding import pick
from table import load

T = '/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-'
YAML = '/opt/venv/lib/python3.10/site-packages/ttnn/tt_metal/tt-llk/tt_llk_blackhole/instructions/assembly.yaml'
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--cc', default=T + 'g++')
ap.add_argument('--objdump')
ap.add_argument('--count', type=int, default=1000)
ap.add_argument('--seed', type=int, default=1)
ap.add_argument('--elfs', nargs='+')
a = ap.parse_args()
if a.count < 1000:
    ap.error('--count must be at least 1000. Tenstorrent\'s assembler accepts some instructions, such as sfpshft2, in so few forms '
             'that a smaller sample hardly tests them. The whole check takes a few seconds.')
clang = 'clang' in subprocess.run([a.cc, '--version'], capture_output=True, text=True).stdout
if not a.objdump:
    a.objdump = os.path.join(os.path.dirname(shutil.which(a.cc)), 'llvm-objdump') if clang else T + 'objdump'
CC = [a.cc] + (['--target=riscv32-unknown-elf'] if clang else []) + ['-mcpu=tt-bh-tensix', '-c']
REF = [T + 'g++', '-mcpu=tt-bh-tensix', '-c']
REFDUMP = T + 'objdump'
W = tempfile.mkdtemp(prefix='v1-')
JOBS = int(os.environ.get('JOBS', 32))
t0 = time.time()
fail = collections.defaultdict(list)
ids, counts = [], {}
CHECK = 'v1.elfs' if a.elfs else 'v1'
evidence.start(CHECK, target='none')


def assemble(cc, lines, name):
    """Returns the word of each line, or None where the assembler refused it."""
    src, bad = f'{W}/{name}.s', set()
    while True:
        # A refused line becomes a filler, so that every other line keeps its place.
        with open(src, 'w') as f:
            f.writelines(('.ttinsn 0x02000000' if i in bad else l) + '\n' for i, l in enumerate(lines))
        r = subprocess.run([*cc, '-o', f'{W}/{name}.o', src], capture_output=True, text=True, errors='replace')
        if r.returncode == 0:
            break
        new = {int(n) - 1 for n in re.findall(r'\.s:(\d+):(?:\d+:)? (?:fatal )?[eE]rror', r.stderr)} - bad
        if not new:
            sys.exit(f'V1 FAIL: the assembler stopped: {r.stderr[-1500:]}')
        bad |= new
    subprocess.run([T + 'objcopy', '-O', 'binary', '-j', '.text', f'{W}/{name}.o', f'{W}/{name}.bin'], check=True)
    b = open(f'{W}/{name}.bin', 'rb').read()
    if len(b) != 4 * len(lines):
        sys.exit(f'V1 FAIL: {len(lines)} lines became {len(b)} bytes in {name}')
    return [None if i in bad else w for i, w in enumerate(struct.unpack(f'<{len(lines)}I', b))]


def named(cc, name):
    """An object from C++, for the evidence file. What is only assembled does not say which compiler made it."""
    r = subprocess.run([*cc, '-x', 'c++', '-o', f'{W}/{name}.o', '-'], input='int x;', capture_output=True, text=True)
    if r.returncode:
        sys.exit(f'V1 FAIL: the compiler does not build one variable: {r.stderr[-500:]}')
    return evidence._built_by(f'{W}/{name}.o')


def disassemble(tool, path):
    r = subprocess.run([tool, '-d', '--no-show-raw-insn', '-M', 'no-aliases', path], capture_output=True, text=True, errors='replace')
    if r.returncode:
        sys.exit(f'V1 FAIL: the disassembler stopped: {r.stderr[-500:]}')
    out = {}
    for l in r.stdout.splitlines():
        m = re.match(r'\s*([0-9a-f]+):\s+(.*)', l)
        if m:
            out[int(m[1], 16)] = re.sub(r'\s+', ' ', m[2].split('#')[0].split(' <')[0]).strip()
    return out


def norm(t):
    """Mnemonic and operands. Only the spelling of numbers and the case of names may differ."""
    m, _, ops = t.partition(' ')
    r = [m.lower()]
    for o in ops.split(',') if ops else []:
        o = o.strip().lower()
        try:
            r.append(int(o, 0))
        except ValueError:
            r.append(o)
    return r


def tensix(t):
    return t.startswith(('tt', 'sfp'))


def rot(w):
    return (w << 2 | w >> 30) & 0xffffffff


def elfs():
    files = {}
    for p in a.elfs:
        for f in [p] if os.path.isfile(p) else glob.iglob(f'{p}/**/*.elf', recursive=True):
            if not f.endswith('.xip.elf'):
                files.setdefault(hashlib.sha256(open(f, 'rb').read()).digest(), f)
    if not files:
        sys.exit('V1 FAIL: no ELF found')

    def one(f):
        r, x = disassemble(REFDUMP, f), disassemble(a.objdump, f)
        t = {k: v for k, v in r.items() if tensix(v)}
        return f, len(t), [(k, v, x.get(k)) for k, v in t.items() if k not in x or norm(x[k]) != norm(v)]
    n = 0
    with ThreadPoolExecutor(JOBS) as ex:
        for f, k, bad in ex.map(one, files.values()):
            n += k
            for at, want, got in bad:
                fail['disassembly of kernels'].append(f'{f} at {at:#x}: Tenstorrent `{want}`, under test `{got}`')
    print(f'V1: {n} Tensix instructions in {len(files)} different kernels')
    counts.update(kernels=len(files), instructions=n)
    if not n:
        fail['disassembly of kernels'].append('no Tensix instruction found')


def table():
    Y = yaml.safe_load(open(YAML))
    if len(Y) != 137:
        fail['table'].append(f'{len(Y)} instructions, expected 137')
    rng = random.Random(a.seed)

    def text(ws, name):
        if None in (x := assemble(REF, [f'.ttinsn {w:#x}' for w in ws], name)):
            sys.exit('V1: .ttinsn refused by the reference')
        d = disassemble(REFDUMP, f'{W}/{name}.o')
        return x, [d[4 * i] for i in range(len(ws))]
    # A valid word of each instruction, then every bit that can change without making it another instruction.
    spec = {t.d.get('llk_name', n): t for n, t in load().items()}
    if set(spec) != set(Y) or any(int(Y[n]['op_binary']) != spec[n].opcode for n in Y if n in spec):
        fail['table'].append(f'spec/instructions.yaml and assembly.yaml differ: {sorted(set(spec) ^ set(Y))}')
        return
    base, mask = {}, collections.Counter()
    c = [(n, spec[n].encode(pick(spec[n], rng))) for n in Y]
    for (n, w), t in zip(c, text([w for _, w in c], 'probe')[1]):
        if tensix(t):
            base[n] = w
        else:
            fail['table'].append(f'{n}: Tenstorrent\'s disassembler does not read {w:#x}, which the table calls valid')
    c = [(n, b, base[n] ^ 1 << b) for n in base for b in range(24)]
    for (n, b, w), t in zip(c, text([w for *_, w in c], 'bits')[1]):
        if tensix(t):
            mask[n] |= 1 << b
    names, ws = [], []
    for n in base:
        for k in range(a.count if mask[n] else 1):
            names.append(n)
            ws.append(spec[n].encode(pick(spec[n], rng)) if k % 2 else base[n] & ~mask[n] | rng.getrandbits(24) & mask[n])
    ref, refT = text(ws, 'ref')
    # words
    got = assemble(CC, [f'.ttinsn {w:#x}' for w in ws], 'dut')
    for n, w, r, g in zip(names, ws, ref, got):
        if r != rot(w):
            fail['reference'].append(f'{n}: .ttinsn {w:#x} is {r:#x}, not the word rotated left by two')
        if g != r:
            fail['words'].append(f'{n}: .ttinsn {w:#x}: Tenstorrent {r:#010x}, under test {g if g is None else hex(g)}')
    # write and refuse: Tenstorrent's text, and the same with one operand far out of range
    lines, who, want = list(refT), list(names), []
    for n, t in list(zip(names, refT))[::max(1, a.count // 20)]:
        m, _, ops = t.partition(' ')
        ops = ops.split(',') if ops else []
        for k in range(len(ops)):
            for wrong in (['l16', 'l99'] if ops[k][0] in 'lL' else ['0x1000000', '-0x1000000']):
                lines.append(f'{m} ' + ','.join(ops[:k] + [wrong] + ops[k + 1:]))
                who.append(n)
    want, have = assemble(REF, lines, 'refw'), assemble(CC, lines, 'dutw')
    accepted = collections.Counter()
    for n, t, r, g in zip(who, lines, want, have):
        accepted[n] += r is not None
        if r != g:
            fail['write' if None not in (r, g) else 'refuse'].append(
                f'{n}: `{t}`: Tenstorrent {"refuses" if r is None else hex(r)}, under test {"refuses" if g is None else hex(g)}')
    for n in base:
        if not accepted[n]:
            fail['reference'].append(f'{n}: Tenstorrent\'s assembler accepted none of its own disassembly')
    # read: our disassembly of the words that Tenstorrent's assembler can write
    keep = [i for i in range(len(ws)) if want[i] == ref[i]]
    d = disassemble(a.objdump, f'{W}/ref.o')
    ours = [d.get(4 * i, '') for i in keep]
    for i, o in zip(keep, ours):
        if norm(o) != norm(refT[i]):
            fail['read'].append(f'{names[i]}: {ref[i]:#010x}: Tenstorrent `{refT[i]}`, under test `{o}`')
    back = assemble(CC, ours, 'back')
    for i, o, g in zip(keep, ours, back):
        if g != ref[i]:
            fail['write'].append(f'{names[i]}: own text `{o}` of {ref[i]:#010x} becomes {g if g is None else hex(g)}')
    unread = [f'{n}.{x["name"]}' for n, d in Y.items() for x in d.get('arguments') or [] if n in base and not mask[n] >> x['start_bit'] & 1]
    few = {n: accepted[n] for n in base if mask[n] and accepted[n] < 20}
    if few:
        fail['reference'].append(f'too few lines that Tenstorrent accepts: {few}')
    ids.extend(spec[n].id for n in base)
    counts.update(instructions=len(base), words=len(ws), lines=len(lines))
    print(f'V1: {len(base)} instructions, {len(ws)} words, {len(lines)} lines of text ({sum(r is None for r in want)} refused by '
          f'Tenstorrent), seed {a.seed}')
    print(f'V1: operand fields in the table that Tenstorrent\'s disassembler does not know: {", ".join(unread) or "none"}')


elfs() if a.elfs else table()
for k, v in fail.items():
    by = collections.Counter(x.split(':')[0] for x in v)
    print(f'FAIL {k}: {len(v)} ({len(by)} different), for example')
    for x in v[:6]:
        print('   ', x[:300])
who = {'reference': (T + 'g++', named(REF, 'who-reference')), 'test': (a.cc, named(CC, 'who-test'))}
shutil.rmtree(W, ignore_errors=True)
print(f'V1 {"FAIL" if fail else "PASS"} in {time.time() - t0:.0f} s')
evidence.write(CHECK, target='none', seed=None if a.elfs else a.seed, counts=counts, failures=[f'{k}: {x}' for k, v in fail.items() for x in v],
               ids=ids + (['REQ-011'] if clang and ids else []), compilers=who)
sys.exit(bool(fail))
