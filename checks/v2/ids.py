#!/usr/bin/env python3
"""Works out which spec entries each function of GCC's tests exercises, and writes them to ids.txt. Run it again when the spec changes.

  ids.py <builtins.yaml>

  BLT-  builtins that the function still calls after inlining or at the end of GCC's tree passes, by GCC's own dumps
  PAS-  passes without which GCC's assembly of the function is different, or its verdict on the test. The ID is that of the pass's
        first entry in spec/passes. It does not claim the numbered entries that follow it.
  MSK-, MRG-  rules, by reading the test. For MRG-, also by reading GCC's output with and without its merging pass, which shows the rule
        at work. This script keeps those lines (`read`) and rewrites only its own (`measured`).

Each line: test, function as the assembler names it, how the IDs were found, IDs. `*` stands for a test that must be rejected: it is judged whole.
ids.txt holds names and IDs only. An ID there says that the function depends on the entry, not that it covers all of it.
"""
import collections, os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, '/opt/llk-venv/lib/python3.10/site-packages']
import yaml
import gcctests, lanes

GXX, SFPI = '/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++', '/opt/tenstorrent/sfpi'
TREE = '''check_early immvar_expand synth_split iptr_anull check_late immload_shorten noval_elide synth_cse dce synth_renumber vif immload_combine
live cc combine schedule unspec_prop'''.split()
RTL = 'unspec_prop fix_ebreak rmext synth_opcode schedule replay hll'.split()
PASSES = [(f'-fdisable-tree-rvtt_{p}', f'PAS-{p}') for p in TREE] + \
         [(f'-fdisable-rtl-rvtt_{p}', f'PAS-{"rtl_" if p in TREE else ""}{p}') for p in RTL]
known = {b['id'] for b in yaml.safe_load(open(sys.argv[1]))['builtins']}
W = tempfile.mkdtemp(prefix='v2-ids-')


def output(t, extra, k):
    """({function: its assembly}, whether it was accepted and with which errors). Labels lose their numbers, which count through the file."""
    r = subprocess.run([GXX, *t.flags(SFPI), *extra, '-S', '-o', f'{W}/{t.id}.{k}.s', t.path], capture_output=True, text=True, errors='replace', cwd=W)
    text = open(f'{W}/{t.id}.{k}.s').read() if r.returncode == 0 else ''
    return {f: re.sub(r'\.L\d+', '.L', b) for f, b in lanes.functions(text).items()}, (r.returncode, sorted(re.findall(r'error: .*', r.stderr)))


def one(t):
    """Functions of one test with their builtins and passes."""
    plain, verdict = output(t, ['-fdump-tree-rvtt_check_early', '-fdump-tree-optimized', '-dumpbase', t.id], 'plain')
    ids = collections.defaultdict(set)
    for f in os.listdir(W):
        if f.startswith(t.id + '.') and re.search(r'\d+t\.', f):
            now = None
            for l in open(f'{W}/{f}'):
                if m := re.match(r';; Function .*\((\S+), funcdef_no=', l):
                    now = m[1]
                ids[now if plain else '*'] |= {f'BLT-{b}' for b in re.findall(r'__builtin_rvtt_(\w+) \(', l)}
    for k, (switch, p) in enumerate(PASSES):
        got, v = output(t, [switch], k)
        if v != verdict:
            for f in plain or ['*']:
                ids[f].add(p)
        for f in plain:
            if got and got.get(f) != plain[f]:
                ids[f].add(p)
    gone = {i for f in ids if f != '*' and f not in plain for i in ids[f]}       # in functions that were inlined everywhere
    return t.name, {f: ids[f] for f in plain or ['*'] if ids[f]}, gone


tests = [t for t in gcctests.load() if t.chip == 'Blackhole']
with ThreadPoolExecutor(int(os.environ.get('JOBS', 24))) as ex:
    found = list(ex.map(one, tests))
path = f'{HERE}/ids.txt'
keep = [l for l in open(path) if l[0] == '#' or l.split()[2:3] == ['read']] if os.path.exists(path) else []
with open(path, 'w') as f:
    f.writelines(l for l in keep if l[0] == '#')
    for name, functions, _ in found:
        for fn in sorted({*functions, *(l.split()[1] for l in keep if l[0] != '#' and l.split()[0] == name)}):
            if x := sorted(functions.get(fn, set()) & known) + sorted(i for i in functions.get(fn, ()) if i.startswith('PAS')):
                f.write(f'{name} {fn} measured {" ".join(x)}\n')
            f.writelines(l for l in keep if l[0] != '#' and l.split()[:2] == [name, fn])
used = set().union(*(i for _, fs, _ in found for i in fs.values()))
print(f'{len(tests)} tests, {sum(len(fs) for _, fs, _ in found)} functions with IDs, {len(used & known)} of {len(known)} builtins, '
      f'{len({i for i in used if i.startswith("PAS")})} of {len(PASSES)} passes')
print('builtins used but not in the spec:', *sorted(i for i in used - known if i.startswith('BLT')) or ['none'])
print('only in functions that GCC inlined everywhere:', *sorted(set().union(*(g for *_, g in found)) - used) or ['none'])
