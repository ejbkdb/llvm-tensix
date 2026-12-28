#!/usr/bin/env python3
"""A lower bound of the vector registers that a program with raw code needs, if every operation stays where it is.

  bound.py <log of run.py --raw>...

At each place: the variables that are read later, and the registers that points 1 to 3 of "Raw code and fixed registers" (spec/interfaces.md, section 8)
keep for raw code there. More than 8 cannot fit. It is a lower bound, not the need: values inside an expression do not count, constants do not (they can be
made where they are used), and variables that were copied from each other count once.
It takes the statements in the order of the program. A compiler may move an operation and save a register by that: of 27 programs with a bound over 8 LLVM built two right,
both with a bound of 9 at a lookup.
`without` leaves out one point, to see which one makes a program too big:
  1  a register that was given counts only while a word still reads or writes it, not to the end of the run
  2  a register that is read behind the run counts from the first word that writes it, not from the first word
  3  nothing is held over operations of the program
  4  a variable that was given to a register, and not changed there, can stay in that register
"""
import collections, itertools, os, re, sys
from concurrent.futures import ProcessPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, HERE + '/../../masks']
import gen, lang
TABLES = {'lut8': 3, 'lut6': 6}  # registers that a lookup's entries take


def reads(e):
    return set() if not isinstance(e, list) else {e[1]} if e[:1] == ['v'] else set().union(*map(reads, e))


def tables(e):
    return 0 if not isinstance(e, list) else max([TABLES.get(e[1], 0) if e[:1] == ['op'] else 0, *map(tables, e)])


def touched(words):
    """L0 to L7 that these words read or write."""
    out = set()
    for w in words:
        out |= touched(w[-1]) if w[0] in lang.NESTED else {x for x in [w[1], *(w[2] or [])] if isinstance(x, int) and x < 8}
    return out


def assigned(body):
    """Variables that get a value which is no constant."""
    out = set()
    for q in body:
        if q[0] in ('decl', 'set') and (e := q[3] if q[0] == 'decl' else q[2]) and e[0] != 'c':
            out.add(q[1])
        elif q[0] in ('swap', 'minmax'):
            out |= {q[1], q[2]}
        elif q[0] == 'transp':
            out |= set(q[1])
        elif q[0] == 'run':
            out |= {t[0] for t in q[2]}
        for b in lang.bodies(q) if q[0] != 'callee' else []:
            out |= assigned(b)
    return out


