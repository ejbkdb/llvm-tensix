#!/usr/bin/env python3
"""Lists every missing wait of spec/hazards.md in a finished binary. This is the judge of LLVM's hazard pass (B6).

  check.py [--certain] [--json FILE] [--rows HAZ-001,...] ELF...

What it does: for each program, finds each pair of instructions that a row of hazards.md forbids to follow each other so closely, along any
path: branches, loops, calls, MOP and REPLAY included. It prints one line per pair, with addresses, and exits with 1 if there is any.
  certain    the row decides on the instruction words, both words are known, and the way between them does not use the mark below.
  possible   the row also depends on Dst rows, configuration, timing or another thread. It means: nothing in this program orders the two.
"contents taken one by one" behind a possible pair: the way needs contents of several places of the replay buffer or a MOP that were each looked
up on their own, so nobody has shown that the program ever has them together. With that knowledge the pair could be certain, or no pair at all.
"nothing is seen to play the recording" behind a pair: a MOP or a word that cannot be read may play it, or another program, or nobody. It is judged as if it were
played once from the first instruction to the last. The pair is certain as anywhere else, but only if all of the recording is known.
"anything" as one half: the first or the last instruction of such a recording, which needs a wait if a certain instruction is its neighbour outside. That is asked for
late results only (HAZ-001 to HAZ-017). It is possible, never certain. Behind a late writer the reader decides on the row, so the pair is filed under HAZ-001.
"issued only if a recording is the shorter one": a program chooses how much it records, and on another way the same instruction is recorded. The length and the code are
chosen by the same condition as a rule, and the checker does not compare conditions, so the way may be impossible. Such a pair is possible, never certain.
--certain leaves the possible ones out. ELF can be an executable or an object file.
What it relies on: rules.py and macro.py for the rows, program.py for the instruction stream, spec/instructions.yaml for the instructions.
What it leaves out: other threads, and what the lines starting with "limit" say. A path that can never run is followed as well.
"""
import argparse, collections, heapq, itertools, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import macro
from program import Program
from rules import RULES, block_mask, fills_gap, late_read, reads_bank, unseen_read, waits_for

BANK = ('srca_bank', 'srcb_bank')


class Finding:
    """alone: each way found needs a step into, out of or between contents that were taken one by one (Node.choice). Then the pair is not certain.
    unplayed: it was found only in a recording that nothing is seen to play (Node.recorded). Then it is certain only if all of the recording is known.
    edge: and one half is whatever stands in front of that recording or behind it.
    short: a half is issued only if a recording is shorter than on another way (Node.short). Then the pair is not certain."""
    def __init__(self, haz, certain, first, second, wait, text='', alone=False):
        self.haz, self.first, self.second, self.wait, self.alone = haz, first, second, wait, alone
        self.unplayed, self.edge = bool(first.recorded), 'edge' in (first.kind, second.kind)
        self.short = first.short or second.short
        self.certain = certain and not alone and not self.edge and not self.short and first.recorded in (None, 'whole')
        self.text = '; '.join(filter(None, (text, alone and 'contents taken one by one', self.edge and 'only what is outside the recording decides',
                                            self.unplayed and 'nothing is seen to play the recording', self.short and 'issued only if a recording is the shorter one')))

    def rank(self):
        """Of two findings of one pair the higher one stays."""
        return self.certain, not self.unplayed, not self.alone

    def key(self):
        return self.haz, self.first.addr, self.second.addr

    def line(self):
        return (f'{self.haz} {"certain " if self.certain else "possible"} {self.first.addr:#x} {self.first.text()}  ->  {self.second.addr:#x} '
                f'{self.second.text()}{"  [" + self.text + "]" if self.text else ""}  needs {self.wait}')


