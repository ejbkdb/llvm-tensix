#!/usr/bin/env python3
"""Shows that run.py counts a refusal for registers apart from every other failure, and that both are failures: one is enough for FAIL and exit 1. Shows also that
the file with the names of the refused programs has each of them, and that --again asks for those that GCC builds.

The verdicts are invented: run.py gets the names of four programs, and run.one says what became of each. No compiler is judged here.
"""
import contextlib, importlib.util, io, os, shutil, sys, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, HERE + '/../../../tools/trace']
import batch, cover, found, gen
os.environ['EVIDENCE'] = 'off'
os.environ['OUT'] = tempfile.mkdtemp(dir=os.environ['OUT'])
spec = importlib.util.spec_from_file_location('v3_run', HERE + '/run.py')
run = importlib.util.module_from_spec(spec)
sys.modules['v3_run'] = run
spec.loader.exec_module(run)
REAL, FULL = run.one, f'error: {batch.REGISTERS} than there are'
MAKE, V3 = batch.make, batch.v3
SAID = {}
FULL_ALWAYS = set()  # programs whose planted refusal stays when their calls are taken out
OUTPUT = []  # the lines of the last run


def said(args):
    r = list(REAL(args))
    if r[0] in SAID:
        r[1:3], r[7:] = SAID[r[0]][:2], SAID[r[0]][2:] or r[7:]
    return tuple(r)


def apart():
    """Programs that are judged by their meaning: a refusal fails where GCC is right, and is replaced where it is not."""
    ours, theirs, bad = ('test refuses', FULL, 'right'), ('test refuses', FULL, 'wrong'), 0
    SAID.clear()
    names = [n for n in gen.names('push', 40, 1, (1, 4), 6)][:4]
    for what, verdicts, code, listed in (
            ('none is refused', [], 0, []), ('one refusal', [ours], 1, ['GCC builds it right']), ('a wrong result', [('test wrong', 'planted', 'right')], 1, []),
            ('a refusal and a wrong result', [ours, ('test wrong', 'planted', 'right')], 1, ['GCC builds it right']),
            ('the mask model differs', [('model differs', 'planted', 'right')], 1, []),
            ('another refusal', [('test refuses', 'error: cannot select', 'right')], 1, []),
            ('refused where GCC is wrong: replaced, so programs are missing', [ours, theirs], 1, ['GCC builds it right', 'GCC is wrong'])):
        SAID.update({n: ('same', '', 'right') for n in names})
        SAID.update(zip(names, verdicts))
        got, last = result('--pushed', '--name', *names)
        path = OUTPUT[-2].split(': ')[1]
        have = [line.strip().split('\t') for line in open(path) if line[0] != '#']
        good = got == code and last.startswith(f'V3 random {"FAIL" if code else "PASS"}:') and have == [[n, k] for n, k in zip(names, listed)]
        bad += not good
        print(f'{"ok  " if good else "FAIL"} judged by meaning, {what}: returns {got}, lists {len(have)}, {last[:150]}')
    # The last file has one program that GCC builds right and one that it does not. Only the first is asked for again.
    before = shutil.copy(path, path + '.before')
    for what, verdict, code, line in (('still refused', ours, 1, 'built now: none'), ('built', ('same', '', 'right'), 0, f'built now: {names[0]}')):
        SAID[names[0]] = verdict
        got, last = result('--pushed', '--again', before)
        good = got == code and OUTPUT[-3] == line and ' of 1 programs agree' in last
        bad += not good
        print(f'{"ok  " if good else "FAIL"} --again, {what}: returns {got}, {OUTPUT[-3]}, {last[:100]}')
    return bad


X = ['decl', 'x', 'I', ['ld', 'I', 'I32', 1]]
END = ['st', 'I32', 40, ['v', 'x']]
STORE = lambda row, e: ['st', 'I32', row, e]
TWICE = ['op', 'iadd', None, ['ld', 'I', 'I32', 2], ['ld', 'I', 'I32', 2]]
MADE = {f'call_l1_d6_{i:012x}': body for i, body in enumerate((
    [X, ['callee', []], END],                                       # a scalar function: refused, and GCC is right
    [X, ['callee', [['st', 'F32', 41, ['c', 'F', 0x3f800000]]]], END],  # stores L10, so no register is written: right only by that
    [X, ['callee', [STORE(41, TWICE)]], END],                       # writes the register that x is in: GCC is wrong
    [X, END, ['callee', [STORE(41, TWICE)]], STORE(42, ['c', 'I', 0])],  # nothing lives over the call
    [X, ['callee', []], END],                                       # scalar, and built
    [X, END]))}


def crafted(name):
    x = np.arange(1024, dtype=np.uint32).reshape(32, 32) + 7
    return (name, MADE[name], x) if name in MADE else MAKE(name)


def with_refusals(programs, o, *args):
    """batch.v3, where the side under test does not build the programs for which SAID has a refusal."""
    out = V3(programs, o, *args)
    for name, body, _ in programs:
        if SAID.get(name, ('',))[0] == 'test refuses' and o.cc and (cover.callees(body) or name in FULL_ALWAYS):
            out[name].why['test'] = 'does not build: ' + FULL
    return out


