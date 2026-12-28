#!/usr/bin/env python3
"""Runs a check with a compiler behind the gate, and records what S1's checker found in the programs that the check built.

  gated.py --cc <clang++> --gcc <gate folder of GCC> --gate <new folder> [--target card] -- <check> <its arguments>       adds --cc <gate>/clang++ to the check

The folder of GCC's findings comes from the same check with GCC: gate.sh <folder> <g++> record, then the check with --cc <folder>/clang++.
The record (hw_gate) has the number of programs and of findings in both builds. Passes if the check passed and every program went through the gate.
"""
import argparse, collections, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../..')
sys.path[:0] = [HERE, f'{ROOT}/tools/trace']
import compiler, evidence, gate_compare

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
for x in ('--cc', '--gcc', '--gate'):
    ap.add_argument(x, required=True)
ap.add_argument('--target', default='simulator')
ap.add_argument('--notes', default='')
ap.add_argument('check', nargs='+')
a = ap.parse_args()
compiler.adopt(a.cc)
evidence.start('hw_gate', target=a.target)
subprocess.run([f'{HERE}/gate.sh', a.gate, a.cc, a.gcc], check=True)
rc = subprocess.run([*a.check, '--cc', f'{a.gate}/clang++']).returncode


def count(folder):
    with open(f'{folder}/log') as f:
        rows = [l.split('\t') for l in f]
    return len(rows), sum(int(r[0]) for r in rows if r[0] != 'error'), sum(int(r[1]) for r in rows), sum(r[0] == 'error' for r in rows)


verdict = subprocess.run([f'{HERE}/gate_compare.py', '--table', a.gate, a.gcc], stdout=subprocess.PIPE, text=True).stdout if os.path.exists(f'{a.gate}/log') else ''
print(verdict, end='', flush=True)      # for the log
suspects = [l for l in verdict.splitlines() if l.startswith(gate_compare.WRITTEN)]
fail = [] if rc == 0 else [f'the check ended with {rc}']
if not os.path.exists(f'{a.gate}/log'):
    fail.append('no program went through the gate')
    n = (0, 0, 0, 0)
else:
    n = count(a.gate)
g = count(a.gcc)
counts = {'programs': n[0], 'certain_findings': n[1], 'possible_findings': n[2], 'programs_of_gcc': g[0], 'certain_findings_in_gccs': g[1], 'possible_findings_in_gccs': g[2]}
for k, d in (('words_not_read', a.gate), ('words_not_read_in_gccs', a.gcc)):       # how much of the programs `0 certain` says nothing about
    if os.path.exists(f'{d}/log'):
        counts[k] = sum(p.get('limits', {}).get(gate_compare.UNREAD, 0) for v in gate_compare.folder(d).values() for p in v) if not count(d)[3] else None
first = [l for l in verdict.splitlines() if l.startswith(gate_compare.SAME_LINES + ': ')]
counts['pairs_written_by_the_source'] = len(suspects)
counts['certain_pairs_from_the_same_lines'] = sum(int(l.rsplit(' | ', 1)[1].split(' times', 1)[0]) for l in first)
if not n[3] and n[0]:
    counts['pairs_taken_one_by_one'] = sum(bool(f.get('alone')) for v in gate_compare.folder(a.gate).values() for p in v for f in p['found'])
if n[3]:
    fail.append(f'the checker gave no verdict for {n[3]} programs')
# The same by processor. A program that is refused has been built: the gate judges it after the link
procs, rows = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
for who, _, path, hit in gate_compare.verdicts(a.gate) if n[0] else ():
    proc = who[1] if who else 'unknown'
    procs[proc]['builds'] += 1
    procs[proc]['refused' if hit else 'allowed'] += 1
    rows[proc].update(hit)
for path in {l.split('\t')[0] for l in open(f'{a.gate}/failed')}:
    who = gate_compare.name(path)
    procs[who[1] if who else 'unknown']['does not build'] += 1
for proc, c in sorted(procs.items()):
    print(f'{proc}: {c["builds"]} build, {c["does not build"]} do not build, {c["refused"]} refused by the gate, {c["allowed"]} allowed. Refused, by row (a program can count in several): '
          + (', '.join(f'{r} {k}' for r, k in sorted(rows[proc].items(), key=lambda x: (-x[1], x[0]))) or 'none'))
    counts.update({f'{proc}_{k.replace(" ", "_")}': c[k] for k in ('builds', 'does not build', 'refused', 'allowed')})
    counts.update({f'{proc}_refused_{r.lower().replace("-", "_").replace(" ", "_")}': k for r, k in sorted(rows[proc].items())})
for f in fail:
    print('FAIL', f)
if fail and first:
    print(f'Look at these before anything else. They are certain, and that GCC\'s program has them too does not make them safe: {len(first)} lines above that start with "{gate_compare.SAME_LINES}"')
if fail and suspects:
    print(f'Look at these first, before the compiler. The source leaves out a wait, and LLVM\'s code is faster than GCC\'s: {len(suspects)} lines above that start with "{gate_compare.WRITTEN}"')
print(f'Behind the gate {"FAIL" if fail else "PASS"}: {counts}, {a.target}')
evidence.write('hw_gate', target=a.target, counts=counts, failures=fail, ids=[], compilers={'test': (a.cc, None)},
               notes='The check: ' + ' '.join(a.check) + ('. ' + a.notes if a.notes else ''))
sys.exit(bool(fail))
