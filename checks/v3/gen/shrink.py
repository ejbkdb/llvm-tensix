"""Makes a failing program small. The caller says what "failing" means, for a list of programs at a time, because one start of the
simulator can run many. Nothing here knows about compilers.

shrink(program, input, fails): fails(list of (program, input)) gives a list of true or false. Each round tries every single cut, keeps
the smallest program that still fails, and stops when no cut does.
"""
import json, time
import numpy as np
import lang
from lang import OPS, bodies, type_of, types_of


def size(body):
    return len(json.dumps(body))


def with_body(q, i, new):
    """Statement q with its i-th nested body replaced."""
    q = list(q)
    if q[0] == 'if':
        n = len(q[1])
        if i < n:
            q[1] = [[c, new if k == i else b] for k, (c, b) in enumerate(q[1])]
        else:
            q[2] = new
    else:
        if q[0] == 'run':
            q[1] = [[new, *p[1:]] if k == i else p for k, p in enumerate(q[1])]
            return q
        q[{'block': 1, 'callee': 1, 'out': 2, 'for': 4, 'when': 2 + i}[q[0]]] = new
    return q


def fixed(node, counter, value):
    """The node with a loop counter replaced by a number."""
    if isinstance(node, list):
        if len(node) == 2 and node[0] == counter and isinstance(node[1], int):
            return value + node[1]
        return [fixed(x, counter, value) for x in node]
    return node


def renamed(node, old, new):
    if isinstance(node, list):
        return [renamed(x, old, new) for x in node]
    return new if node == old else node


def exprs(e, types, defined):
    """Smaller expressions of the same type."""
    t = type_of(e, types)
    if e[0] == 'op':
        for a in e[3:]:
            ta = type_of(a, types)
            yield a if ta == t else ['op', f'as{ta}{t}', None, a]
        for k in range(3, len(e)):
            for a in exprs(e[k], types, defined):
                yield e[:k] + [a] + e[k + 1:]
    if e[0] == 'rt':
        yield ['c', *e[1:]]
    if e[0] not in 'cv':
        for n in defined:
            if types[n] == t:
                yield ['v', n]
    if e[0] == 'ld' and not isinstance(e[3], int):
        yield e[:3] + [e[3][1]]
    if e[0] != 'c' or e[2] not in (0, 1):
        yield ['c', t, 0]
        yield ['c', t, 1 if t != 'F' else 0x3f800000]


def conds(c, types, defined):
    k = c[0]
    if k in ('and', 'or', 'not'):
        yield from c[1:]
        for i in range(1, len(c)):
            for x in conds(c[i], types, defined):
                yield c[:i] + [x] + c[i + 1:]
        return
    for i in {'cmp': (3, 4), 'is': (2,), 'any': (1,)}[k]:
        for x in exprs(c[i], types, defined):
            if not (k == 'cmp' and x[0] == 'c' and c[7 - i][0] == 'c'):
                yield c[:i] + [x] + c[i + 1:]
    if k == 'cmp' and c[1] != 'lt':
        yield ['cmp', 'lt'] + c[2:]


def fewer(words):
    """The words of a raw part with one of them left out, or a loop or branch replaced by what is in it."""
    for i, w in enumerate(words):
        a, b = words[:i], words[i + 1:]
        yield a + b
        if w[0] in ('choose', 'either'):
            yield from (a + [one] + b for one in w[-1])
            continue
        if w[0] == 'mop' and w[1] * w[2] > 1:
            yield a + [['mop', 1, 1, *w[3:]]] + b
        inner = w[-1] if w[0] in lang.NESTED else None
        if inner is not None:
            yield a + inner + b
            for x in fewer(inner):
                yield a + [[*w[:-1], x]] + b
        elif w[0] == 'cc':
            yield a + [x for x in b if x[0] != 'all']


def recorded(words):
    """What the recordings among these words hold."""
    return [w[-1] for w in words if w[0] == 'record'] + [x for w in words if w[0] in ('for', 'when') for x in recorded(w[-1])]


def replaced(words, old, new):
    return [[*w[:-1], new if w[0] in ('record', 'play') and w[-1] == old else replaced(w[-1], old, new)] if w[0] in lang.NESTED else w for w in words]


def spoiled(body):
    """The program with functions that also write L0 to L7, which they may: spec/interfaces.md, section 3."""
    if not isinstance(body, list):
        return body
    if body[:1] == ['callee']:
        return ['callee', body[1] + [['run', [[[], [], [], [['loadi', n, [], 0x4100 + n] for n in range(8)], list(range(8))]], []]]]
    return [spoiled(q) for q in body]


def uncalled(body):
    """The program without its calls."""
    return [uncalled(q) for q in body if not (isinstance(q, list) and q[:1] == ['callee'])] if isinstance(body, list) else body


def smaller(q):
    """A 'run' made smaller. lang.Run refuses those that then break the rules for one."""
    parts, takes = q[1:]
    for i, p in enumerate(parts):
        a, b = parts[:i], parts[i + 1:]
        if len(parts) > 1:
            yield ['run', a + b, takes]
        for k in (1, 2, 4):
            for j in range(len(p[k])):
                yield ['run', a + [p[:k] + [p[k][:j] + p[k][j + 1:]] + p[k + 1:]] + b, takes]
        if p[0]:
            yield ['run', a + [[[], *p[1:]]] + b, takes]
        for w in fewer(p[3]):
            yield ['run', a + [[*p[:3], w, p[4]]] + b, takes]
    # A word less in a recording, and in every place that plays it.
    for old in {repr(w): w for p in parts for w in recorded(p[3])}.values():
        for j in range(len(old)):
            yield ['run', [[*p[:3], replaced(p[3], old, old[:j] + old[j + 1:]), p[4]] for p in parts], takes]


