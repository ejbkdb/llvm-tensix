"""The rule by which V4a judges a run. Each target has its own list of the tests that do not pass with GCC there:

  simulator  checks/v4/expected/llk.tsv         recorded by llk.py --record
  card       checks/hw/expected/llk-card.tsv    recorded by HW from a full run (checks/hw/v4a.py baseline)

One must never stand in for the other: the simulator lacks instructions that the card has, so its failures would excuse a broken compiler on the
card (FND-037). Every test that is not in the target's list must pass, and one that is must end in the same way as with GCC.
"""
import collections, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
LISTS = {'simulator': f'{HERE}/expected/llk.tsv', 'card': f'{HERE}/../hw/expected/llk-card.tsv'}
COUNTS = f'{HERE}/expected/llk-count.tsv'
LACKS = re.compile(r'\bUn(supported|implemented)Functionality\b')      # the simulator's own words for what it cannot do
QUICK = 24  # tests per file in the quick mode


def rows(path):
    with open(path) as f:
        return [l.rstrip('\n').split('\t') for l in f]


def kind(outcome, reason):
    """How a test ended. pytest calls a test that failed as its authors expect "skipped" too. Only the reason tells it from a real skip.
    A program that does not build is an end of its own: many tests fail on the simulator with GCC, and a program of LLVM's that does not even link was
    taken for one of them (topk_xl, 2026-12-28, too large for its memory)."""
    if outcome == 'failed' and reason.startswith('does not build'):
        return 'does not build'
    if outcome != 'skipped' or reason.startswith('Skipped:'):
        return outcome
    return 'not run' if '[NOTRUN]' in reason else 'failed as expected'


def known(target):
    return {i: kind(outcome, reason) for i, outcome, reason in rows(LISTS[target])}


def counts():
    return {f: int(n) for f, n in rows(COUNTS)}


def judge(results, files, known, counts, quick, clang, card):
    """results: id -> {'outcome', 'reason'}. Returns the failures, and the tests that get further than with GCC: they pass although they do not with GCC, or
    LLVM's program builds where GCC's does not, and then the simulator stops because it lacks something. On the card such a stop is a failure.

    Getting further is no failure, but somebody should look at it. Only GCC on the simulator must repeat its list exactly: the simulator gives the
    same answer each time, so a new pass there means that something else has changed. On the card a result can depend on what ran before."""
    fail, better = [], []
    for i, r in sorted(results.items()):
        got, want = kind(r['outcome'], r.get('reason') or ''), known.get(i, 'passed')
        if got == want:
            continue
        if got == 'passed' and (clang or card):
            better.append(f'{i}: passes, GCC {want}')
        elif want == 'does not build' and got == 'failed' and clang and not card and LACKS.search(r.get('reason') or ''):
            better.append(f'{i}: builds, GCC\'s does not, and then the simulator stops: {r["reason"][:200]}')
        else:
            fail.append(f'{i}: {got}, GCC {want}: {(r.get("reason") or "")[:300]}')
    ran = collections.Counter(i.split('::')[0] for i in results)
    for f in files:
        want = min(quick, counts.get(f, 0)) if quick else counts.get(f, 0)
        if ran[f] != want:
            gone = [] if quick else [i for i in known if i.split('::')[0] == f and i not in results]
            fail.append(f'{f}: {ran[f]} tests ran, expected {want}' + (f'. Missing: {gone[0]}' if gone else ''))
    return fail, better