class Need:
    def __init__(self, body, without=0):
        self.without, self.most, self.where, self.free, self.same = without, 0, '', {}, {}
        self.types = lang.types_of(body)
        self.known(body, set(), False)
        self.back(body, set(), {}, False)

    def root(self, v):
        while v in self.same:
            v = self.same[v]
        return v

    def known(self, body, free, inside):
        """free: the variables that need no register in front of a statement, because they have no value yet or a constant."""
        for q in body:
            if q[0] == 'for':
                free -= assigned(q[4])
            self.free[id(q)] = set(free)
            if q[0] in ('decl', 'set'):
                e = q[3] if q[0] == 'decl' else q[2]
                if (not e or e[0] == 'c') and (q[0] == 'decl' or not inside):
                    free.add(q[1])
                elif not (e and e[0] == 'c' and q[1] in free):
                    free.discard(q[1])
                    if e[0] == 'v' and self.root(e[1]) != self.root(q[1]):
                        self.same[self.root(q[1])] = self.root(e[1])
            arms = lang.bodies(q)
            for b in arms:
                self.known(b, free if q[0] in ('for', 'block', 'run', 'out') else set(free), inside or q[0] in ('if', 'block'))
            free -= assigned([q]) - ({q[1]} if q[0] in ('decl', 'set') else set())

    def see(self, registers, live, free, extra, where):
        n = len(registers) + extra + len({self.root(v) for v in live - free})
        if n > self.most:
            self.most, self.where = n, where

    def back(self, body, live, held, inside):
        """From the end to the start. held: {register: whether raw code has been passed since the read that keeps it}."""
        live, held = set(live), dict(held)
        for i in range(len(body) - 1, -1, -1):
            q, free = body[i], self.free[id(body[i])]
            behind = self.free[id(body[i + 1])] if i + 1 < len(body) else free - assigned([q])
            k = q[0]
            if k == 'run':
                live, held = self.run(q, live, held, inside, free)
                continue
            self.see(held, live, behind | free, 0, 'behind a statement')
            if k in ('decl', 'set'):
                if q[1] not in live:
                    continue  # nobody reads the value
                e = q[3] if k == 'decl' else q[2]
                if k == 'decl' or not inside:
                    live.discard(q[1])
                live |= reads(e)
                self.see(held, live, free, tables(e), 'lookup' if tables(e) else 'in front of a statement')
            elif k == 'for':
                around = set(live)
                for _ in range(2):
                    inner, _ = self.back(q[4], around, held, inside)
                    around |= inner
                live |= around
            elif k == 'kept':
                held.update({r: False for r, _ in q[1]})  # looked at behind the end of the function
            elif k == 'callee':
                # A function with vectors can write every register, so any variable that lives over it is one too many. A scalar one writes none.
                self.see(held, live, free, 8 if live - free and q[1] else 0, 'over a call')
            elif k == 'out' and len(q) > 2:
                live |= {p[0] for p in q[1]}
                live |= self.back(q[2], live, held, inside)[0]
                self.see(held, live, free, 0, 'in front of a statement')
            elif k in ('if', 'when', 'block'):
                arms = [self.back(b, live, held, inside or k != 'when')[0] for b in lang.bodies(q)]
                live |= set().union(*arms)
                if k == 'if':
                    live |= set().union(*(reads(c) for c, _ in q[1]))
            else:
                if k == 'transp':
                    self.see(held, set(), set(), 8, 'SFPTRANSP')
                live |= reads(q) | ({q[1], q[2]} if k in ('swap', 'minmax') else set(q[1]) if k == 'transp' else set())
                self.see(held, live, free, tables(q), 'lookup' if tables(q) else 'in front of a statement')
        return live, held

    def run(self, q, live, held, inside, free):
        items = []
        for between, front, given, words, behind in q[1]:
            items += [('ops', between)] * bool(between) + [(k, r, None) for r in front for k in 'RW']
            for r, v in given:
                items += [('W', r, v)] if isinstance(v, str) else [('R', v, None), ('W', r, None)]
            items += [('words', words)] * bool(words) + [(k, r, None) for r in behind for k in 'RW']
        items += [('R', r, t) for t, _, r in q[2]]
        given, wrote, inn = {}, set(), []  # what sfpwritelreg put into registers, at each item, as long as they are held
        for it in items:
            if it[0] == 'ops':
                given = {r: v for r, v in given.items() if r not in wrote} if all(lang.quiet(p, self.types) for p in it[1]) else {}
                wrote = set()
            elif it[0] == 'W':
                given = {**given, it[1]: it[2]}
                wrote.discard(it[1])
            elif it[0] == 'words':
                wrote |= lang.written(it[1])
            inn.append(given)
            if it[0] == 'words' and self.without == 4:
                given = {r: None if r in lang.written(it[1]) else v for r, v in given.items()}
        later = set()  # registers that a word further behind in the same run reads or writes
        for i in range(len(items) - 1, -1, -1):
            it = items[i]
            if it[0] == 'R':
                live -= {it[2]}
                held.setdefault(it[1], False)
            elif it[0] == 'W':
                held.pop(it[1], None)
                live |= {it[2]} if isinstance(it[2], str) else set()
            elif it[0] == 'words':
                later |= touched(it[1])
                kept, read = set(inn[i]), set(held)
                read |= {p[1] for p in items[self.start(items, i):i] if p[0] == 'R'}  # a read holds its register to the end of the run
                if self.without == 1:
                    kept &= later
                if self.without == 2:
                    before = set().union(*(lang.written(p[1]) for p in items[self.start(items, i):i + 1] if p[0] == 'words'))
                    read &= before | {r for r in read if not any(p[0] == 'words' and r in lang.written(p[1]) for p in items[self.start(items, i):])}
                stay = {v for r, v in inn[i].items() if v and r not in lang.written(it[1])} if self.without == 4 else set()
                self.see(kept | read, live - stay, free, 0, 'over raw code')
                held = dict.fromkeys(held, True)
            else:
                held = {} if self.without == 3 else {r: False for r, passed in held.items() if not passed}
                self.see(held, live, free, 0, 'held over an operation')
                live, held = self.back_ops(it[1], live, held, inside, free)
                later = set()
        # In front of the statement a register is held only if no raw code stood between.
        return live, {} if self.without == 3 else {r: False for r, passed in held.items() if not passed}

    @staticmethod
    def start(items, i):
        while i and items[i][0] != 'ops':
            i -= 1
        return i

    def back_ops(self, body, live, held, inside, free):
        for q in body:
            self.free.setdefault(id(q), free)
        return self.back(body, live, held, inside)


def bounds(name):
    body = gen.make(name)[0]
    full = Need(body)
    return name, full.most, full.where, [Need(body, k).most for k in (1, 2, 3, 4)] if full.most > 8 else None


def main():
    for log in sys.argv[1:]:
        text = open(log, errors='replace').read()
        bad = dict(re.findall(r'^FAIL ((?:raw|kernel)_\w+): (test \w+)', text, re.M))
        some = list(itertools.islice(gen.names('raw', None, int(re.search(r'seed (\d+)', text)[1]), (1, 6), 6), 400))
        with ProcessPoolExecutor(int(os.environ.get('JOBS', 24))) as pool:
            got = {n: rest for n, *rest in pool.map(bounds, sorted({*some, *bad}), chunksize=8)}
        seen = collections.defaultdict(collections.Counter)
        for n, (most, _, _) in got.items():
            seen[bad.get(n, 'no failure, or replaced')][most] += 1
        print(log)
        for k, c in seen.items():
            print(f'  {k}: needs at least, and programs: {dict(sorted(c.items()))}')
        big = [n for n in bad if bad[n] == 'test refuses' and got[n][0] > 8]
        print(f'  refused: {sum(v == "test refuses" for v in bad.values())}, of them {len(big)} cannot fit')
        print('  where they need the most:', collections.Counter(got[n][1] for n in big).most_common())
        print('  they would fit without point:', collections.Counter(tuple(k for k, b in enumerate(got[n][2], 1) if b <= 8) for n in big).most_common())
        print('  refused, and the bound is lowest:', sorted((got[n][0], n) for n in bad if bad[n] == 'test refuses')[:6])


if __name__ == '__main__':
    main()