def owned(prog, unpacker, wait):
    """Nodes that a path reaches while the matrix unit is not known to own the bank of SrcA (0) or SrcB (1)."""
    def change(n, s):
        known, armed = s
        if n.kind != 'tt':
            return s
        w = n.tt
        if armed and (w.block & armed or armed == 0x1ff):
            known, armed = True, 0
        if w.name == 'STALLWAIT' and waits_for(w, wait):
            armed |= block_mask(w)
        if reads_bank([unpacker], w):
            known = True
        return (False if BANK[unpacker] in w.writes else known), armed

    def before(n, s):         # what the instruction itself waited for counts
        w = n.tt
        return s[0] or bool(s[1] and (w.block & s[1] or s[1] == 0x1ff))
    wanted = {n for n in prog.issued if n.kind == 'tt'}
    return {n for n, states in prog.explore((False, 0), change, wanted.__contains__).items() if not all(before(n, s) for s in states)}


class Authors:
    """Who chose each instruction, for a caller that wants to know. Without it a walk stops at the first pair on a path: there somebody has to put
    a wait, and that helps all later ones. But if the programmer wrote both halves, nobody does, and a pair of the compiler behind it would stay
    hidden. With it the walk goes on past such a pair."""

    def blameless(self, haz, first, second):
        """Whether the pair is no fault of the compiler, so that later ones matter."""
        raise NotImplementedError

    def hides(self, haz, first, again):
        """Whether every fault of the compiler that `first` has with a later instruction is one of `again` too, which starts the same danger anew.
        It has to compare ranks: of any two instructions one hides the other, and what hides b hides all that b hides. follow() relies on it."""
        raise NotImplementedError


def suspects(prog, rule, starts, data, authors=None):
    """The groups in `starts` that can have a pair, in their order. A group is nodes with the same address and word, and all of them begin the same danger with the same data. A replay buffer issues one instruction from
    hundreds of places, and all of them lead through the same code. So the paths behind all of them are walked at once. Such a walk covers every path that a walk from
    one of them takes, with no more instructions between, so if it meets no second instruction, none of them has a pair. If it does, each half is asked again."""
    if len(starts) == 1:
        return starts
    if not follow(prog, rule, [n for group in starts for n in group], data, None, authors):
        return []
    half = len(starts) // 2
    return suspects(prog, rule, starts[:half], data, authors) + suspects(prog, rule, starts[half:], data, authors)


def follow(prog, rule, starts, data, report, authors=None):
    """Walk every path behind the nodes `starts` until the danger ends, and report each pair. With `report` they have one address and one word: a finding is known
    by these, so one walk from all of them finds what a walk from each would. Without it they can be any that begin the same danger with the same data: then it
    returns whether there is any pair, and stops at the first. report(rule, first, second, alone): alone as in Finding."""
    limit = rule.within
    cond = rule.waits(data)
    # The start that is hidden last. What hides it hides them all. Asking each of thousands of starts at each step took hours for one program.
    top = starts[0]
    for n in starts[1:] if authors else ():
        if authors.hides(rule.haz, top, n):
            top = n

    def visit(m, state, dist, alone):
        armed, aux = state
        if limit is not None and dist > limit or rule.cycles and dist >= rule.cycles:
            return None
        if m.kind == 'sync' and rule.sync:
            return None
        if m.kind == 'tt' and armed and (m.tt.block & armed or armed == 0x1ff):
            return None
        if rule.second(data, m, aux):
            if not report:
                return FOUND
            a = aux if rule.haz in ('HAZ-046', 'HAZ-048', 'HAZ-049') and aux else starts[0]
            report(rule, a, m, alone)
            if not authors or not authors.blameless(rule.haz, a, m):
                return None
        if rule.ends and rule.ends(data, m, aux):
            return None
        if m.kind in ('tt', 'store') and not rule.cycles and rule.haz not in ('HAZ-046', 'HAZ-048', 'HAZ-049') and rule.first(m) == data and data is not None \
                and (not authors or authors.hides(rule.haz, top, m)):
            return None                                         # the danger starts again there
        if rule.keep:
            aux = rule.keep(data, m, aux)
        if m.kind == 'tt':
            if m.tt.name == 'STALLWAIT' and cond and waits_for(m.tt, cond):
                armed |= block_mask(m.tt)
            return (armed, aux), m.tt.counts
        return (armed, aux), 0
    return walk(prog, [(n, (0, rule.keep(data, n, None) if rule.haz == 'HAZ-046' else None)) for n in starts], visit,
                marks=bool(report), counted=limit is not None or bool(rule.cycles))


