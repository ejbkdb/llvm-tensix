#!/usr/bin/env python3
"""Pairs with the vector and matrix units in spec/hazards.md, and with the source register banks: what goes wrong without the wait?

  vector.py [--card] [--rows HAZ-001,...]     on the card: checks/hw/card run --name vector --kind v3 -- checks/hw/hazards/vector.py --card

pairs.py describes the pairs and writes one program for each. A program runs a pair three ways with the same input: far apart, without the
first instruction, and at the distance to try. It counts the lanes in which the last differs from the first, 2,000 tries for each distance,
once pushed by the processor and once from the replay buffer, which issues one instruction in each cycle.

What a pass proves: with the distance that the row asks for, the result was the one of the pair far apart, in every lane.
What it does not prove: that the wait is unnecessary where nothing was seen without it. On the simulator, which does not model hazards
(FND-005), a pass shows that the programs compare correctly. It lacks some of the instructions, and it
stops at HAZ-060 and HAZ-061, whose rule it does check: those programs are listed as not run.
Covers: HAZ-001 HAZ-002 HAZ-003 HAZ-004 HAZ-005 HAZ-006 HAZ-007 HAZ-008 HAZ-009 HAZ-010 HAZ-011 HAZ-012 HAZ-013 HAZ-014 HAZ-015 HAZ-016
Covers: HAZ-017 HAZ-020 HAZ-022 HAZ-023 HAZ-024 HAZ-025 HAZ-026 HAZ-027 HAZ-028 HAZ-029 HAZ-047 HAZ-048 HAZ-060 HAZ-061
Covers: HAZ-040 HAZ-041 HAZ-042 HAZ-043 HAZ-044 HAZ-045 HAZ-046 HAZ-063 HAZ-064 HAZ-066 HAZ-068 HAZ-069 HAZ-089 HAZ-095 HAZ-096
"""
import argparse, os, re, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../../..')
sys.path[:0] = [HERE, f'{HERE}/..', f'{ROOT}/tools/trace']
import evidence, pairs, results

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--card', action='store_true')
ap.add_argument('--rows')
ap.add_argument('--name', help='only pairs whose name matches this pattern')
ap.add_argument('--gap', help='only this distance: nothing, "3 NOP", STALLWAIT')
a = ap.parse_args()
target = 'card' if a.card else 'simulator'
evidence.start('hazards_vector', target=target)
W = tempfile.mkdtemp(prefix='hazards-', dir=os.environ['OUT'])
P = [p for p in pairs.P if (not a.rows or p['row'] in a.rows.split(',')) and (not a.name or re.search(a.name, p['name']))]
if a.gap:       # one distance only, to see which one leaves something behind
    P = [{**p, 'gaps': [g for g in p['gaps'] if g[0] == a.gap]} for p in P]
if not P or not all(p['gaps'] for p in P):
    sys.exit('no such pair or distance')
for i, p in enumerate(P):
    with open(f'{W}/p{i:02}.cc', 'w') as f:
        f.write(pairs.program(p, HERE))
got, missing = results.run(W, target, W)
fail, ran = [], set()
counts = {'pairs': 0, 'pairs_not_run': 0, 'cases': 0, 'cases_with_the_wait': 0, 'cases_without_it_that_went_wrong': 0}
for i, p in enumerate(P):
    print(f'{p["row"]}  {p["name"]}')
    why = missing.get((f'p{i:02}', 'ref'))
    if why:
        counts['pairs_not_run'] += 1
        print(f'    not run: {why[5:160]}')
        if a.card or not re.search('UnsupportedFunctionality|UntestedFunctionality|NonContractualBehavior|UndefinedBehavior', why):
            fail.append(f'{p["row"]}: {p["name"]}: {why[:300]}')
        continue
    counts['pairs'] += 1
    ran.add(p['row'])
    for k, (how, gap, enough) in enumerate(pairs.cases(p)):
        wrong, old, can = (sum(int(got[f'p{i:02}', s][0][32 + 3 * k + j].sum()) for s in ('ref', 'test')) for j in range(3))
        lanes = sum(1 for s in ('ref', 'test') if (f'p{i:02}', s) in got) * (2000 if a.card else 2) * 32 * len(p['results'])
        counts['cases'] += 1
        counts['cases_with_the_wait'] += enough
        counts['cases_without_it_that_went_wrong'] += bool(wrong and not enough)
        print(f'    {how:9} {gap + " between":18} {"with the wait" if enough else "without":14}' +
              (f'WRONG in {wrong} of {lanes} lanes, {old} of them as if the {p["drop"]} had not run' if wrong else f'right in {lanes} lanes') +
              f'; the {p["drop"]} instruction matters in {can}')
        if enough and wrong:
            fail.append(f'{p["row"]}: {p["name"]}: {how}, {gap} between: {wrong} of {can} lanes wrong with the wait')
        shows = len(p['results']) - p['still']           # with one result fewer than that, can would be at most this share of the lanes
        if can <= lanes * (shows - 1) / len(p['results']):
            fail.append(f'{p["row"]}: {p["name"]}: {how}, {gap} between: a difference can show in {can} of {lanes} lanes only, so at least one result shows nothing')
for x in fail:
    print('FAIL', x)
print(f'Vector hazards {"FAIL" if fail else "PASS"}: {counts}, {target}')
evidence.write('hazards_vector', target=target, seed=1, counts=counts, failures=fail, ids=sorted(ran),
               compilers={'reference': ('/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++', [x[2] for x in got.values()])})
shutil.rmtree(W)
sys.exit(bool(fail))
