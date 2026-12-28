#!/usr/bin/env python3
"""Counts the seams of programs: places where instructions that the source writes stand beside instructions that the compiler chooses.

  seams.py NAME=FOLDER [NAME=FOLDER ...] [--places FORM]      each folder holds LLVM IR files (.ll) with line numbers

A seam is a pushed instruction (TTI_, TT_, a stored word, sfpi's ttinsn) in a function that also has SFPI operations. The IR is taken after inlining, so a pushed
instruction in one library function and a vector operation in another are seen together where the program has them together. For each pushed instruction
spec/instructions.yaml says what it reads and writes; the control flow says whether SFPI operations can run before it, behind it or both, and which vector values live across it.
Prints for each form, and each folder: programs that have it, different places in the source, and occurrences.
  "between"   SFPI operations before and behind it
  "beside"    in the same basic block, with only pushed instructions between it and an SFPI operation
  "across"    a vector value is alive across it. The compiler then has to keep that value in a register that the pushed instruction does not touch
Three forms follow a register that sfpwritelreg gave: a pushed instruction overwrites it, reads it, or reads it after another SFPI operation ran.
What it relies on: the fields that a program fills in at run time are taken as 0, and the opcode as constant. What a program does in one function and
uses in another is only seen as "from elsewhere". What it does not see: words that the MOP expander or a REPLAY runs later.
"""
import collections, os, re, sys
from concurrent.futures import ProcessPoolExecutor
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT + '/checks/hazards')
from table import condition, load
INSN = {i.opcode: i for i in load().values()}
VEC = '<32 x i32>'
NAME = r'%(?:"[^"]*"|[\w.$-]+)'
EFFECTS = {'ttincrwc', 'ttreplay', 'ttinsn', 'sfpnop'}


def effects(word):
    """(name, L0 to L7 that it reads, that it writes, L11 to L14 that it writes, states that it reads, that it writes)"""
    insn = INSN.get(word >> 24)
    if not insn:
        return f'opcode {word >> 24:#x}', set(), set(), set(), set(), set()
    f, low, high, state = insn.decode(word), (set(), set()), set(), (set(), set())
    for k, side in enumerate((insn.d.get('reads') or [], insn.d.get('writes') or [])):
        for x in side:
            if 'when' in x and not condition(x['when'])(f):
                continue
            for kind in ('lreg', 'lreg_const'):
                if kind in x:
                    ns = x[kind] if isinstance(x[kind], list) else [f.get(x[kind], x[kind])]
                    low[k].update(n for n in ns if isinstance(n, int) and n < 8)
                    if k:
                        high.update(n for n in ns if isinstance(n, int) and 11 <= n <= 14)
            if 'state' in x:
                state[k].update(x['state'] if isinstance(x['state'], list) else [x['state']])
    return insn.name, low[0], low[1], high, state[0], state[1]