FOUND = object()


def walk(prog, starts, visit, marks, counted):
    """Follows every way behind the nodes of `starts`, a list of (node, state). visit(node, state, distance, alone) returns None if the way ends there, FOUND to stop the walk,
    which then returns True, or the new state and how many instructions the node adds to the distance. alone: only a way that nobody has shown leads there (Node.choice).
    That is followed only with `marks`. counted: the distance matters.

    What a function does depends on the state at its entry and not on who called it. So it is followed once for each such state, and what it returns with is handed to each caller.
    To remember the calls on the way instead takes a state for each chain of calls: in tt-lab's batch_mtp 36,240 chains lead to 16,120 nodes. That was 607,947 states for one
    question about one row, and the program was not finished after 45 minutes. A function in which a walk starts returns to all its callers.
    With the distance counted, the nearest place comes first. So the first way into a function in some state is the shortest one, and a longer one finds nothing more in it."""
    ready, order, seen = [] if counted else collections.deque(), itertools.count(), set()
    first, callers, exits = {}, collections.defaultdict(list), collections.defaultdict(dict)      # by (entry, state and alone there): the distance there, (return site,
                                                                # the caller's own entry, distance at the call), {(ret, state, alone): distance from the entry}

    def reach(dist, *there):
        if counted:
            heapq.heappush(ready, (dist, next(order), there))
        else:
            ready.append((0, 0, there))

    def leave(end, state, alone, length, back):
        site, outer, dist = back
        reach(dist + length, site, state, outer, alone or marks and end.choice != site.choice)

    def go(n, state, entry, alone, dist):
        """On from node n in the function entered by `entry`, or None if that is not known."""
        if n.kind == 'call' and n.ret:
            for m in n.succ:
                inner = m, state, alone or marks and n.choice != m.choice
                back = n.ret, entry, dist
                callers[inner].append(back)
                if inner not in first:
                    first[inner] = dist
                    reach(dist, m, state, inner, inner[2])
                for end, length in exits[inner].items():
                    leave(*end, length, back)
        elif n.kind == 'ret' and entry:
            if (n, state, alone) not in exits[entry]:
                exits[entry][n, state, alone] = dist - first[entry]
                for back in callers[entry]:
                    leave(n, state, alone, dist - first[entry], back)
        else:
            for m in prog.return_sites(n) if n.kind == 'ret' else n.succ:
                reach(dist + n.weight.get(id(m), 0), m, state, entry, alone or marks and n.choice != m.choice)

    for n, state in starts:
        go(n, state, None, False, 0)
    while ready:
        dist, _, there = heapq.heappop(ready) if counted else ready.popleft()
        n, state, entry, alone = there
        # A way that is not shown does not cover one that is. The other way round it does.
        if there in seen or (n, state, entry, False) in seen:
            continue
        seen.add(there)
        new = visit(n, state, dist, alone)
        if new is FOUND:
            return True
        if new:
            go(n, new[0], entry, alone, dist + new[1])
    return False


