#!/usr/bin/env python3
"""How much of V4a ran on the card with LLVM behind the gate, and does it agree with GCC?

  v4a_ran.py --cc <clang++> --log <log of the card job> <results of LLVM> <results of GCC> <gate folder of LLVM> <gate folder of GCC> [--notes "..."]        the results are the folders that v4a_job.py wrote

A program that the gate refuses is never linked, and its test counts as "not run, refused". That needs both: the harness says that the variant did not compile, and the gate refused
a program of just this variant. llk.py cuts a reason off after 400 characters, often before the variant's name, so the whole reason comes from the job's log. If several tests begin
with the same characters, all of them have to be refused.
Each variant counts once, in the first of these that fits:
  does not build    a program of it did not compile or link. The harness builds the three at the same time and shows only the first error, so a refused program can hide this: the gate
                    writes each failed build to its file `failed`. In a folder of an older gate, without that file, it is a program that GCC's variant has and LLVM's has not
  refused           the gate refused one of its programs
  not reached       GCC has the variant, and the gate has seen none of its programs. A few tests build a second variant after the first, and stop if the first is refused or does not build
  ran               the rest
So this never says that V4a passes: it says how many variants ran.
A variant is one set of up to three programs, one folder of the test harness. Several tests can use one variant.
Passes if the gate refuses nothing, every variant that was tried builds, every test that passed with GCC in the same session passed with LLVM, and no other test changed its outcome to something worse.
What a pass proves: nothing about the refused variants, nor about the tests that --quick leaves out.
"""
import argparse, collections, glob, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, f'{HERE}/../../tools/trace']
import compiler, evidence, gate_compare

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--cc', required=True)
ap.add_argument('--log', required=True)
ap.add_argument('--notes', default='')
ap.add_argument('folders', nargs=4)
a = ap.parse_args()
compiler.adopt(a.cc)
evidence.start('hw_v4a_ran', target='card')


def results(folder):
    return {x['id']: x for f in glob.glob(f'{folder}/*.jsonl') for x in map(json.loads, open(f))}


llvm, gcc, gate = results(a.folders[0]), results(a.folders[1]), a.folders[2]
all_, rows, by_test, no_verdict = set(), collections.defaultdict(set), collections.defaultdict(set), 0
for who, _, _, hit in gate_compare.verdicts(gate):
    if not who or who[0] == 'v4a':
        continue
    all_.add(who[0])
    no_verdict += 'no verdict' in hit
    for r in hit:
        rows[r].add(who[0])
    if hit:
        by_test[who[0].rsplit('/', 1)[0]].add(who[0])
not_run = set().union(*rows.values()) if rows else set()


def causes():
    """The refusals by cause, for checks/issues.yaml: the row, the two instructions and the reason without its numbers, for each test. {cause: variants}. A variant can have several."""
    got = collections.defaultdict(set)
    for who, digest, path, hit in gate_compare.verdicts(gate):
        if who and who[0] != 'v4a' and hit and 'no verdict' not in hit:
            for l in open(gate_compare.verdict_of(gate, digest, path)):
                f = l.rstrip('\n').split(' | ')
                if len(f) == 5 and f[0] in hit:
                    pair = 'any vector instruction' if f[0] == 'vector unit' else ' -> '.join(x.split()[0] for x in f[1:3] if x.strip())
                    got[who[0].rsplit('/', 1)[0] + f' | {f[0]} | {pair} | ' + re.sub(r'-?\d+', 'N', re.sub(r' at 0x.*?, (?=\d+ times in)', ', ', f[4]))].add(who[0])
    return got


def programs(folder):
    names = {gate_compare.name(l.rstrip('\n').split('\t')[3]) for l in open(f'{folder}/log')}
    return {x for x in names if x and x[0] != 'v4a'}


gccs, built, not_built = programs(a.folders[3]), programs(gate), set()
theirs, written = {v for v, _ in gccs}, os.path.exists(f'{gate}/failed')
broken = {v: f'{proc} is missing' for v, proc in sorted(gccs - built) if v in all_}
for path, _, error in (l.rstrip('\n').partition('\t') for l in (open(f'{gate}/failed') if written else ())):
    m = re.search(r'/sources/(\S+/[0-9a-f]{16})[0-9a-f]{48}/', path)
    if m:
        broken[m[1]] = f'{os.path.basename(path)}: {error}'


def begin(text):
    return re.sub(r'\s+', ' ', text.split('Error type')[0])[:380].strip()


# What the harness printed for each test that failed on the card. A test whose reason is not found here stays a failure.
why = collections.defaultdict(list)
for part in re.split(r'(?m)^(?=\u2a2f )', open(a.log, errors='replace').read())[1:]:
    m = re.search(r'/sources/(\S+/[0-9a-f]{64})/elf has no .*the variant did not compile, so it is not run', part)
    why[begin(part)].append(gate_compare.name(f'/sources/{m[1]}/elf/math.elf')[0] if m else None)


