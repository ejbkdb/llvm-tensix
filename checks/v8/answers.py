"""Compares the files that job.py writes. Used by checks/v7/run.py and checks/v8/run.py."""
import json, statistics


def load(paths):
    return [{**json.loads(l), 'file': i} for i, p in enumerate(paths) for l in open(p)]


def same(one, two):
    """Every way in which an answer of `two`, or a repetition in `one`, differs from the first answer of `one`."""
    want, fail = {}, []
    for who, rows in (('the first side', one), ('the second side', two)):
        for x in rows:
            k = {q: x[q] for q in ('answer', 'finish', 'usage', 'logprobs')}
            w = want.setdefault(x['name'], k)
            fail += [f'{x["name"]}, {who}, file {x["file"]}, round {x["round"]}: {q} differs' for q in k if k[q] != w[q]]
    if {x['name'] for x in one} != {x['name'] for x in two}:
        fail.append('the two sides hold different prompts')
    return len(want), fail


def counts(one, two):
    """For the score: how many answers of `two` equal the first answer of `one` to the same prompt, and the same for the repetitions in `one`."""
    keys = ('answer', 'finish', 'usage', 'logprobs')
    want = {}
    for x in one:
        want.setdefault(x['name'], x)
    equal = lambda rows: sum(x['name'] in want and all(x[q] == want[x['name']][q] for q in keys) for x in rows)
    return {'answers': len(two), 'answers_equal': equal(two), 'answers_of_gcc': len(one), 'answers_of_gcc_equal': equal(one)}


def probabilities(one, two):
    """How many answers hold log probabilities. Without them, equal means equal text only: a wrong digit that never changes the best token stays unseen."""
    n = [sum(x['logprobs'] is not None for x in rows) for rows in (one, two)]
    return f'log probabilities in {n[0]} of {len(one)} and {n[1]} of {len(two)} answers'


def speed(one, two, value, better):
    """(text, slower?) for the medians of value(row) in each round and file. better: +1 if a higher value is better, -1 if a lower one is."""
    def medians(rows):
        return [statistics.median(value(x) for x in rows if (x['file'], x['round']) == k) for k in sorted({(x['file'], x['round']) for x in rows})]
    s, t = medians(one), medians(two)
    spread, a, b = max(s) - min(s), statistics.median(s), statistics.median(t)
    return f'first {a:.3f} ({", ".join(f"{x:.3f}" for x in s)}), second {b:.3f} ({", ".join(f"{x:.3f}" for x in t)}), spread of the first {spread:.3f}', better * (a - b) > spread


def paired(one, two, value, better, also=()):
    """(what was measured, faults): `two` against `one`, each prompt only against the same prompt in the same round, since the server's state repeats from start to start.

    Each start of `one` is compared with the others of `one` in the same way, and the largest difference is the limit. A prompt with another text is a fault, not left out:
    its time says nothing. also: more starts of `one` whose answers were not kept. They count only for its spread, in the rounds that they have. better: +1 if a higher value is better, -1 if a lower one is."""
    def starts(rows):
        out = {}
        for x in rows:
            out.setdefault(x['file'], {}).setdefault((x['name'], x['round']), []).append(value(x))
        return [{k: statistics.median(v) for k, v in s.items()} for _, s in sorted(out.items())]
    def ratio(s, t):      # over the prompts and rounds that both have, the median of t's median over its starts by that of s
        both = set.intersection(*(set(x) for x in s + t))
        return {k: statistics.median(x[k] for x in t) / statistics.median(x[k] for x in s) - 1 for k in both}
    s, t, text, fail = starts(one), starts(two), {}, []
    if min(len(s), len(t)) < FILES:
        return 'nothing', [f'{len(s)} starts against {len(t)}. It takes {FILES} for each side']
    if len({frozenset(x) for x in s + t}) > 1:
        return 'nothing', ['the starts do not hold the same prompts and rounds']
    for x in one:
        text.setdefault(x['name'], x['answer'])
    other = sorted({x['name'] for x in one + two if x['answer'] != text.get(x['name'])})
    if other:
        fail.append(f'another text, so its speed says nothing: {", ".join(other)}')
    own = [statistics.median(ratio(s[:i] + s[i + 1:], [x]).values()) for i, x in enumerate(s)]
    own += [statistics.median(ratio(s, [x]).values()) for x in starts(also)]
    each = ratio(s, t)
    limit, whole = max(map(abs, own)), statistics.median(each.values())
    if better * whole < -limit:
        fail.append(f'slower: {100 * whole:+.2f} %, and GCC\'s own starts differ by {100 * limit:.2f} % at most')
    order = sorted(each.items(), key=lambda x: better * x[1])
    show = ', '.join(f'{n} round {r} {100 * d:+.1f} %' for (n, r), d in order[:3])
    return f'second against first {100 * whole:+.2f} %, starts of the first against its others {", ".join(f"{100 * x:+.2f}" for x in own)} %, {len(each)} pairs, worst {show}', fail


LIMIT, FILES, ROUNDS = 0.005, 3, 4     # why these: "Speed" in checks/v8/run.py


def pace(one, two, value):
    """(what was measured, faults): the speed of `two` against `one`, for files made in turn. value(row) is a rate.

    The first round of a file does not count: it ran slower. Each prompt gives one ratio, of its medians over the counted rounds, and the result is the median
    over the prompts. A slow stretch of the machine then moves neither much. `one` is judged against itself first, its odd rounds against its even ones."""
    def rates(rows):
        out = {}
        for x in rows:
            if x['round']:
                out.setdefault((x['file'], x['round']), {})[x['name']] = value(x)
        return [out[k] for k in sorted(out)]
    ratio = lambda s, t: statistics.median(statistics.median(r[n] for r in t) / statistics.median(r[n] for r in s) for n in s[0]) - 1
    s, t, fail = rates(one), rates(two), []
    for who, rows, counted in (('first', one, s), ('second', two, t)):
        if len({x['file'] for x in rows}) < FILES or len(counted) < FILES * (ROUNDS - 1):
            fail.append(f'the {who} side has {len({x["file"] for x in rows})} runs and {len(counted)} counted rounds. It takes {FILES} runs of {ROUNDS} rounds')
    if fail:
        return 'nothing', fail
    own, other = ratio(s[::2], s[1::2]), ratio(s, t)
    if abs(own) > LIMIT:
        fail.append(f'the first side differs from itself by {100 * own:+.2f} %, so these runs cannot show {100 * LIMIT} %. Repeat them on a quiet machine')
    if other < -LIMIT:
        fail.append(f'the second side is slower: {100 * other:+.2f} %')
    return f'second against first {100 * other:+.2f} %, first against itself {100 * own:+.2f} %, limit {100 * LIMIT} %', fail
