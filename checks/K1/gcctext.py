#!/usr/bin/env python3
"""Searches this repository and the LLVM changes for text that is also in GCC (REQ-019, ADR-002). Runs on the host, which has GCC's source.

  gcctext.py            compare; exit 1 if a run of WORDS or more words is shared and stands in no source that we may use
  gcctext.py --test     plant pieces of GCC in our text, unchanged and with other names for the numbers and spaces, and expect each to be found

GCC's side is what Tenstorrent added: gcc/config/riscv/tt, the other files in gcc that name its builtins or coprocessor, and the tests. Text
becomes a row of words: letters, digits and _, in lower case. Punctuation, layout and comment signs do not count. A run that is also in the SFPI
headers, Tenstorrent's documents or LLVM before the port is not GCC's alone, and does not count. Nor does a run that is nothing but assembly:
instruction names, registers and numbers. Our specs show what the compiler makes of our own examples, and GCC's tests expect the same
instructions. That is a compiler's output, not its text.

It finds copies. It cannot find a translation into other words or another language. That is left to the rule that only S2 opens the source, and
to review.
"""
import argparse, collections, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
sys.path.insert(0, f'{ROOT}/tools/trace')
import evidence
WORK = evidence.WORK
GCC, LLVM = f'{WORK}/ref/gcc-src', os.environ.setdefault('LLVM_SRC', f'{WORK}/llvm-project')  # evidence.py reads it too
os.environ.setdefault('PKG', 'K1')
WORDS = 12  # shorter runs are mostly names of instructions and arguments, which are facts about the chip
OURS = ('sfpi-patches/', 'spike/', 'evidence/', 'patches/')  # text of SFPI, or of LLVM and checked there, or generated
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--test', action='store_true')
a = ap.parse_args()
if not os.path.exists(f'{GCC}/.git'):
    sys.exit(f'gcctext FAIL: GCC\'s source is not in {GCC}, so nothing can be compared. docs/user-guide.md says where to get it')
evidence.start('k1.gcctext', target='none')


def git(at, *args):
    return subprocess.run(['git', '-C', at, *args], capture_output=True, text=True, errors='replace', check=True).stdout


with open(f'{ROOT}/spec/instructions.yaml') as f:
    MNEMONICS = {m.lower() for m in re.findall(r'\bINS-(\w+)', f.read())}
MNEMONICS |= set('add addi sub lui auipc li la mv lw sw lh sh lb sb slli srli srai and andi or ori xor xori zext sext h b lv r hi lo ret nop'.split())
MNEMONICS |= {'__instrn_buffer'}  # the address that every instruction made at run time is written to
ASM = re.compile(r'(?:[0-9]\w*|l\d+|[ast]\d+|x\d+|sp|ra|zero|(?:tt)?(?:%s))' % '|'.join(sorted(MNEMONICS)))


def words(text):
    """[(word, line number)]"""
    return [(w.lower(), n) for n, l in enumerate(text.splitlines(), 1) for w in re.findall(r'\w+', l)]


def runs(ws):
    return {tuple(w for w, _ in ws[i:i + WORDS]) for i in range(len(ws) - WORDS + 1)}


def read(path):
    with open(path, errors='replace') as f:
        return f.read()


def files(folder):
    return [os.path.join(d, f) for d, _, fs in os.walk(folder) if '/.git' not in d for f in fs]


named = git(GCC, 'grep', '-lE', 'rvtt|tensix|sfpu', '--', 'gcc').split()
gcc = {f: read(f'{GCC}/{f}') for f in named if os.path.isfile(f'{GCC}/{f}')}
theirs = collections.defaultdict(str)
for f, t in gcc.items():
    # A file of GCC's own with a few lines from Tenstorrent counts too: all of it is under the GPL.
    for r in runs(words(t)):
        if not all(map(ASM.fullmatch, r)):
            theirs[r] = f
if len(gcc) < 200 or len(theirs) < 50000:
    sys.exit(f'gcctext FAIL: only {len(gcc)} files of GCC found in {GCC}')

base = dict(re.findall(r'^(\w+)="?([^"\n]*)"?$', read(f'{ROOT}/pins.env'), re.M))['LLVM_COMMIT']
ours = {f: read(f'{ROOT}/{f}') for f in git(ROOT, 'ls-files').split('\n') if f and not f.startswith(OURS) and os.path.isfile(f'{ROOT}/{f}')}
where, line = None, 0
added = collections.defaultdict(list)
for l in git(LLVM, 'diff', '--unified=0', f'{base}..HEAD').splitlines():
    if l.startswith('+++ '):
        where = 'LLVM: ' + l[6:]
    elif l.startswith('+'):
        added[where].append(l[1:])
ours |= {f: '\n'.join(t) for f, t in added.items()}


def shared(text):
    """[(line, run)] that GCC has too."""
    ws = words(text)
    return [(ws[i][1], r) for i in range(len(ws) - WORDS + 1) if (r := tuple(w for w, _ in ws[i:i + WORDS])) in theirs]


hits = {f: h for f, t in ours.items() if (h := shared(t))}
if hits:
    free = set()
    may = files(f'{WORK}/ref/isa-docs') + files(f'{WORK}/ref/sfpi-src')
    for f in may:
        if os.path.getsize(f) < 4 << 20:
            free |= runs(words(read(f))) & theirs.keys()
    old = {f[6:] for f in hits if f.startswith('LLVM: ')}
    for f in old:
        r = subprocess.run(['git', '-C', LLVM, 'show', f'{base}:{f}'], capture_output=True, text=True, errors='replace')
        free |= runs(words(r.stdout)) if r.returncode == 0 else set()
    hits = {f: k for f, h in hits.items() if (k := [x for x in h if x[1] not in free])}

failures = []
for f, h in sorted(hits.items()):
    last = None
    for n, r in h:
        if last is None or n > last + 2:
            failures.append(f'{f}:{n}: also in GCC, {theirs[r]}: {" ".join(r)}')
        last = n
planted = found = 0
if a.test:
    for f, t in sorted(gcc.items()):
        lines = t.splitlines()
        at = next((i for i in range(len(lines) // 2, len(lines) - 6) if runs(words('\n'.join(lines[i:i + 6]))) & theirs.keys()), None)
        if at is None:
            continue
        piece = '\n'.join(lines[at:at + 6])
        for change in (piece, '// ' + re.sub(r'\s+', '  ', piece).upper()):
            planted += 1
            found += bool(shared('int x;\n' + change + '\nint y;'))
    if planted < 200 or found != planted:
        failures.append(f'{found} of {planted} planted pieces found')
    print(f'gcctext: {found} of {planted} planted pieces of GCC found')
for x in failures:
    print('FAIL', x[:400])
print(f'gcctext {"FAIL" if failures else "PASS"}: {len(ours)} files of ours, {len(gcc)} of GCC, {WORDS} words in a row')
evidence.write('k1.gcctext', target='none', seed=None, counts={'files_ours': len(ours), 'files_gcc': len(gcc), 'runs_gcc': len(theirs),
               **({'planted': planted, 'found': found} if a.test else {})}, failures=failures, ids=['REQ-019', 'ADR-002'], compilers={})
sys.exit(bool(failures))