class Function:
    def __init__(self, name, lines):
        self.name, self.blocks, self.next, self.defs, self.vector = name, {}, collections.defaultdict(list), {}, set()
        cur = self.first = 'entry'
        self.blocks[cur] = []
        for l in lines:
            m = re.match(r'("[^"]+"|[\w.$-]+):', l)
            if m:
                if not self.blocks[cur] and cur == self.first and len(self.blocks) == 1:
                    del self.blocks[cur]
                    self.first = m[1]
                cur = m[1]
                self.blocks[cur] = []
                continue
            if not l.startswith('  '):
                continue
            self.blocks[cur].append(l)
            m = re.match(rf'\s+({NAME}) = (.*)', l)
            if m:
                self.defs[m[1]] = m[2]
                if re.match(rf'(?:(?:tail |must|no)*call [^@]*|phi |select [^,]*, |extractvalue |freeze |load )(?:{re.escape(VEC)}|\{{ ?{re.escape(VEC)})', m[2]) or m[2].startswith('extractvalue') and VEC in m[2]:
                    self.vector.add(m[1])
            for t in re.findall(r'label %("[^"]+"|[\w.$-]+)', l):
                self.next[cur].append(t)

    def word(self, text, depth=0):
        """The constant part of an i32 operand. None if there is none."""
        text = text.strip()
        if re.fullmatch(r'-?\d+', text):
            return int(text) & 0xffffffff
        d = self.defs.get(text, '')
        m = re.match(r'(?:or|add|xor)(?: disjoint| nuw| nsw)* i32 ([^,]+), ([^,]+)', d)
        if m and depth < 8:
            a, b = (self.word(x, depth + 1) for x in m.groups())
            return None if a is None and b is None else (a or 0) | (b or 0)
        m = re.match(r'(?:phi i32|select i1 [^,]+, i32) (.*)', d)
        if m and depth < 8:
            for x in re.findall(r'(-?\d+|%[\w.]+)(?=,| \])', m[1]):
                w = self.word(x, depth + 1)
                if w is not None and w >> 24:
                    return w
        return None

    def token(self, l):
        """('push', word) ('vector', builtin, line) ('call', function) or None."""
        m = re.search(r'asm sideeffect "\.ttinsn \$0"[^(]*\(i32 (-?\d+)\)', l)
        if m:
            return 'push', int(m[1]) & 0xffffffff
        m = re.search(r'store volatile i32 ([^,]+), ptr @\w*instrn_buffer', l)
        if m:
            return 'push', self.word(m[1])
        m = re.search(r'@llvm\.riscv\.tt\.([\w.]+)\((.*)\)', l)
        if m:
            if m[1] == 'ttinsn':
                return 'push', self.word(re.match(r'ptr [^,]*, i32 ([^,]+),', m[2])[1])
            return 'vector', m[1], m[2]
        m = re.search(r'\bcall [^@]*@([\w.$]+)\(', l)
        if m and not m[1].startswith('llvm.'):
            return 'call', m[1]
        return None


def near(ls, i):
    """Whether the next instruction before or behind token i in the block, except other pushed ones, is an SFPI operation, with no call between."""
    for part in (reversed(ls[:i]), ls[i + 1:]):
        t = next((t for t, _ in part if t and t[0] != 'push'), None)
        if t and t[0] == 'vector' and t[1] not in EFFECTS:
            return True
    return False


def closure(start, step):
    seen, todo = set(), list(start)
    while todo:
        for n in step.get(todo.pop(), ()):
            if n not in seen:
                seen.add(n)
                todo.append(n)
    return seen


def functions(text):
    for m in re.finditer(r'^define ([^@]*)@("[^"]+"|[\w.$]+)\((.*?)^\}', text, re.M | re.S):
        yield m[2].strip('"'), m[1], Function(m[2].strip('"'), m[3].splitlines()[1:])


def places(text):
    """!n -> (file, line) of the innermost source line."""
    scope = {m[1]: m[2] for m in re.finditer(r'^!(\d+) = (.*)$', text, re.M)}

    def file(n, depth=0):
        d = scope.get(n, '')
        m = re.match(r'(?:distinct )?!DIFile\(filename: "([^"]*)"', d)
        if m:
            return os.path.basename(m[1])
        m = re.search(r'\b(?:file|scope): !(\d+)', d)
        return file(m[1], depth + 1) if m and depth < 30 else '?'

    def place(l):
        m = re.search(r'!dbg !(\d+)', l)
        d = scope.get(m[1], '') if m else ''
        x = re.search(r'line: (\d+).*scope: !(\d+)', d)
        return f'{file(x[2])}:{x[1]}' if x else '?'
    return place


