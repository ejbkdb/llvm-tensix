#!/usr/bin/env python3
"""T1's random programs and T1's cases of GCC faults on the card, judged by what each program means.

  generated.py --profile card --count 1000 --seed 41
  generated.py --found setman_constant ...

Profile `card` holds the instruction modes that the simulator lacks, so lang.py's idea of them has never met a chip. Both sides are GCC. A program
fails if its result is not what lang.py says, in a lane where that is defined. For --found, a case is shown if GCC gives a wrong result
and the variant with the same meaning a right one.
What a pass proves: lang.py's meaning of these modes is the chip's, for the inputs tried. What it does not prove: anything about LLVM.
On the card: checks/hw/card run --name generated --first 400 -v <work/ref/isa-docs>:/ref/isa-docs:ro -- checks/hw/generated.py ...
lang.py reads tables from the documents. Runs through T1's batch.py, whose only command is given `--card` here, for it has no option for it.
"""
import argparse, collections, itertools, os, subprocess, sys, types
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [f'{HERE}/../v3/gen', f'{HERE}/../lib', f'{HERE}/../../tools/trace']
import batch, cardstate, evidence, found, gen, lang

batch.subprocess = types.SimpleNamespace(run=lambda cmd, **kw: subprocess.run(cmd + ['--card'], **kw))
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--profile', default='card', choices=gen.PROFILES)
ap.add_argument('--count', type=int, default=1000)
ap.add_argument('--seed', type=int, default=1)
ap.add_argument('--found', nargs='+', choices=found.CASES)
a = ap.parse_args()
cardstate.refuse_if_held()
evidence.start('generated', target='card')
fail, counts = [], collections.Counter()
if a.found:
    x = np.random.default_rng(1).integers(-5, 6, (32, 32)).astype(np.int32)     # found.py's input
    x[0, :8] = np.array([1.5, -2.25, 100, -0.1, 3e9, 1e-9, 7, -1], np.float32).view(np.int32)
    x = x.view(np.uint32)
    programs = [(f'found_{n}{t}', p, x) for n in a.found for t, p in (('', found.CASES[n][3]), ('_variant', found.CASES[n][4])) if p]
else:
    programs = [batch.make(n) for n in itertools.islice(gen.names(a.profile, None, a.seed, (1, 8), 6), a.count)]
o = batch.Options(meaning=bool(a.found))
used = collections.defaultdict(collections.Counter)
objects = []
with batch.Folder() as work:
    res = batch.v3(programs, o, work, seed=a.seed)
    for name, body, x in programs:
        verdict, text, rules = batch.judge(body, x, res[name], o)
        counts[verdict] += 1
        if rules and not a.found:       # a late write can look like a merge: see late/word.py
            counts['accepted_by_a_merge_rule'] += 1
            print(f'{name}: accepted only as a merge, {", ".join(rules)}')
        if verdict in ('same', 'merging') and not a.found:
            continue
        print(f'{name}: {verdict} {text}')
        if a.found:
            if (verdict == 'test wrong') == name.endswith('_variant'):
                fail.append(f'{name}: {verdict} {text}')
        elif verdict != 'refused':
            fail.append(f'{name}: {verdict} {text}')
            print('   operations: ' + ' '.join(sorted(lang.ops(body))) if hasattr(lang, 'ops') else '')
    compilers = {'reference': (batch.GXX, [q.obj['ref'] for q in res.values() if q.dst])}
    print(f'Generated {"FAIL" if fail else "PASS"}: {dict(counts)} of {len(programs)} programs, profile {a.found or a.profile}, seed {a.seed}, card')
    evidence.write('generated', target='card', seed=a.seed, counts=dict(counts), failures=fail, ids=['FND-035'] if a.found else [], compilers=compilers)
sys.exit(bool(fail))
