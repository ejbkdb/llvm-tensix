#!/usr/bin/env python3
"""Are the wrong programs of a card run of the generator explained by the late write, all of them and only them?

  predict.py LOG      LOG: output of checks/hw/generated.py --profile .. --count .. --seed .. --card. About a minute, without the card.

Builds the same programs again and runs each on the mask model as it is and on late.py. late.py must name exactly the programs that the
card got wrong, with the word that the card gave in the lane that the log names. It passes if that holds for every program of the run.
What it does not prove: anything about programs that GCC refused, or about the lanes of a wrong program that the log does not name.
Covers: HAZ-007 HAZ-008 HAZ-009
"""
import collections, itertools, os, re, sys
from concurrent.futures import ProcessPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../../..')
sys.path[:0] = [HERE, f'{ROOT}/checks/v3/gen', f'{ROOT}/checks/masks', f'{ROOT}/tools/trace']
import batch, evidence, gen, late, model


def judge(job):
    name, path, dst = job
    try:
        a, b = model.run(path, dst), late.run(path, dst)
    except (model.Fault, model.Unknown) as e:
        return name, str(e), 0, None
    return name, b.pairs, int((a.dst[:64] != b.dst[:64]).sum()), b.dst[:64]


if __name__ == '__main__':
    log = open(sys.argv[1]).read()
    count, profile, seed = re.search(r'^Generated .* of (\d+) programs, profile (\w+), seed (\d+), card', log, re.M).groups()
    evidence.start('late_predict', target='none')
    wrong = {m[0]: m[1:] for m in re.findall(r'^(\w+): both wrong both give dst_reg\[(\d+)\] lane (\d+): (\w+), not', log, re.M)}
    assert len(wrong) == len(re.findall(r'^\w+: both wrong', log, re.M)), 'a line of the log was not understood'
    refused = set(re.findall(r'^(\w+): refused', log, re.M))
    names = [n for n in itertools.islice(gen.names(profile, None, int(seed), (1, 8), 6), int(count))]
    fail, c, rows = [], collections.Counter(programs=0, wrong_on_the_card=len(wrong)), collections.Counter()
    with batch.Folder() as w:
        # The run's seed and its full list, refused programs included: V3 draws what the registers start with from both.
        r = batch.v3([batch.make(n) for n in names], batch.Options(), w, seed=int(seed))
        names = [n for n in names if n not in refused]
        c['programs'] = len(names)
        with ProcessPoolExecutor(16) as pool:
            for n, pairs, lanes, dst in pool.map(judge, [(n, r[n].obj['ref'], r[n].wrote) for n in names]):
                if dst is None:
                    fail.append(f'{n}: the model cannot run it: {pairs}')
                    continue
                c['with_a_pair'] += bool(pairs)
                rows.update(pairs if lanes else {})
                if bool(lanes) != (n in wrong):
                    fail.append(f'{n}: the model says {"wrong" if lanes else "right"}, the card says the opposite. Pairs: {pairs}')
                elif lanes:
                    v, l, word = wrong[n]
                    if f'{dst[int(v), int(l)]:08x}' != word:
                        fail.append(f'{n}: dst_reg[{v}] lane {l} is {dst[int(v), int(l)]:08x} in the model and {word} on the card')
                    else:
                        c['word_as_predicted'] += 1
    for f in fail:
        print('FAIL', f)
    print('pairs in the wrong programs:', dict(sorted(rows.items())))
    print(f'Prediction {"FAIL" if fail else "PASS"}: {dict(c)}, profile {profile}, seed {seed}, {os.path.basename(sys.argv[1])}')
    evidence.write('late_predict', target='none', seed=int(seed), counts=dict(c), failures=fail, ids=['HAZ-007', 'HAZ-008', 'HAZ-009'],
                   notes='card run: ' + os.path.basename(sys.argv[1]))
    sys.exit(bool(fail))