def seams(path):
    """{form: (occurrences, places)} of one program."""
    text = open(path, errors='replace').read()
    place, found = places(text), collections.defaultdict(lambda: [0, set()])
    fs = [(n, head, f) for n, head, f in functions(text)]
    toks = {n: {b: [(f.token(l), l) for l in ls] for b, ls in f.blocks.items()} for n, _, f in fs}
    chosen = {n: any(t and t[0] == 'vector' and t[1] not in EFFECTS for ls in bs.values() for t, _ in ls) for n, bs in toks.items()}
    any_ = {n: chosen[n] or any(t and t[0] in ('push', 'vector') for ls in bs.values() for t, _ in ls) for n, bs in toks.items()}
    for n, head, f in fs:
        T = toks[n]
        if not chosen[n]:
            continue

        def add(form, l):
            found[form][0] += 1
            found[form][1].add(place(l))
        prev = collections.defaultdict(list)
        for b, ts in f.next.items():
            for t in ts:
                prev[t].append(b)
        is_v = lambda t: t and t[0] == 'vector' and t[1] not in EFFECTS
        has = {b for b in T if any(is_v(t) for t, _ in T[b])}
        before = {b: bool(closure([b], prev) & has) for b in T}
        behind = {b: bool(closure([b], f.next) & has) for b in T}
        # Which vector values live at the end of each block.
        uses = lambda l: {x for x in re.findall(NAME, l.split(' = ', 1)[-1].split(', !')[0]) if x in f.vector}
        gen, kill, phi = {}, {}, collections.defaultdict(set)
        for b, ls in f.blocks.items():
            g, k = set(), set()
            for l in ls:
                m = re.match(rf'\s+({NAME}) = ', l)
                if ' = phi ' in l:
                    for v, p in re.findall(rf'\[ ({NAME}), %("[^"]+"|[\w.$-]+) \]', l):
                        if v in f.vector:
                            phi[p].add(v)
                else:
                    g |= uses(l) - k
                if m and m[1] in f.vector:
                    k.add(m[1])
            gen[b], kill[b] = g, k
        out, change = {b: set(phi[b]) for b in f.blocks}, True
        while change:
            change = False
            for b in f.blocks:
                new = out[b].union(*((out[s] - kill[s]) | gen[s] for s in f.next[b] if s in out))
                change, out[b] = change or new != out[b], new
        # What registers pushed instructions have written before a point of the function, on some path.
        wrote = {b: set().union(*(effects(t[1])[2] for t, _ in T[b] if t and t[0] == 'push' and t[1] is not None)) for b in T}
        gives = lambda ls: {int(re.search(r', i32 (\d+)', t[2])[1]) for t, _ in ls if t and t[0] == 'vector' and t[1] == 'sfpwritelreg'}
        config = any(t and (t[0] == 'vector' and t[1].startswith('sfpwriteconfig')) for ls in T.values() for t, _ in ls)
        handmade = any(t and t[0] == 'push' and t[1] is not None and effects(t[1])[3] for ls in T.values() for t, _ in ls)
        # Registers that sfpwritelreg gave, at the start of each block: (register, its value, whether an SFPI operation other than sfpreadlreg and
        # sfpwritelreg ran since, whether a pushed instruction has overwritten it).
        def step(held, t, l):
            m = re.match(rf'\s+({NAME}) = ', l)
            if m:  # in a loop: the value is a new one, and no longer the one that was given
                held = {(r, None if v == m[1] else v, s, o) for r, v, s, o in held}
            if t and t[0] == 'vector' and t[1] == 'sfpwritelreg':
                m = re.match(rf'{re.escape(VEC)} (\S+), i32 (\d+)', t[2])
                return {h for h in held if h[0] != int(m[2])} | {(int(m[2]), m[1], False, False)}
            if is_v(t) and t[1] != 'sfpreadlreg':
                return {(r, v, True, o) for r, v, _, o in held}
            if t and t[0] == 'push' and t[1] is not None and effects(t[1])[0] != 'SFPLOADMACRO':
                w = effects(t[1])[2]
                return {(r, v, s, o or r in w) for r, v, s, o in held}
            return held
        start, todo = {b: set() for b in T}, list(T)
        while todo:
            b = todo.pop()
            held = start[b]
            for t, l in T[b]:
                held = step(held, t, l)
            for s in f.next[b]:
                if s in start and not held <= start[s]:
                    start[s] = start[s] | held
                    todo.append(s)
        for b, ls in T.items():
            live, across = set(out[b]), []
            for t, l in reversed(ls):
                m = re.match(rf'\s+({NAME}) = ', l)
                if m:
                    live.discard(m[1])
                across.append(len(live - uses(l)) if ' = phi ' not in l else 0)
                if ' = phi ' not in l:
                    live |= uses(l)
            across.reverse()
            vs = [i for i, (t, _) in enumerate(ls) if is_v(t)]
            earlier = set().union(*(wrote[p] for p in closure([b], prev)))
            given = set().union(*(gives(T[p]) for p in closure([b], prev)))
            record = 0
            held = start[b]
            for i, (t, l) in enumerate(ls):
                if ' = phi ' not in l:
                    for r, v, _, over in held:
                        if over and v in uses(l):
                            add('a value used after a pushed instruction overwrote the register it was given to', l)
                if t and t[0] == 'push' and t[1] is not None and effects(t[1])[0] != 'SFPLOADMACRO':
                    for r in effects(t[1])[1]:
                        if any(h[0] == r and h[2] and not h[3] for h in held):
                            add('a pushed instruction reads a register given before an SFPI operation', l)
                held = step(held, t, l)
                if not t:
                    continue
                pre, post = before[b] or bool(vs and vs[0] < i), behind[b] or bool(vs and vs[-1] > i)
                where = ' between' if pre and post else ' before SFPI' if post else ' behind SFPI'
                if record and t[0] in ('push', 'vector'):
                    record -= 1
                    if is_v(t):
                        add('SFPI inside a recording', l)
                if t[0] == 'push' and t[1] is not None:
                    earlier |= effects(t[1])[2]
                if t[0] == 'vector':
                    if t[1] == 'sfpreadlreg':
                        r = int(re.match(r'i32 (\d+)', t[2])[1])
                        if r < 8:
                            add('reads L0-L7 (sfpreadlreg), ' + ('written by a pushed instruction of the function' if r in earlier else 'written by sfpwritelreg of the function' if r in given else 'written elsewhere'), l)
                        elif 11 <= r <= 14:
                            add('reads L11-L14, written ' + ('in the function by SFPI' if config else 'in the function by hand' if handmade else 'elsewhere'), l)
                    elif t[1] == 'sfpwritelreg':
                        add('writes L0-L7 (sfpwritelreg)', l)
                        given.add(int(re.search(r', i32 (\d+)', t[2])[1]))
                        # sfpi's l_reg[n].in_use(): the value of the register goes back to it.
                        a = re.match(rf'{re.escape(VEC)} ({NAME})', t[2])
                        if a and 'sfpreadlreg' in f.defs.get(a[1], ''):
                            add('a register reserved: read and written back (in_use)', l)
                    elif t[1] == 'ttreplay':
                        # ttreplay(ptr, length, start, run, record)
                        m = re.match(r'ptr[^,]*, i32 ([^,]+), i32 [^,]+, i32 [^,]+, i32 (\d+)', t[2])
                        if m[2] == '0':
                            add('lltt::replay' + where, l)
                        else:
                            n = int(m[1]) if m[1].isdigit() else 32
                            inside, seen = [], 0
                            for u, _ in ls[i + 1:]:
                                if seen >= n:
                                    break
                                if u and u[0] in ('push', 'vector'):
                                    seen += 1
                                    inside.append(is_v(u))
                            what = 'with SFPI inside' if any(inside) else 'of pushed instructions' if seen >= n else 'that ends in another block'
                            add('lltt::record ' + what + where, l)
                    elif t[1] == 'ttincrwc':
                        add('dst_reg++' + where + (', a vector across' if across[i] else ''), l)
                    elif t[1].startswith('sfplut'):
                        add('a lookup by SFPI', l)
                elif t[0] == 'call' and any_.get(t[1]):
                    add(f'call of a function with {"SFPI" if chosen[t[1]] else "pushed instructions"}' + where + (', a vector across' if across[i] else ''), l)
                    if VEC in l:
                        add('call with a vector as argument or result', l)
                elif t[0] == 'push':
                    if t[1] is None:
                        add('a word known only at run time' + where, l)
                        continue
                    name, r, w, high, sr, sw = effects(t[1])
                    alive = ', a vector across' if across[i] else ', beside' if near(ls, i) else ''
                    kinds = []
                    if name == 'SFPLOADMACRO':
                        kinds.append('SFPLOADMACRO')
                    elif name == 'REPLAY':
                        x = INSN[t[1] >> 24].decode(t[1])
                        load_ = x.get('load_mode', x.get('load', 0))
                        kinds.append('REPLAY that ' + ('records' if load_ else 'runs a recording'))
                        record = max(x.get('len', x.get('length', 0)), 0) if load_ else 0
                    elif name.startswith('MOP'):
                        kinds.append(name)
                    elif name == 'SFPNOP':
                        kinds.append('SFPNOP by hand')
                    else:
                        if w:
                            kinds.append('L0-L7 written')
                        if r:
                            kinds.append('L0-L7 read')
                        if sw & {'lane_mask', 'mask_stack'}:
                            kinds.append('lane mask changed')
                        if high:
                            kinds.append('L11-L14 written')
                        if 'lane_config' in sw:
                            kinds.append('LaneConfig written')
                        if 'macro_config' in sw:
                            kinds.append('macro configuration written')
                        if name.startswith('SFP') and not kinds:
                            kinds.append('other vector instruction')
                        if 'rwc' in sw and not name.startswith('SFP'):
                            kinds.append('row counters changed (' + (name if name in ('INCRWC', 'SETRWC') else 'matrix unit and others') + ')')
                        if 'dst' in sw | sr and not name.startswith('SFP'):
                            kinds.append('Dst used by the matrix unit')
                    if name != 'SFPLOADMACRO' and w & given:
                        add('a pushed instruction writes a register that sfpwritelreg gave' + (', a vector across' if across[i] else ''), l)
                    if name != 'SFPLOADMACRO' and r & given:
                        add('a pushed instruction reads a register that sfpwritelreg gave' + (', a vector across' if across[i] else ''), l)
                    for k in kinds or ['no effect on the vector unit']:
                        add(k + where + alive, l)
    return {k: (v[0], v[1]) for k, v in found.items()}