def calls():
    """--raw call: each class of refusal is counted where it belongs. What GCC makes of the programs is real, only LLVM's refusals are planted."""
    SAID.clear()
    names = list(MADE)
    SAID.update({n: ('test refuses', FULL) for n in names[:4]} | {n: ('same', '') for n in names[4:]})
    FULL_ALWAYS.add(names[3])
    run.make, run.batch.v3 = crafted, with_refusals
    try:
        got, last = result('--raw', 'call', '--name', *names)
    finally:
        run.make, run.batch.v3 = MAKE, V3
    said_of = [x.rsplit('. ', 1)[1] for n in names for x in OUTPUT if x.startswith(f'FAIL {n}: test refuses: ')]
    line = next(x for x in OUTPUT if x.startswith('by the called functions: '))
    want = 'by the called functions: no call, right: 1; scalar functions, refused, GCC right: 1; scalar functions, right: 1; ' \
        'vector functions, refused, GCC right: 2; vector functions, refused, GCC wrong or without a result: 1'
    good = got == 1 and line == want and ' 3 programs that GCC builds are refused' in last and '. 1 of the refused programs that GCC builds are right in GCC only because' in last and 'Another 1 programs' in last \
        and '. 2 of the refused programs that GCC builds are built when their calls are taken out' in last and said_of == ['Built without its calls', 'Built without its calls', 'Refused without its calls too']
    print(f'{"ok  " if good else "FAIL"} --raw call, each class of refusal: returns {got}, {line}, {last[:600]}')
    return not good


def held():
    """FND-069: GCC's own fault with registers that it does not hold is named, and a program that is wrong for another reason is not."""
    load, other = ['decl', 'y', 'I', ['ld', 'I', 'I32', 3]], found.CASES['copied_then_lost'][3]
    x = np.arange(1024, dtype=np.uint32).reshape(32, 32) + 7
    hold = lambda *q: [X, load, ['out', [['x', 0, 41]], list(q), False]]
    programs = {'constant': hold(STORE(42, ['c', 'I', 5])), 'config_constant': hold(['prgm', 1, ['c', 'I', 5]]), 'config_variable': hold(['prgm', 1, ['v', 'y']]),
                'comparison': [X, load, ['out', [['y', 0, 41]], [['if', [[['cmp', 'lt', 'I', ['v', 'x'], ['v', 'y']], [STORE(42, ['v', 'x'])]]], None]], False]],
                'other_fault': other, 'other_fault_and_held': other + [['decl', 'z', 'I', ['ld', 'I', 'I32', 1]], ['out', [['z', 7, 41]], [STORE(42, ['v', 'z'])], False]]}
    o = batch.Options(None, meaning=True)
    named = [(n, b, x) for n, b in programs.items()]
    with batch.Folder() as work:
        res = batch.v3(named, o, work, 1, 1)
        wrong = {n for n, b, _ in named if batch.of_reference(b, x, res[n], o) == 'wrong'}
    got = batch.hold_ended(named, o, 1, 1)
    good = wrong == set(programs) and got == set(list(programs)[:4])
    print(f'{"ok  " if good else "FAIL"} FND-069: GCC is wrong in {sorted(wrong)}, and by this fault in {sorted(got)}')
    return not good


def older():
    """The same with --sfpi, where the GCC of that release is the reference."""
    ours, bad, cc = ('test refuses', FULL), 0, os.environ['LLVM_BUILD'] + '/bin/clang++'
    run.batch.lang.OLD = '7.67.0'
    names = [n for n in gen.names('ocond', 40, 1, (1, 3), 6)][:4]
    for what, verdicts in (('one refusal', [ours]), ('a refusal and a wrong result', [ours, ('test wrong', 'planted')])):
        SAID.clear()
        SAID.update({n: ('same', '') for n in names})
        SAID.update(zip(names, verdicts))
        got, last = result('--sfpi', '7.67.0', '--cc', cc, '--name', *names)
        good = got == 1 and last.startswith('V3 random FAIL:')
        bad += not good
        print(f'{"ok  " if good else "FAIL"} older headers, {what}: returns {got}, {last[:150]}')
    return bad


def result(*args):
    sys.argv, out = ['run.py', '--shrink', '0', *args], io.StringIO()
    with contextlib.redirect_stdout(out):
        code = run.main()
    OUTPUT[:] = out.getvalue().strip().splitlines()
    return code, OUTPUT[-1]


def main():
    names = list(gen.names('cond', 400, 1, (1, 4), 6))
    inside = [n for n in names if run.cover.lookup_inside(gen.make(n)[0])][:1]
    outside = [n for n in names if not run.cover.lookup_inside(gen.make(n)[0])][:3]
    refused, bad = ('test refuses', FULL), 0
    run.one, run.batch.unsteady = said, lambda *_: None
    for what, verdicts, line in (
            ('no failure', {}, None),
            ('two refusals', {inside[0]: refused, outside[0]: refused}, '2 programs that GCC builds are refused for registers (1 with a lookup in a condition). 0 other failures, 0 of them with a wrong result'),
            ('a wrong result among them', {inside[0]: refused, outside[0]: refused, outside[1]: ('test wrong', 'planted')},
             '2 programs that GCC builds are refused for registers (1 with a lookup in a condition). 1 other failures, 1 of them with a wrong result'),
            ('another refusal', {outside[0]: ('test refuses', 'error: cannot select'), outside[1]: ('stops', 'planted')},
             '0 programs that GCC builds are refused for registers (0 with a lookup in a condition). 2 other failures, 0 of them with a wrong result')):
        SAID.clear()
        SAID.update(verdicts)
        failed, last = result('--conditions', '6', '--name', *inside, *outside)
        good = failed == bool(verdicts) and (line is None and 'PASS' in last or line is not None and line in last)
        bad += not good
        print(f'{"ok  " if good else "FAIL"} {what}: {last}')
    bad += apart() + calls() + held() + older()  # older() last: it changes what a program means
    print('counts PASS' if not bad else 'counts FAIL')
    shutil.rmtree(os.environ['OUT'])
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
