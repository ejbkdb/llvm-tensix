"""Runs many programs through check V3 (checks/v3/run.py) at once and judges each one.

V3 builds every program twice, runs 64 of them per start of the simulator and compares. It only says "differ". Here each result is
also compared with what the program means (lang.py), so that a difference has a side: the reference, the compiler under test, or
merging. GCC refuses some correct programs; those are no result and are counted by reason.
V3 gives each program one input. more() runs the same kernels again with other inputs, all of a group in one start of the simulator, so an
extra input costs no build.
Relies on keep.py to keep V3's results, on checks/v3/step.py for the extra inputs, on the mask model for the instructions that ran, and on lang.explain() for merging. Leaves out: what to generate, and what to do with a failure.
"""
import collections, copy, hashlib, itertools, json, os, re, shutil, signal, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, HERE + '/../../masks']
import gen, ir, lang, model

V, L = np.divmod(np.arange(1024), 32)
PLACE = (4 * (V // 2) + L // 8) * 16 + 2 * (L % 8) + V % 2  # as in checks/v3/run.py
GXX = '/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++'
OK = ('same', 'merging', 'refused', 'GCC is wrong')
LIMIT = 120  # seconds of computing time for the judgement of one input. The slowest known program needs about 2
PY = '/opt/llk-venv/bin/python3'  # as in checks/v3/run.py


REGISTERS = 'more vector values are needed at the same time'  # LLVM's words (RISCVTensix) for a program with too many live vectors


class Options:
    """How the two sides are built and what counts as agreement.
    strict: a difference that merging explains is a failure too. For a compiler that has to merge exactly as GCC does.
    llvm_ir: None for C++, or the style of ir.py in which the side under test gets the program.
    plain: the side under test does not merge, so it must give exactly what the program means."""

    def __init__(self, cc=None, opt='-O2', ref_args='', test_args='', strict=True, plain=False, llvm_ir=None, refuse=False, meaning=False, model=False, reference=None):
        self.cc, self.opt, self.ref_args, self.test_args, self.strict, self.plain, self.llvm_ir = \
            cc, opt, ref_args, test_args, strict, plain, llvm_ir
        self.compiler = ir.compiler_name(cc) if llvm_ir and cc else ''
        self.refuse = refuse    # the side under test may refuse a program, because it is GCC with passes off
        self.meaning = meaning  # the reference is not asked: it is known to be wrong here (ADR-012)
        self.reference = reference  # a command to take in place of GCC 7.94.0
        self.model = model      # a result that the mask model does not give too is a failure. For programs without a reference


class Result:
    def __init__(self, name):
        self.name = name
        self.why = {}               # 'ref', 'test': why there is no result
        self.dst = {}               # 'ref', 'test': 64 vectors
        self.obj = {}
        self.notes = []
        self.wrote = None           # Dst before the run, 96 vectors, for the model
        self.more = []              # (input, Result) for each extra input


def v3(programs, o, work, seed=1, inputs=1):
    """programs: list of (name, body, input). Returns {name: Result}. work: an empty folder that then holds everything."""
    if o.reference:
        return against(programs, o, work, seed, inputs)
    src, kept = f'{work}/programs', f'{work}/kept'
    os.makedirs(src)
    for name, body, x in programs:
        gen.write(src, name, body, x, lang.run(body, x, ir=o.llvm_ir), llvm_ir=o.llvm_ir, compiler=o.compiler)
    cmd = [sys.executable, f'{HERE}/keep.py', kept, src, '--seed', str(seed), f'--opt={o.opt}', f'--ref-args={o.ref_args}',
           f'--test-args={o.test_args}'] + (['--cc', o.cc] if o.cc else [])
    r = subprocess.run(cmd, capture_output=True, text=True, errors='replace', env=dict(os.environ, EVIDENCE='off'))
    lines, m = [], re.search(r'of the failures are in (\S+)', r.stdout)
    if m:
        lines = open(m[1] + '/failures.txt').read().splitlines()
        shutil.rmtree(m[1])
    if 'programs agree, seed' not in r.stdout or not os.path.isdir(kept):
        raise SystemExit(f'V3 did not finish:\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}')
    out = {}
    for name, _, _ in programs:
        q = out[name] = Result(name)
        q.wrote = np.concatenate([t[PLACE] for t in np.fromfile(f'{kept}/in/{name}', '<u4').reshape(3, 1024)]).reshape(96, 32)
        for side in ('ref', 'test'):
            q.obj[side] = f'{kept}/{side}/{name}.raw.o'
            if os.path.exists(f'{kept}/{side}/{name}.out'):
                t = np.fromfile(f'{kept}/{side}/{name}.out', '<u4').reshape(3, 1024)
                q.dst[side] = np.concatenate([t[0][PLACE], t[1][PLACE]]).reshape(64, 32)
    loose = []
    for x in lines:
        name, _, text = x.partition(': ')
        name = name.split(' (seed')[0]
        if name not in out:
            loose.append(x)
        elif text.startswith('GCC: ') and '; under test: ' in text:
            for side, why in zip(('ref', 'test'), text[5:].split('; under test: ', 1)):
                if why != 'ok':
                    out[name].why[side] = why
        elif 'lanes left disabled' in text:
            out[name].notes.append(text)
    if loose:
        raise SystemExit('V3: ' + '\n'.join(loose[:5]))
    if inputs > 1:
        more(programs, o, out, kept, seed, inputs)
    return out


def against(programs, o, work, seed, inputs):
    """v3() with another compiler than GCC 7.94.0 as the reference. V3 knows only one side that can be chosen, so each compiler is the side under test once."""
    sides = {}
    for side, cc, args in (('test', o.cc, o.test_args), ('ref', o.reference, o.ref_args)):
        os.makedirs(f'{work}/{side}')
        sides[side] = v3(programs, Options(cc, o.opt, test_args=args, meaning=True), f'{work}/{side}', seed, inputs)
    for name, q in sides['test'].items():
        for a, b in zip([q, *(m for _, m in q.more)], [sides['ref'][name], *(m for _, m in sides['ref'][name].more)] + [None] * inputs):
            a.notes = [n for n in a.notes if n.startswith('under test')]
            for of_a, of_b in ((a.dst, b and b.dst), (a.why, b and b.why), (a.obj, sides['ref'][name].obj)):
                of_a.pop('ref', None)
                if of_b and 'test' in of_b:
                    of_a['ref'] = of_b['test']
            a.notes += [n.replace('under test', 'GCC', 1) for n in b.notes if n.startswith('under test')] if b else []
    return sides['test']


def more(programs, o, out, kept, seed, inputs):
    """Runs every program that gave a result with inputs 1 to inputs - 1 too (gen.extra), and puts them into Result.more."""
    names, r = sorted(out), np.random.default_rng([seed, 98])
    fill = np.arange(1024, dtype=np.uint32) | 0xA5A50000
    for name, _, _ in programs:
        q = out[name]
        if q.why.get('test') or not o.meaning and (q.why or q.notes):
            continue
        for i in range(1, inputs):
            x, q2 = gen.extra(name, i), Result(name)
            q2.obj, q2.wrote = q.obj, np.concatenate([x.reshape(-1), fill, r.integers(0, 1 << 32, 1024, dtype=np.uint32)]).reshape(96, 32)
            tiles = np.empty((3, 1024), np.uint32)
            tiles[:, PLACE] = q2.wrote.reshape(3, 1024)
            tiles.astype('<u4').tofile(f'{kept}/in/{name}@{i}')
            q.more.append((x, q2))

    def group(side, k):
        part = [names[int(n)] for n in re.findall(r'\.word program_(\d+)', open(f'{kept}/{side}/table{k}.s').read())]
        todo = [(name, i, at) for at, name in enumerate(part) for i in range(1, len(out[name].more) + 1)]
        while todo:
            with tempfile.TemporaryDirectory(prefix='v3s', dir='/tmp') as t:  # the simulator's socket path must be short
                with open(f'{t}/job', 'w') as f:
                    json.dump({'elfs': kept, 'limit': 120, 'sim': os.environ['TT_METAL_SIMULATOR'], 'progress': None, 'groups': [
                        {'math': f'{kept}/{side}/math{k}.elf', 'programs': [[f'{n}@{i}', f'{kept}/in/{n}@{i}', f'{kept}/{side}/{n}@{i}.out', at]
                                                                          for n, i, at in todo]}]}, f)
                p = subprocess.run([PY, f'{HERE}/../step.py', f'{t}/job'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace',
                                   env=dict(os.environ, TMPDIR=t))
            text = p.stdout.splitlines()
            ran, begun = {w[3:] for w in text if w.startswith('ok ')}, [w[4:] for w in text if w.startswith('run ')]
            for n, i, _ in todo:
                if f'{n}@{i}' in ran:
                    t3 = np.fromfile(f'{kept}/{side}/{n}@{i}.out', '<u4').reshape(3, 1024)
                    q2 = out[n].more[i - 1][1]
                    q2.dst[side] = np.concatenate([t3[0][PLACE], t3[1][PLACE]]).reshape(64, 32)
                    if not (t3[2][PLACE].reshape(32, 32)[8] == 1).all():
                        q2.notes.append(f'{"GCC" if side == "ref" else "under test"}: lanes left disabled')
            left = [q for q in todo if f'{q[0]}@{q[1]}' not in ran]
            if not left and 'end' in text:
                return
            if not left or not begun or begun[-1] in ran:
                raise SystemExit('extra inputs: the run ended outside any program:\n' + '\n'.join(text[-5:]))
            # As V3 does: note why the simulator stopped at this one, and go on behind it with a new start.
            n, i = begun[-1].split('@')
            out[n].more[int(i) - 1][1].why[side] = next((w for w in text if 'ERROR' in w or w.startswith('stuck')), ' | '.join(text[-3:]))[:400]
            todo = [q for q in left if q[:2] != (n, int(i))]

    groups = [(side, int(m[1])) for side in (('test',) if o.meaning else ('ref', 'test')) for f in os.listdir(f'{kept}/{side}') if (m := re.fullmatch(r'math(\d+)\.elf', f))]
    with ThreadPoolExecutor(int(os.environ.get('JOBS', 32))) as ex:
        list(ex.map(lambda g: group(*g), groups))


def reason(why):
    """A compiler's refusal without names and places, to count them by kind."""
    why = re.sub(r'^does not build: ', '', why)
    m = re.search(r'(internal compiler error: .*?|error: .*?)(?=, at |\s\||/opt/|/tmp/|$)', why)
    return (m[1] if m else why)[:100].strip(' :|')


def first(a, b, ok):
    vec, lane = np.argwhere((a != b) & ok)[0]
    return f'dst_reg[{vec}] lane {lane}: {a[vec, lane]:08x}, not {b[vec, lane]:08x}'


class OverTime(Exception):
    pass


def judge(body, x, q, o, explain=True):
    """compared() with a time limit, so that no program can stop a run. One that needs more has the verdict 'over time', which is a failure.
    Computing time, not the clock: a busy machine changes nothing."""
    def stop(*_):
        raise OverTime
    before = signal.signal(signal.SIGVTALRM, stop)
    signal.setitimer(signal.ITIMER_VIRTUAL, LIMIT)
    try:
        return compared(body, x, q, o, explain)
    except lang.Undecided as e:
        return 'not decided', f'{e}. Nothing is known about the compiler', []
    except OverTime:
        return 'over time', f'the check of one input takes more than {LIMIT} s of computing time. Nothing is known about the compiler', []
    finally:
        signal.setitimer(signal.ITIMER_VIRTUAL, 0)
        signal.signal(signal.SIGVTALRM, before)


def compared(body, x, q, o, explain=True):
    """(verdict, text, merge rules). 'GCC is wrong': by a listed fault, which the text names. The other side is right, and that is what counts (ADR-012).
    Verdicts besides OK: 'test refuses', 'stops', 'lanes off', 'test wrong', 'reference wrong',
    'both wrong', 'merges differently'. judge() adds 'not decided' and 'over time', which are failures of this check and not of a compiler."""
    if o.meaning:
        q.why.pop('ref', None)
        q.dst.pop('ref', None)
        if 'test' in q.dst:
            q.dst['ref'] = q.dst['test']
            q.obj['ref'] = q.obj['test']  # also what explained() looks at
        q.notes = [n for n in q.notes if n.startswith('under test')]
        if 'UnsupportedFunctionality' in q.why.get('test', ''):  # says nothing about the compiler, and there is no reference that would tell
            return 'refused', 'simulator: ' + q.why['test'].split('UnsupportedFunctionality: ')[1][:60], []
    if 'ref' in q.why and 'does not build' in q.why['ref']:
        return 'refused', reason(q.why['ref']), []
    if 'test' in q.why and 'does not build' in q.why['test']:
        return ('refused' if o.refuse else 'test refuses'), reason(q.why['test']), []
    if o.reference and 'UnsupportedFunctionality' in q.why.get('test', ''):  # the two merge differently, so only one may need it
        return 'refused', 'simulator: ' + q.why['test'].split('UnsupportedFunctionality: ')[1][:60], []
    if 'UnsupportedFunctionality' in q.why.get('ref', ''):
        return 'refused', 'simulator: ' + q.why['ref'].split('UnsupportedFunctionality: ')[1][:60], []
    if q.why:
        return 'stops', '; '.join(f'{s}: {w}' for s, w in q.why.items()), []
    if q.notes:
        return 'lanes off', '; '.join(q.notes), []
    want = lang.run(body, x, ir=o.llvm_ir)
    ok = want.ok.copy()  # lanes that are defined in the meaning of the program and in every reading of its merges accepted here

    def side(s, plain):
        got = q.dst[s]
        if not ((got != want.dst) & want.ok).any():
            return []
        return None if plain or not explain else explained(body, x, q, s, o, ok)
    ref, test = side('ref', False), side('test', o.plain)
    differ = ((q.dst['ref'] != q.dst['test']) & ok).any()
    if ref is None and test is None and not o.meaning:
        return 'both wrong', 'both give ' + first(q.dst['test'], want.dst, want.ok), []
    if ref is None and not o.meaning:
        text = 'GCC gives ' + first(q.dst['ref'], want.dst, want.ok) + '; the compiler under test is right'
        fault = listed(body, x, q, want, o) if explain else None
        return ('GCC is wrong', f'{fault}: {text}', test) if fault else ('reference wrong', text + '. No listed fault of GCC explains it', [])
    if test is None:
        return 'test wrong', 'under test gives ' + first(q.dst['test'], want.dst, want.ok), []
    rules = sorted(set(ref) | set(test))
    if not differ:
        return 'same', '', rules
    if o.strict:
        return 'merges differently', f'only merging differs, by {", ".join(rules)}: ' + first(q.dst['test'], q.dst['ref'], ok), rules
    return 'merging', '', rules


def explained(body, x, q, side, o, ok=None):
    """The merge rules that explain this side's result, or None. ok: see lang.explain."""
    vec = modelled(q, side)
    return None if isinstance(vec, str) else lang.explain(body, x, q.dst[side], vec, ir=o.llvm_ir, ok=ok)


def listed(body, x, q, want, o):
    """The ID of the listed fault of GCC that gives exactly GCC's result, or None. The fault is modelled, not guessed from the form of the program.
    Only FND-041 is here: the generator makes no other listed form unless it is asked to, and then GCC is no reference (Options.meaning)."""
    vec = modelled(q, 'ref')
    if not isinstance(vec, str) and any(lang.explain(body, x, q.dst['ref'], vec, ir=o.llvm_ir, reuse=n) is not None for n in sorted(want.distances)):
        return 'FND-041'


def released(body, some=None, front=False):
    """The program with the sfpwritelreg behind the statements that Ln was held over, for the registers in `some` or for all, and with the config writes among those statements in front of
    everything. A config write of a value that a raw load gave gets a load of its own."""
    first = {v: (t, row) for q in body[:1] if q[0] == 'in' for v, t, _, row in q[1]}
    out, moved = [], []
    for q in body:
        if q[0] != 'out' or len(q) < 3:
            out.append(q)
            continue
        rest = []
        for p in q[2]:
            if not front or p[0] != 'prgm':
                rest.append(p)
            elif p[2][0] == 'v' and p[2][1] in first:
                t, row = first[p[2][1]]
                moved += [['decl', f'own{len(moved)}', t, ['ld', t, lang.LOADS[t][0], row]], [*p[:2], ['v', f'own{len(moved)}']]]
            else:
                moved.append(p)
        stay = [p for p in q[1] if some is not None and p[1] not in some]
        out += ([['out', stay, rest, False]] if stay and rest else [*rest, ['out', stay]] if stay else rest) + [['out', [p for p in q[1] if p not in stay]]] * (len(stay) < len(q[1]))
    return moved + out


def hold_ended(programs, o, seed, inputs):
    """FND-069: the names of the programs, of those that GCC gets wrong, in which it is wrong because it does not hold a register that sfpwritelreg wrote over a statement without a vector result
    (interfaces.md, section 8, point 1). It takes the register for what the statement needs for a moment: a constant, the L0 of SFPCONFIG, the difference of an integer comparison.
    As with old_fault(), there is a change that keeps the meaning and takes this form away, and GCC must be right with it. GCC refuses some changed programs for lack of
    registers, so more changes follow: only some of the registers, and config writes at the start."""
    found, left = set(), programs
    for more in (False, True):
        tries = []
        for name, body, x in left:
            want = lang.run(body, x)
            registers = sorted({p[1] for q in body if q[0] == 'out' and len(q) > 2 for p in q[1]})
            some = [c for n in range(len(registers) + 1) for c in itertools.combinations(registers, n)] if more else [None]
            for k, b in enumerate(released(body, c, front) for front in (False, True)[:1 + more] for c in some):
                try:
                    new = lang.run(b, x)
                except (lang.Bad, KeyError):
                    continue
                if b != body and not ((new.dst != want.dst) & want.ok).any() and (new.ok == want.ok).all():
                    tries.append((f'{name}.{k}', b, x))
        for i in range(0, len(tries), 1920):
            with Folder() as work:
                part = tries[i:i + 1920]
                res = v3(part, Options(None, o.opt, meaning=True), work, seed, inputs)
                found |= {n.split('.')[0] for n, b, x in part if of_reference(b, x, res[n], Options(meaning=True)) == 'right'}
        left = [p for p in left if p[0] not in found]
    return found


def outcome(q, side, whole=False):
    """What a compiler made of a program: a hash of its code, or why it refused. whole: of the object file, byte by byte."""
    if 'does not build' in q.why.get(side, ''):
        return reason(q.why[side])
    if whole:
        return hashlib.sha256(open(q.obj[side], 'rb').read()).hexdigest()[:12]
    text = subprocess.run([GXX[:-3] + 'objdump', '-dr', q.obj[side]], capture_output=True, text=True, check=True).stdout
    return hashlib.sha256(text.split('\n', 3)[3].encode()).hexdigest()[:12]  # without the lines that name the file


def outcomes(body, x, o, times=10):
    """GCC's side of one program, built again and again by check V3 itself, and how often each outcome came. GCC 7.94.0 does not always give the same
    answer to the same file (FND-048)."""
    with Folder() as work:
        got = v3([(f'again_{k:03}', body, x) for k in range(times)], o, work)
        return collections.Counter(outcome(q, 'ref') for q in got.values())


def first_line(q, body, x, o):
    want = lang.run(body, x, ir=o.llvm_ir)
    return 'GCC gives ' + first(q.dst['ref'], want.dst, want.ok) if ((q.dst['ref'] != want.dst) & want.ok).any() else 'another input shows it'


def copies_itself(body, inside=False):
    """Whether a C++ branch or loop has an assignment x = x."""
    if not isinstance(body, list):
        return False
    if inside and len(body) == 3 and body[0] == 'set' and body[2] == ['v', body[1]]:
        return True
    return any(copies_itself(q, inside or bool(body) and body[0] in ('when', 'for')) for q in body)


def reads(q, name):
    """Whether a statement or expression reads a variable."""
    return isinstance(q, list) and (q == ['v', name] or any(reads(p, name) for p in (q[2:] if q[:1] in (['set'], ['decl']) else q)))


def sets_late(body):
    """Whether a variable gets two values, the second perhaps made from the first, is then used in a C++ if, and gets another in a C++ if inside that one (FND-056)."""
    def inner(q, name):
        return any(p[0] == 'when' and any(r[:2] == ['set', name] or inner(r, name) for b in lang.bodies(p) for r in b) or p[0] != 'when' and inner(p, name)
                   for b in lang.bodies(q) for p in b)
    values = collections.Counter()
    for q in body:
        if q[0] == 'when' and any(n > 1 and reads(q, name) and inner(q, name) for name, n in values.items()):
            return True
        if q[0] == 'set' or q[0] == 'decl' and q[3]:
            values[q[1]] += 1
    return any(sets_late(b) for q in body for b in lang.bodies(q))


def copies_fresh(body, empty=(), inside=False):
    """Whether a variable y that was declared without a value is set in a condition, and then copied there with x = y (FND-059, the silent form of MSK-066)."""
    empty, fresh = set(empty), set()
    for q in body:
        if q[0] == 'decl' and not q[3]:
            empty.add(q[1])
        if q[0] == 'set' and inside:
            if q[2][0] == 'v' and q[2][1] in fresh - {q[1]}:
                return True
            fresh |= {q[1]} & empty
        if any(copies_fresh(b, empty, inside or q[0] in ('if', 'block')) for b in lang.bodies(q)):
            return True
    return False


def overwritten(body, x, o):
    """The ID of the listed fault that makes GCC's result wrong, or None. All are of tree pass rvtt_live: GCC must be wrong again when it builds the program
    again, and right with that pass off. For FND-048 it must be right without rvtt_combine too, and the program has an x = x in a C++ branch or loop. For
    FND-056 the program has the form of sets_late(), for FND-059 that of copies_fresh(). Without the form other faults of the same passes would count too."""
    def right(off):
        o2 = copy.copy(o)
        o2.ref_args = o.ref_args + (f' -fdisable-tree-rvtt_{off}' if off else '')
        with Folder() as work:
            q = v3([('without', body, x)], o2, work)['without']
            want = lang.run(body, x, ir=o.llvm_ir)
            return None if 'ref' not in q.dst else not ((q.dst['ref'] != want.dst) & want.ok).any() or explained(body, x, q, 'ref', o2) is not None
    one, two, three = copies_itself(body), sets_late(body), copies_fresh(body)
    if not (one or two or three) or right('') is not False or right('live') is not True:
        return None
    return 'FND-048' if one and right('combine') else 'FND-056' if two else 'FND-059' if three else None


def rewritten(q, change):
    """The program with `change` made to every list in it, from the inside out."""
    return change([rewritten(p, change) if isinstance(p, list) else p for p in q])


def signs(q):
    """-a as as<vFloat>(as<vInt>(a) ^ INT_MIN), which GCC does not fold into a product."""
    return ['op', 'asIF', None, ['op', 'ixor', None, ['op', 'asFI', None, q[3]], ['c', 'I', 0x80000000]]] if q[:2] == ['op', 'fneg'] else q


KEEP = ['st', 'I32', 31, ['ld', 'I', 'I32', 31]]  # changes nothing, and is an instruction that needs the lanes of the place where it stands


def tails(q):
    """A store behind every v_if that ends in an SFPCOMPC and stands in another v_if, v_block or loop, and every such v_elseif as a v_if with a store behind it
    in the v_else. Not only behind the last statement: what follows may be a value that nobody uses, and then it is gone."""
    ends = lambda c: bool(lang.flips(c) or lang.fence(c)[0])
    behind = lambda b: [p for t in b for p in ([t, KEEP] if t[0] == 'if' and any(ends(c) for c, _ in t[1]) or t[0] == 'for' else [t])]
    if q[:1] == ['if']:
        arms, last = [[c, behind(b)] for c, b in q[1]], q[2] and behind(q[2])
        for i in range(len(arms) - 1, 0, -1):
            if ends(arms[i][0]):
                arms, last = arms[:i], [['if', arms[i:], last], KEEP]
        return ['if', arms, last]
    return ['block', behind(q[1])] if q[:1] == ['block'] else ['for', *q[1:4], behind(q[4])] if q[:1] == ['for'] else q


def fenced(q):
    """v_and (c), and what follows it, as v_if (c) with that inside and a store behind it. Not in the body of a loop, where a v_and also
    holds in the next round, and not in front of a v_elseif or v_else, which also run in the lanes that the v_and switched off."""
    def body(b):
        for i in range(len(b) - 1, -1, -1):
            if b[i][0] == 'narrow':
                b = [*b[:i], ['if', [[b[i][1], b[i + 1:]]], None], KEEP]
        return b
    if q[:1] == ['if']:
        return ['if', q[1], body(q[2])] if q[2] else ['if', [*q[1][:-1], [q[1][-1][0], body(q[1][-1][1])]], q[2]]
    return ['block', body(q[1])] if q[:1] == ['block'] else q


def unknown(q):
    """Constants whose minus GCC 7.76.0 loses, as values that it cannot know: those that one SFPLOADI makes and whose negative does not fit into 12 bits."""
    if q[:1] in (['c'], ['num']):
        w = q[2] & 0xffffffff
        if (w < 1 << 16 or w >= 0xffff8000 or w & 0xffff == 0) and not (w <= 0x800 or w >= 0xfffff801):
            hidden = ['rt', 'F' if q[1] == 'F' else 'I', w]
            return hidden if q[1] in 'FI' else ['op', 'asI' + q[1], None, hidden]
    return q


# PAS-sfpi767_10 (FND-060): an inner `v_if (a <= b)` works on the lanes of the outer one's start. MSK-034: the same for v_and, there with `<=` too.
# FND-062: the minus of a constant is lost, also in a comparison of two constants.
OLD_FAULTS = {'7.67.0': {'PAS-sfpi767_6': signs, 'PAS-sfpi767_10': tails, 'MSK-034': fenced}, '7.76.0': {'FND-062': unknown}}


def old_fault(body, x, o):
    """The IDs of the listed faults of this older GCC that make its result wrong, or None. Each has a change that keeps the meaning and takes the fault's form
    away, and GCC must be right with it. Few changes are tried before many."""
    want, faults = lang.run(body, x), OLD_FAULTS[lang.OLD]

    def right(b):
        new = lang.run(b, x)
        if ((new.dst != want.dst) & want.ok).any() or (new.ok != want.ok).any():
            return False  # the change does not keep the meaning, so it shows nothing
        with Folder() as work:
            q = v3([('changed', b, x)], o, work)['changed']
            return 'ref' in q.dst and (not ((q.dst['ref'] != new.dst) & new.ok).any() or explained(b, x, q, 'ref', o) is not None)
    for n in range(1, len(faults) + 1):
        for some in itertools.combinations(faults, n):
            b = body
            for i in some:
                a, b = b, rewritten(b, faults[i])
                if a == b:
                    break  # this fault's form is not in the program
            else:
                if right(b):
                    return ' and '.join(some)


def unsteady(program, q, o, verdict):
    """If GCC's result is in doubt: (the outcomes of ten more builds, the verdict and text without GCC), or None if GCC always does the same.
    Then only the program's meaning judges the compiler under test. That side is never built again to get a pass. If both sides are GCC, neither
    counts. If GCC is always wrong in the same way and that is FND-048, FND-056 or FND-059, the verdict says so, also where GCC is on both sides. Where only the side under test is wrong by the meaning, GCC's result changes nothing, so nothing is built again."""
    both = o.cc in (None, GXX)
    if verdict not in ('reference wrong', 'both wrong', 'merges differently', 'GCC is wrong') and not (both and verdict == 'test wrong'):
        return None
    name, body, x = program
    seen = outcomes(body, x, o) + collections.Counter([outcome(q, 'ref')])
    if len(seen) == 1:
        if o.reference:
            fault = verdict == 'reference wrong' and old_fault(body, x, o)
            return (seen, ('GCC is wrong', f'{fault}: GCC is right if the form is written in another way: {first_line(q, body, x, o)}')) if fault else None
        if (verdict == 'reference wrong' or both and verdict == 'both wrong') and (fault := overwritten(body, x, o)):
            return seen, ('GCC is wrong', f'{fault}: GCC is right with rvtt_live off{", and with rvtt_combine off" if fault == "FND-048" else ""}: {first_line(q, body, x, o)}')
        return None
    alone = copy.copy(o)
    alone.meaning, alone.strict = True, False
    return seen, ('same', '') if both else judge_all(body, x, q, alone)[:2]


def judge_all(body, x, q, o, explain=True):
    """judge() for every input: (verdict, text, merge rules, the input it is about). The first input that fails decides.
    If the simulator lacks something that the reference reaches only with an extra input, that input is left out."""
    rules, merging, fault = set(), None, ''
    for i, (x2, q2) in enumerate([(x, q), *q.more]):
        verdict, text, r = judge(body, x2, q2, o, explain)
        if verdict not in OK or i == 0 and verdict == 'refused':
            return verdict, text + (f' (input {i})' if i else ''), r, x2
        rules |= set(r)
        merging = merging or verdict == 'merging'
        fault = fault or verdict == 'GCC is wrong' and text
    if fault:
        return 'GCC is wrong', fault, sorted(rules), x
    return 'merging' if merging else 'same', '', sorted(rules), x


def of_reference(body, x, q, o):
    """Whether GCC's own result is what the program means, where GCC is no reference: 'right', 'wrong' or 'no result'. For the count only."""
    if 'ref' not in q.dst:
        return 'no result'
    gcc, alone = Result(q.name), copy.copy(o)
    gcc.dst, gcc.obj, gcc.wrote = {'test': q.dst['ref']}, {'test': q.obj['ref']}, q.wrote
    gcc.notes = ['under test' + n[3:] for n in q.notes if n.startswith('GCC')]
    alone.llvm_ir = None  # GCC got the C++ program
    return 'right' if judge(body, x, gcc, alone)[0] in OK else 'wrong'


def modelled(q, side='test'):
    """The mask model's run of the object that V3 ran, from the same Dst. Returns the Vector, or the text of the fault."""
    try:
        return model.run(q.obj[side], q.wrote)
    except (model.Fault, model.Unknown) as e:
        return f'{type(e).__name__}: {e}'


class Folder:
    """A work folder in the container's own /tmp, removed at the end."""

    def __enter__(self):
        self.path = tempfile.mkdtemp(prefix='t1-', dir='/tmp')
        return self.path

    def __exit__(self, *_):
        shutil.rmtree(self.path, ignore_errors=True)


def mixed(shares, seed, live, depth):
    """Endless names, drawn from several profiles in fixed proportion."""
    each = {p: gen.names(p, None, seed, live, depth) for p in shares}
    order = [p for p, n in shares.items() for _ in range(n)]
    for p in itertools.cycle(order):
        yield next(each[p])


def make(name):
    body, x, _ = gen.make(name)
    return name, body, x