def cuts(body, types, names=()):
    """Every program one cut away. Some are not valid; the caller finds out by running them."""
    names = list(names)
    for n in (len(body) // 2, len(body) // 4):
        if n > 1:
            for i in range(0, len(body), n):
                yield body[:i] + body[i + n:]
    for i, q in enumerate(body):
        a, b, k = body[:i], body[i + 1:], q[0]
        yield a + b
        for inner in bodies(q):
            for v in range(2) if k == 'for' else (0,):
                yield a + (fixed(inner, q[1], v) if k == 'for' else inner) + b
        if k == 'if':
            if q[2] is not None:
                yield a + [['if', q[1], None]] + b
            for j in range(len(q[1])):
                if len(q[1]) > 1:
                    yield a + [['if', q[1][:j] + q[1][j + 1:], q[2]]] + b
                for c in conds(q[1][j][0], types, names):
                    yield a + [['if', q[1][:j] + [[c, q[1][j][1]]] + q[1][j + 1:], q[2]]] + b
        elif k == 'for':
            if q[3]:
                yield a + [['for', q[1], q[2], False, q[4]]] + b
            if q[2] > 1:
                yield a + [['for', q[1], q[2] - 1, q[3], q[4]]] + b
        elif k == 'narrow':
            for c in conds(q[1], types, names):
                yield a + [['narrow', c]] + b
        elif k in ('in', 'out'):
            for j, p in enumerate(q[1]):
                less = [[k, q[1][:j] + q[1][j + 1:], *q[2:]]] if len(q[1]) > 1 else []
                yield a + less + b
                yield a + ([['decl', *p[:2], ['ld', p[1], lang.LOADS[p[1]][0], p[3]]]] + less if k == 'in' else (less if len(q) == 2 else []) + [['st', lang.STORES[types[p[0]]][0], p[2], ['v', p[0]]]] + (less if len(q) > 2 else [])) + b
                for n in names if k == 'in' else ():
                    if types[n] == p[1]:
                        yield a + less + renamed(b, p[0], n)
            names += [p[0] for p in q[1]] if k == 'in' else []
            if len(q) > 2:
                yield a + [q[:2]] + b
                yield from [a + [[*q[:3], False]] + b] * bool(q[3])
        elif k == 'kept':
            for j in range(len(q[1]) if len(q[1]) > 1 else 0):
                yield a + [['kept', q[1][:j] + q[1][j + 1:]]] + b
        elif k == 'run':
            for new in smaller(q):
                yield a + [new] + b
            for j, (v, t, r) in enumerate(q[2]):
                less = q[2][:j] + q[2][j + 1:]
                yield a + [['run', q[1], less]] + b
                yield a + [['run', q[1], less], ['decl', v, t, ['c', t, 0]]] + b
            names += [p[0] for p in q[2]]
        elif k in ('set', 'st', 'prgm', 'decl') and q[-1]:
            for e in exprs(q[-1], types, names):
                yield a + [q[:-1] + [e]] + b
            if k == 'st' and q[1] not in ('Default', 'I32', 'U32'):
                yield a + [['st', lang.STORES[type_of(q[3], types)][0], *q[2:]]] + b
        if k == 'decl':
            for n in names:
                if types[n] == q[2]:
                    yield a + ([['set', n, q[3]]] if q[3] else []) + renamed(b, q[1], n)
            names.append(q[1])
        for j, inner in enumerate(bodies(q)):
            for new in cuts(inner, types, names):
                yield a + [with_body(q, j, new)] + b


def named(q):
    """The variables that a program reads, sets or gives to a register."""
    if not isinstance(q, list):
        return set()
    out = {q[1]} if len(q) > 1 and q[0] in ('v', 'set') and isinstance(q[1], str) else set()
    if q[:1] == ['run']:
        out |= {v for p in q[1] for _, v in p[2] if isinstance(v, str)}
    return out.union(*map(named, q))


def valid(body, x):
    if not named(body) <= set(types_of(body)):
        return False  # also where the place is never reached: no compiler takes it
    try:
        lang.run(body, x)
        return True
    except (lang.Bad, KeyError):
        return False


def shrink(body, x, fails, say=lambda *_: None, batch=512, seconds=300):
    end = time.time() + seconds  # then the smallest so far is good enough
    if not fails([(body, x)])[0]:
        return None
    best = size(body)
    while time.time() < end:
        seen, found = set(), None
        options = []
        types = types_of(body)
        for c in cuts(body, types):
            key = json.dumps(c)
            if key not in seen and len(key) < best and valid(c, x):
                seen.add(key)
                options.append(c)
        options.sort(key=size)
        for i in range(0, len(options), batch):
            part = options[i:i + batch]
            bad = [c for c, f in zip(part, fails([(c, x) for c in part])) if f]
            if bad:
                found = bad[0]
                break
        if found is None:
            break
        body, best = found, size(found)
        say(f'{best} characters')
    # The input: one lane's values in all lanes, then only the vectors that matter.
    x = np.asarray(x).reshape(32, 32)
    lanes = [np.repeat(x[:, i:i + 1], 32, 1) for i in range(32)]
    for y, f in zip(lanes, fails([(body, y) for y in lanes if valid(body, y)]) if all(valid(body, y) for y in lanes) else []):
        if f:
            x = y
            break
    zero = [np.where(np.arange(32)[:, None] == v, np.uint32(0), x) for v in range(32)]
    keep = fails([(body, y) for y in zero])
    y = np.where(np.array(keep)[:, None], np.uint32(0), x)
    if fails([(body, y)])[0]:
        x = y
    return body, x
