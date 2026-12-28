#!/usr/bin/env python3
"""The simulator runs of S2 whose programs are meant to differ between two compilers or two settings. It uses check V3.

1. sim/merge/, one program for each merge rule and one for two rules in a row (MRG-106), with and without the merge pass. Exactly the rules listed in CHANGES differ, as
   spec/merging.md says. Several seeds, because rounding differs in few lanes.
2. sim/bugs/, two faults of GCC. Each program gives other results without the pass at fault, and the other program does not.
3. sim/overflow/, two programs that build and stop the simulator with a full mask stack.
4. sim/sfpi-7.67/, programs that give other results with SFPI 7.67.0 than with 7.94.0.
5. sim/meaning/, programs that GCC gets wrong. expect.py there says what they mean. GCC's results differ from it, and without the
   tree pass at fault, rvtt_live, they do not. A right compiler passes them all.

V3's own evidence is off here, because most of its runs are meant to fail. This script writes one record for all, with the IDs that the
programs name in `// Covers:`, for each program that behaved as said here.
"""
import collections, glob, os, re, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(f'{HERE}/../..')
sys.path.insert(0, f'{ROOT}/tools/trace')
import evidence

GXX = '/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++'
CHANGES = {'006', '007', '017', '018', '019', '020', '023', '106'}
SEEDS = (1, 2, 3)
failures, ids, counts = [], set(), collections.Counter()
built = {'reference': collections.Counter(), 'sfpi_7.67.0': collections.Counter()}

def v3(folder, *args):
    """{program: V3's line about its failure, or None}. V3 names the compiler of the programs it built from their binaries."""
    r = subprocess.run([sys.executable, f'{ROOT}/checks/v3/run.py', f'{HERE}/sim/{folder}', *args], capture_output=True, text=True,
                       env={**os.environ, 'EVIDENCE': 'off'})
    kept = re.search(r'of the failures are in (\S+)', r.stdout)
    if kept:
        shutil.rmtree(kept[1])
    done = re.search(r'^V3: \d+ of (\d+) programs agree.*?built by (.*)$', r.stdout, re.M)
    if not done:
        sys.exit(f'{r.stdout}\n{r.stderr}\nS2 FAIL: V3 did not finish on sim/{folder}')
    names = [os.path.basename(f)[:-3] for f in glob.glob(f'{HERE}/sim/{folder}/*.cc')]
    if int(done[1]) != len(names):
        sys.exit(f'S2 FAIL: V3 ran {done[1]} of the {len(names)} programs in sim/{folder}')
    for who in re.findall(r'GCC: \([^)]*\) [\d.]+', done[2]):
        built['sfpi_7.67.0' if 'sfpi:7.67.0' in who else 'reference'][who] += len(names)
    lines = dict.fromkeys(names)
    for l in re.findall(r'^FAIL (.*)$', r.stdout, re.M):
        name = re.match(r'\w+', l)[0]
        lines[name] = lines.get(name) or l
    return lines

def judge(folder, name, right, line, what):
    counts['programs'] += 1
    if right:
        counts['as the spec says'] += 1
        ids.update(i for l in re.findall(r'// Covers:(.*)', open(f'{HERE}/sim/{folder}/{name}.cc').read()) for i in re.findall(r'[A-Z]{3}-\w+', l))
    else:
        failures.append(f'{folder}/{name}: {what}. V3 says: {line or "the results agree"}')

def differs(line):
    return bool(line) and ' lanes differ' in line

evidence.start('s2.sim', target='simulator')

runs = [v3('merge', '--seed', str(s), '--test-args=-fdisable-tree-rvtt_combine') for s in SEEDS]
found = set()
for n in sorted(runs[0]):
    lines = [r[n] for r in runs if r[n]]
    found |= {n[:3]} if any(map(differs, lines)) else set()
    # Agreeing in every seed, or a difference and nothing else in some. A program that does not build is neither.
    judge('merge', n, all(map(differs, lines)) and bool(lines) == (n[:3] in CHANGES), lines and lines[0], 'should differ' if n[:3] in CHANGES else 'should agree')
print(f'merge rules that change bits, of {len(runs[0])} run: {" ".join(sorted(found))}. spec/merging.md says {" ".join(sorted(CHANGES))}')

for at_fault, switch in (('replay_slots', '-mno-tt-tensix-optimize-replay'), ('stale_load', '-fdisable-tree-rvtt_schedule')):
    r = v3('bugs', f'--test-args={switch}')
    others = [n for n in r if n != at_fault and r[n]]
    judge('bugs', at_fault, differs(r[at_fault]) and not others, r[at_fault], f'only this program should differ with {switch}')

full = 'CC stack overflow'
for n, l in v3('overflow', '--opt=-O3').items():
    judge('overflow', n, bool(l) and l.count(full) == 2, l, 'both sides should stop with a full mask stack')

for n, l in v3('sfpi-7.67', '--cc', f'{HERE}/gxx-7.67').items():
    judge('sfpi-7.67', n, differs(l), l, '7.67.0 should give other results')

for opt in ('-O2', '-O3'):
    live, fixed = (v3('meaning', f'--opt={opt}', '--expect', f'{HERE}/sim/meaning/expect.py', f'--ref-args={off}', f'--test-args={off}')
                   for off in ('', '-fdisable-tree-rvtt_live'))
    for n, l in live.items():
        judge('meaning', n, bool(l) and ' lanes are not what the program means' in l and not fixed[n], fixed[n] or l,
              f'at {opt} GCC should be wrong, and right without rvtt_live')

for f in failures:
    print('FAIL', f)
print(f'S2 on the simulator: {counts["as the spec says"]} of {counts["programs"]} programs as the spec says, {len(ids)} IDs')
evidence.write('s2.sim', target='simulator', seed=' '.join(map(str, SEEDS)), counts=dict(counts), failures=failures, ids=ids,
               compilers={'reference': (GXX, built['reference']),
                          'sfpi_7.67.0': ('/ref/models/inkling/runtime/sfpi/compiler/bin/riscv-tt-elf-g++', built['sfpi_7.67.0'])})
sys.exit(bool(failures))