def main():
    args = [x for x in sys.argv[1:] if '=' in x]
    show = sys.argv[sys.argv.index('--places') + 1] if '--places' in sys.argv else None
    table, sizes = collections.defaultdict(dict), {}
    with ProcessPoolExecutor(int(os.environ.get('JOBS', 16))) as pool:
        for x in args:
            name, folder = x.split('=', 1)
            files = sorted(f'{d}/{f}' for d, _, fs in os.walk(folder) for f in fs if f.endswith('.ll'))
            sizes[name] = len(files)
            for r in pool.map(seams, files, chunksize=4):
                for form, (n, at) in r.items():
                    a = table[form].setdefault(name, [0, collections.Counter(), 0])
                    a[0] += 1
                    a[1].update(at)
                    a[2] += n
    print('programs / places in the source / occurrences')
    print('form\t' + '\t'.join(f'{n} ({c})' for n, c in sizes.items()))
    for form, r in sorted(table.items(), key=lambda z: -max(v[0] / max(sizes[n], 1) for n, v in z[1].items())):
        print(form + '\t' + '\t'.join('/'.join(str(y) for y in (r[n][0], len(r[n][1]), r[n][2])) if n in r else '-' for n in sizes))
        if show is not None and show in form:
            for n in r:
                print('    ' + n + ': ' + ', '.join(f'{p} {c}' for p, c in r[n][1].most_common(25)))
    if not all(sizes.values()):
        print('FAIL: a folder without programs')
        return 1


if __name__ == '__main__':
    sys.exit(main())
