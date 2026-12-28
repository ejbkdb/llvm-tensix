"""The same program written in easier ways. If LLVM refuses a program and builds one of these, the compiler could have made that change itself.

  at_use      a variable that holds a constant is written as the constant wherever it is read, so it needs no register between
  sunk        a value is made just in front of the first statement that reads it
  fresh       a variable that is set again outside every condition is a new variable from there on, so nothing of the old value can be needed
"""
import copy
import lang


def swapped(e, env):
    """The expression or condition with known variables as constants. A comparison keeps one side that is no constant."""
    if not isinstance(e, list):
        return e
    if e[:1] == ['v'] and len(e) == 2:
        return copy.deepcopy(env.get(e[1], e))
    if e[:1] == ['cmp']:
        a, b = swapped(e[3], env), swapped(e[4], env)
        return [*e[:3], e[3] if a[0] == 'c' and b[0] in ('c', 'num') else a, b]
    return [swapped(x, env) for x in e]


def assigned(body):
    """Variables that these statements change, with constants too."""
    out = set()
    for q in body:
        out |= {q[1]} if q[0] in ('decl', 'set') else {q[1], q[2]} if q[0] in ('swap', 'minmax') else set(q[1]) if q[0] == 'transp' else {t[0] for t in q[2]} if q[0] == 'run' else set()
        for b in lang.bodies(q):
            out |= assigned(b)
    return out


def at_use(body, env=None, inside=False, n=None):
    env, out, n = dict(env or {}), [], n or [0]
    for q in body:
        k = q[0]
        if k in ('decl', 'set'):
            i = 3 if k == 'decl' else 2
            q = [*q[:i], swapped(q[i], env)] if q[i] else q
            env.pop(q[1], None)
            if q[i] and q[i][0] == 'c' and (k == 'decl' or not inside):
                env[q[1]] = q[i]
        elif k in ('st', 'prgm', 'narrow'):
            q = [*q[:-1], swapped(q[-1], env)]
        elif k == 'if':
            q = ['if', [[swapped(c, env), at_use(b, env, True, n)] for c, b in q[1]], at_use(q[2], env, True, n) if q[2] else q[2]]
        elif k == 'when':
            q = [*q[:2], at_use(q[2], env, inside, n), at_use(q[3], env, inside, n), *q[4:]]
        elif k in ('block', 'for'):
            i = 1 if k == 'block' else 4
            q = [*q[:i], at_use(q[i], {v: c for v, c in env.items() if v not in assigned(q[i])}, inside or k == 'block', n), *q[i + 1:]]
        elif k == 'run':
            parts = []
            for between, front, given, words, behind in q[1]:
                fresh = []
                for r, v in given:
                    if isinstance(v, str) and v in env and not parts:  # a variable of its own, set just in front
                        n[0] += 1
                        out.append(['decl', f'u{n[0]}', env[v][1], env[v]])
                        v = f'u{n[0]}'
                    fresh.append([r, v])
                parts.append([at_use(between, env, inside, n), front, fresh, words, behind])
            q = ['run', parts, q[2]]
        out.append(q)
        for v in assigned([q]) if k not in ('decl', 'set') else ():
            env.pop(v, None)
    return out


def names(q):
    return {q} if isinstance(q, str) else set().union(*map(names, q)) if isinstance(q, (list, tuple)) else set()


def sunk(body, x):
    """Each declaration moved down as far as the meaning stays and nothing reads it."""
    want, i = lang.run(body, x), len(body) - 2
    while i >= 0:
        if body[i][0] == 'decl' and body[i][3]:
            j = i
            while j + 1 < len(body) and body[i][1] not in names(body[j + 1]):
                j += 1
            for to in range(j, i, -1):
                c = body[:i] + body[i + 1:to + 1] + [body[i]] + body[to + 1:]
                if same(c, x, want):
                    body = c
                    break
        i -= 1
    return body


def renamed(q, old, new):
    return new if q == old else type(q)(renamed(p, old, new) for p in q) if isinstance(q, (list, tuple)) else q


def fresh(body):
    out, n = [], 0
    body = list(body)
    for i, q in enumerate(body):
        q = body[i]
        if q[0] == 'set':
            n += 1
            q, body[i + 1:] = ['decl', f'w{n}', lang.types_of(out + body[i:])[q[1]], q[2]], renamed(body[i + 1:], q[1], f'w{n}')
        out.append(q)
    return out


def same(body, x, want):
    try:
        got = lang.run(body, x)
    except (lang.Bad, KeyError):
        return False
    return bool((got.ok == want.ok).all() and not ((got.dst != want.dst) & want.ok).any())
