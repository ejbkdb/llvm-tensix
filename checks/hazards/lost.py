#!/usr/bin/env python3
"""Does the checker keep every finding, but for those that a rule about impossible ways takes away? This names the rule for each one that is gone.

  lost.py [--jobs N] [--before FILE] [--list FILE] [--pick N] <elf or folder>...

Three rules of program.py leave out ways, and a mistake in one hides a missing wait without a word. So each program is judged with them and without them. A pair that is only there without them is lost, and gets the first of these
reasons that holds:

  dead code      one of the two instructions is reached without the rules and not with them: only the other side of a branch with two known registers leads there
  known branch   both are reached, but every way from one to the other needs such a branch to go to its other side, or uses what dead code puts into a MOP or a slot of a recording
  one condition  it needs a length of a recording together with code that the same comparison rules out (Program._decided)
  turns          it needs a loop that records to be left before its last turn, or another branch while recording to go to a side that the registers rule out there (Program._ways)
  several        each of two or three of these rules alone takes it away
  together       only two or three of them together take it away

Another step adds ways: Program._through_pointers. A step that adds ways may never remove one. So for each program, with it and without it, there are three comparisons: every instruction that was reached is still reached, no jump is unread
that was read, and no pair is gone. One that fails ends the run as FAIL.

--before FILE  results.jsonl of an earlier version of the checker over the same programs (kernels.py --out). Then each pair that this version had and that is gone now needs a reason from above, and no program may have
               more unread jumps than it had. Otherwise FAIL. This finds what a change took away that nobody thought of as a rule.
--list FILE    writes every lost pair as a line of JSON
--pick N       shows N lost pairs of each reason, the certain ones apart, chosen by SEED, for reading by hand. With each stand the branches that bring it back if they alone are followed both ways.

What it does not prove: that a rule is right. It only says which one took a pair away. test_ways.py tries the rules on random programs, and the picked pairs are read in the machine code.
"""
import argparse, collections, glob, json, os, random, sys, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kernels
import pool
from program import Program

EVERY = frozenset(['every'])
JUMPS = 'indirect jumps'


def judge(path, both_ways=frozenset(), combine=False, turns=True, pointers=True):
    Program.both_ways, Program.combine, Program.count_turns, Program.pointers = both_ways, combine, turns, pointers
    prog, found, _ = kernels.read(path)
    pairs = {}
    for f in found:
        k = f.haz, f.first.addr, f.second.addr
        if k not in pairs or f.certain:
            pairs[k] = f.certain, f.first.text(), f.second.text()
    return prog, pairs


def reached(prog):
    return {prog.real.get(a, a) for a in prog.state}


def unread(prog):
    return {a for what, a in prog.counted if what == JUMPS}


def lost(path):
    """(path, lost pairs, what the step that adds ways removed, pairs now, unread jumps now)"""
    prog, now = judge(path)
    removed = []
    if prog.second:
        off, pairs = judge(path, pointers=False)
        removed += [f'{a:#x} is not reached any more' for a in sorted(reached(off) - reached(prog))]
        removed += [f'the jump at {a:#x} is not read any more' for a in sorted(unread(prog) - unread(off))]
        removed += [f'{k[0]} {k[1]:#x} -> {k[2]:#x} is gone' for k in sorted(set(pairs) - set(now))]
    out = []
    before = judge(path, EVERY, True, False)[1]
    gone = {k: v for k, v in before.items() if k not in now}
    if gone:
        live = reached(prog)
        without = {'known branch': judge(path, EVERY)[1], 'one condition': judge(path, combine=True)[1], 'turns': judge(path, turns=False)[1]}
        for k, (certain, x, y) in sorted(gone.items()):
            back = [w for w, pairs in without.items() if k in pairs]                         # it is back without this rule alone
            dead = [a for a in k[1:] if a not in live]
            why = 'dead code' if dead else 'several' if not back else back[0] if len(back) == 1 else 'together'
            out.append(dict(path=path, row=k[0], first=hex(k[1]), second=hex(k[2]), texts=[x, y], certain=certain, why=why, dead=[hex(a) for a in dead]))
    return path, out, removed, {(k[0], k[1], k[2]) for k in now}, prog.limits[JUMPS]


def safe(path):
    try:
        return lost(path)
    except Exception:
        return path, [], ['cannot be judged: ' + traceback.format_exc()[-600:]], None, 0


def branches(x):
    """The branches that bring the pair back, each followed both ways alone. None does if it takes several."""
    prog = judge(x['path'])[0]
    k = x['row'], int(x['first'], 16), int(x['second'], 16)
    return dict(x, branches=[hex(b) for b in sorted(prog.one_way) if k in judge(x['path'], frozenset([b]))[1]])


if __name__ == '__main__':
    p = argparse.ArgumentParser(usage=__doc__)
    p.add_argument('--jobs', type=int, default=int(os.environ.get('JOBS') or os.cpu_count()))
    p.add_argument('--pick', type=int, default=0)
    p.add_argument('--list')
    p.add_argument('--before')
    p.add_argument('paths', nargs='+')
    a = p.parse_args()
    files = [f for x in a.paths for f in (sorted(glob.glob(f'{x}/**/*.elf', recursive=True)) if os.path.isdir(x) else [x])]
    old = {}
    for l in open(a.before) if a.before else ():
        path, found, limits, _ = json.loads(l)
        if found is not None:
            old[path] = {(f['id'], *f['addr']): f['certain'] for f in sorted(found, key=lambda f: f['certain'])}, limits.get(JUMPS, 0)
    count, wrong, programs, listed, compared = collections.Counter(), [], 0, [], 0
    with open(a.list or os.devnull, 'w') as out:
        for _, (path, pairs, removed, now, jumps) in pool.each(safe, files, a.jobs):
            wrong += [f'{path}: {r}' for r in removed]
            named = {(x['row'], int(x['first'], 16), int(x['second'], 16)) for x in pairs}
            if now is not None and path in old:
                compared += 1
                had, before = old[path]
                wrong += [f'{path}: {k[0]} {k[1]:#x} -> {k[2]:#x}, {"certain" if had[k] else "possible"}: gone, and no rule took it away' for k in sorted(set(had) - now - named)]
                wrong += [f'{path}: {jumps} unread jumps, {before} before'] * (jumps > before)
            for x in pairs:
                count[x['why'], 'certain' if x['certain'] else 'possible'] += 1
                out.write(json.dumps(x) + '\n')
            programs += bool(pairs)
            listed += pairs if a.pick else []
    print(f'lost: {len(files)} programs, {sum(count.values())} pairs lost in {programs}' + ''.join(f'; {w}, {c}: {n}' for (w, c), n in sorted(count.items())))
    if a.before:
        print(f'lost: {compared} programs compared with the earlier version')
        wrong += [f'{len(files) - compared} programs are not in {os.path.basename(a.before)}'] * (compared < len(files))
    listed.sort(key=lambda x: (x['path'], x['row'], x['first'], x['second']))          # they come as they finish, and the same seed has to pick the same ones
    rng = random.Random(int(os.environ.get('SEED') or 1))
    picked = [x for w in sorted(count) for s in [[x for x in listed if (x['why'], 'certain' if x['certain'] else 'possible') == w]] for x in rng.sample(s, min(a.pick, len(s)))]
    for _, x in sorted(pool.each(branches, picked, a.jobs), key=lambda r: r[0]):
        print(json.dumps(x))
    print('\n'.join(f'    {w}' for w in wrong[:40]))
    if wrong or not files:
        sys.exit(f'lost FAIL: {len(wrong)}')
    print('lost PASS')