def only_refusals(file):
    log = f'{a.folders[0]}/{file.replace("/", "_")[:-3]}.log'
    errors = [l for l in open(log, errors='replace') if re.search(r'(?<!gate: )(?:fatal |\berror: )', l) and 'gate: error: refused' not in l] if os.path.exists(log) else ['no log']
    return not errors and 'gate: error: refused' in open(log, errors='replace').read()


def kind(i, x):
    """What became of a test: its outcome, or 'refused' 'does not build' or 'not reached' if that is why it failed."""
    variants = why.get(begin(x.get('reason') or ''), [None])
    late = {v for v in variants if v and v not in all_ and v not in broken and v in theirs}
    if x['outcome'] != 'failed' or not all(v in not_run or v in broken or v in late for v in variants) or late and not written and not only_refusals(i.split('::')[0]):
        return x['outcome']
    not_built.update(late)
    return 'does not build' if any(v in broken for v in variants) else 'not reached' if late else 'refused'


kinds = {i: kind(i, x) for i, x in llvm.items()}
refused, outcome = {i for i, k in kinds.items() if k in ('refused', 'not reached')}, collections.Counter(kinds.values())
fail = [f'{i}: {gcc[i]["outcome"] if i in gcc else "not there"} with GCC, {x["outcome"]} with LLVM: {(x.get("reason") or "")[:300]}' for i, x in sorted(llvm.items())
        if i not in refused and x['outcome'] != 'passed' and (i not in gcc or gcc[i]['outcome'] == 'passed')]
ran = all_ - not_run - set(broken)
stopped = not_run - set(broken)
worse = len(fail)
fail += [f'{v}: does not build. {why_not}' for v, why_not in sorted(broken.items())]
refusals = [f'refused by the gate | {c} | {len(v)} variants' for c, v in sorted(causes().items(), key=lambda x: -len(x[1]))]
missing = sorted(theirs - all_ - set(broken))      # not reached. A failed test names only the first variant that it lacks, so for some of them no test says why
if len(ran) + len(stopped) + len(broken) + len(missing) != len(theirs):
    fail.append('the four numbers do not add up to the variants that GCC has')
fail += [f'{i}: ran with GCC and not with LLVM' for i in sorted(set(gcc) - set(llvm))]
better = [i for i, x in llvm.items() if x['outcome'] == 'passed' and i in gcc and gcc[i]['outcome'] != 'passed']
print(f'V4a on the card, {len(theirs)} variants: {len(ran)} ran with LLVM. {len(stopped)} refused by the gate. {len(broken)} do not build, the gate refused {len(not_run & set(broken))} of them too. '
      f'{len(missing)} not reached, for {len(set(missing) - not_built)} of them no test says why: ' + (', '.join(missing) or 'none'))
print('refused, by row (a variant can count in several): ' + ', '.join(f'{r}: {len(v)}' for r, v in sorted(rows.items(), key=lambda x: -len(x[1]))))
print('refused, by test: ' + ', '.join(f'{t}: {len(v)}' for t, v in sorted(by_test.items(), key=lambda x: -len(x[1]))))
print(f'tests: {dict(outcome)}, with GCC {dict(collections.Counter(x["outcome"] for x in gcc.values()))}; {len(better)} pass with LLVM alone')
for x in fail[:20] + refusals:
    print('FAIL', x)
print(f'What ran {"FAIL" if fail or not ran else "PASS"}: {worse} tests are worse than with GCC, {len(broken)} variants do not build. This is not a pass of V4a')
evidence.write('hw_v4a_ran', target='card', counts={'variants': len(theirs), 'variants_run': len(ran), 'variants_refused': len(stopped), 'variants_that_do_not_build': len(broken), 'variants_not_reached': len(missing), 'programs_without_a_verdict': no_verdict, 'tests': len(set(gcc) | set(llvm)),
               'tests_refused': outcome['refused'], **{f'tests_{k.replace(" ", "_")}': v for k, v in outcome.items() if k != 'refused'}, 'tests_worse_than_gcc': worse, 'tests_better_than_gcc': len(better),
               **{f'variants_refused_{r.lower().replace("-", "_").replace(" ", "_")}': len(v) for r, v in sorted(rows.items())}}, failures=fail + refusals, ids=[], compilers={'test': (a.cc, None)},
               notes=f'{len(ran)} of {len(theirs)} variants ran. Not a pass of V4a. {a.notes}')
sys.exit(bool(fail or refusals) or not all_ - not_run)
