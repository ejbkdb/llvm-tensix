#!/usr/bin/env python3
"""The disassembler under test reads any word as Tenstorrent's does, not only words that an assembler writes.

  distest.py [--cc <clang>] [--objdump <tool>] [--count n] [--seed n]    n rounds of six words for each instruction
  distest.py --all                                                       forty times as many

V1 draws its words from what Tenstorrent's assembler accepts. Kernels also contain others, written with `.ttinsn`, such as a vector
instruction with one of L12 to L15 as destination, which fills a template of SFPLOADMACRO. For each of the 137 instructions one round is:
  - 24 random bits after the opcode, and 24 bits of which one in eight is set, so that most fields are small and few unused bits are set
  - a valid word, the same with one bit changed, and with a random register in each of the two fields that hold most destinations
Then words with every opcode that Tensix can have, also those of no instruction. The top two bits both set mean a RISC-V instruction.
Each word must be shown as the same instruction with the same operands, or be unknown to both tools.

What a pass proves: for the words tried, the disassembler under test shows what Tenstorrent's shows.
What it does not prove: that either is right about bits that Tenstorrent's tool does not print, or what an instruction does.
Evidence covers the `id` in spec/instructions.yaml of each instruction tried.
"""
import collections, os, random, re, shutil, sys, tempfile, time
import both
from both import HERE, T, evidence, sh
sys.path.insert(0, f'{HERE}/../hazards')
from encoding import pick
from table import load

ap = both.options(__doc__)
ap.add_argument('--objdump')
ap.add_argument('--count', type=int, default=200)
a = ap.parse_args()
a.objdump = a.objdump or os.path.join(os.path.dirname(shutil.which(a.cc) or a.cc), 'llvm-objdump')
W, t0, rng = tempfile.mkdtemp(prefix='distest-'), time.time(), random.Random(a.seed)
evidence.start('b1.distest', target='none')


def words(spec):
    """(instruction or None, word)"""
    for t in spec.values():
        for _ in range(a.count * (40 if a.all else 1)):
            op, v = t.opcode << 24, t.encode(pick(t, rng))
            yield t, op | rng.getrandbits(24)
            yield t, op | rng.getrandbits(24) & rng.getrandbits(24) & rng.getrandbits(24)
            yield t, v
            yield t, v ^ 1 << rng.randrange(24)
            yield t, v & ~0xf0 | rng.randrange(16) << 4
            yield t, v & ~0xf00000 | rng.randrange(16) << 20
    for op in range(0xc0):
        for _ in range(50):
            yield None, op << 24 | rng.getrandbits(24)


def disassemble(tool, *args):
    r = sh([tool, '-d', '-j', '.text', '--no-show-raw-insn', '-M', 'no-aliases', *args, f'{W}/w.o'])
    if r.returncode:
        sys.exit(f'distest FAIL: {tool} stopped: {r.stderr[-500:]}')
    out = {}
    for l in r.stdout.splitlines():
        if m := re.match(r'\s*([0-9a-f]+):\s+(.*)', l):
            out[int(m[1], 16)] = ' '.join(m[2].split('#')[0].split(' <')[0].split())
    return out


def norm(t):
    """Mnemonic and operands, or None for a word the tool does not know. Only the spelling of numbers and the case of names may differ."""
    m, _, ops = t.lower().partition(' ')
    if not m.startswith(('tt', 'sfp')):
        return None

    def value(o):
        try:
            return int(o, 0)
        except ValueError:
            return o
    return [m] + [value(o.strip()) for o in ops.split(',') if o.strip()]


spec = load()
ws = list(words(spec))
with open(f'{W}/w.s', 'w') as f:
    f.write('.text\n' + ''.join(f'.ttinsn {w:#x}\n' for _, w in ws))
r = sh([T + 'g++', '-mcpu=tt-bh-tensix', '-c', '-o', f'{W}/w.o', f'{W}/w.s'])
if r.returncode:
    sys.exit(f'distest FAIL: Tenstorrent\'s assembler refuses a word: {both.errors(r.stderr)[0]}')
x, y = disassemble(T + 'objdump'), disassemble(a.objdump)
if len(x) != len(ws):
    sys.exit(f'distest FAIL: {len(ws)} words, but Tenstorrent\'s disassembler shows {len(x)}')
kinds, read, bad = collections.defaultdict(list), collections.Counter(), set()
for i, (t, w) in enumerate(ws):
    p, q = norm(x[4 * i]), norm(y.get(4 * i, ''))
    if p and t:
        read[t.id] += 1
    if p != q:
        kinds[(p or q)[0], 'not read' if not q else 'read, unknown to Tenstorrent' if not p else 'other operands' if p[0] == q[0] else 'another instruction'].append(
            f'{w:#010x}: Tenstorrent `{x[4 * i]}`, under test `{y.get(4 * i, "nothing")}`')
        bad |= {t.id} if t else set()
known = sum(norm(v) is not None for v in x.values())
fail = [f'{m}: {why}: {len(v)} words, for example {v[0]}' for (m, why), v in sorted(kinds.items())]
fail += [f'{t.id}: Tenstorrent\'s disassembler knows none of the words tried' for t in spec.values() if not read[t.id]]
print(f'distest: {len(ws)} words for {len(spec)} instructions, seed {a.seed}: {known} known to Tenstorrent, {sum(map(len, kinds.values()))} read differently')
for l in fail[:12]:
    print('FAIL', l[:300])
who = both.compilers(a.cc, W)
shutil.rmtree(W, ignore_errors=True)
print(f'distest {"FAIL" if fail else "PASS"} in {time.time() - t0:.0f} s')
ids = [t.id for t in spec.values()]
evidence.write('b1.distest', target='none', seed=a.seed, counts={'instructions': len(spec), 'words': len(ws), 'known': known}, failures=fail,
               ids=ids, failed_ids=bad if kinds else None, compilers=who)
sys.exit(bool(fail))