def check(path, rows=None, authors=None):
    """path: an ELF file, or a Program that is read already. authors: called with the program, returns its Authors."""
    prog, found = path if isinstance(path, Program) else Program(path), {}
    authors = authors and authors(prog)

    def add(haz, certain, first, second, wait, text='', alone=False):
        if rows and haz not in rows:
            return
        f = Finding(haz, certain, first, second, wait, text, alone)
        # One MOP or one push can issue one of several words. Each is a pair of its own: otherwise chance decides which of them is named.
        key = f.key() + tuple(x.tt and (x.tt.mask, x.tt.value) for x in (first, second))
        old = found.get(key)
        # A store can go to one of several places, each a node of its own. Of findings that only differ in that the text decides, and not the order of a set.
        if not old or f.rank() > old.rank() or f.rank() == old.rank() and (f.first, f.second) != (old.first, old.second) and f.line() < old.line():
            found[key] = f
    macro.check(prog, lambda haz, a, b, text, wait: add(haz, False, a, b, wait, text))
    exposed, dangers, late = {}, collections.defaultdict(list), collections.defaultdict(list)
    for n in prog.issued:
        if n.kind == 'tt' and n.tt.late:
            late[n.addr, n.tt.mask, n.tt.value, n.recorded, n.short].append(n)
    for group in late.values():                                 # the next instruction of the vector unit alone decides. One walk for one address and word, as in follow()
        n = group[0]

        def visit(m, sure, _, alone):
            if m.kind == 'tt' and fills_gap(m.tt):
                r = late_read(n.tt, m.tt)
                if r:
                    add(r[0], r[1] and sure, n, m, '1 vector instruction, or STALLWAIT B8, C11', alone=alone)
                return None
            if m.kind == 'edge':
                add('HAZ-001', False, n, m, '1 vector instruction, or STALLWAIT B8, C11', alone=alone)
                return None
            # An instruction whose word is not known may be of the vector unit.
            return sure and not (m.kind == 'tt' and not m.tt.insn), 0
        walk(prog, [(x, True) for x in group], visit, marks=True, counted=False)
    for n in prog.issued:
        seen, work = set(), [n] if n.kind == 'edge' else []      # the other edge: the first instruction of the vector unit reads what is written before the recording
        while work:
            m = work.pop()
            if m in seen or m is not n and m.kind == 'edge':
                continue
            seen.add(m)
            if m.kind == 'tt' and fills_gap(m.tt):
                r = unseen_read(m.tt)
                if r:
                    add(r, False, n, m, '1 vector instruction, or STALLWAIT B8, C11')
            else:
                work += m.succ
    for n in prog.issued:
        for rule in RULES:
            if rows and rule.haz not in rows:
                continue
            data = rule.first(n)
            if data is None or data is False or data == frozenset():
                continue
            if rule.start:
                if rule.start not in exposed:
                    exposed[rule.start] = owned(prog, *rule.start)
                if n not in exposed[rule.start]:
                    continue
            dangers[rule, data].append(n)
    # Several instances of a pair can have the same addresses and other words. The first one stays, so the order is that of the program.
    place, order = {n: i for i, n in enumerate(prog.issued)}, {rule: i for i, rule in enumerate(RULES)}
    guilty = []
    for (rule, data), starts in dangers.items():
        same = collections.defaultdict(list)
        for n in starts:
            same[n.addr, n.kind, n.tt and (n.tt.mask, n.tt.value), n.where, n.value, n.recorded, n.short].append(n)
        guilty += [(place[g[0]], order[rule], rule, data, g) for g in suspects(prog, rule, list(same.values()), data, authors)]
    for _, _, rule, data, g in sorted(guilty, key=lambda x: x[:2]):
        follow(prog, rule, g, data, lambda r, a, b, alone: add(r.haz, r.words and all(x.tt and x.tt.known for x in (a, b)), a, b, r.wait, alone=alone), authors)
    return prog, sorted(found.values(), key=lambda f: f.key())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('elf', nargs='+')
    ap.add_argument('--certain', action='store_true')
    ap.add_argument('--json')
    ap.add_argument('--rows', type=lambda s: set(s.split(',')))
    a = ap.parse_args()
    total, out = 0, {}
    for p in a.elf:
        prog, found = check(p, a.rows)
        found = [f for f in found if f.certain or not a.certain]
        total += len(found)
        for f in found:
            print(f.line())
        for k, v in prog.limits.items():
            if v:
                print(f'limit: {v} {k}')
        tally = collections.Counter(f.certain for f in found)
        print(f'{p}: {sum(n.kind == "tt" for n in prog.issued)} instructions, {tally[True]} certain, {tally[False]} possible')
        out[p] = {'limits': prog.limits, 'found': [{'id': f.haz, 'certain': f.certain, 'alone': f.alone, 'unplayed': f.unplayed, 'first': f.first.addr, 'second': f.second.addr,
                  'first_text': f.first.text(), 'second_text': f.second.text(), 'text': f.text} for f in found]}
    if a.json:
        json.dump(out, open(a.json, 'w'), indent=1)
    sys.exit(bool(total))


if __name__ == '__main__':
    main()
