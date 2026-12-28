#!/usr/bin/env python3
"""Shows that a run cannot pass without conditions that were asked for, and cannot stand still.

  test_draw.py [--count 40]

It plants the fault that B3 found in --ir: the names come from a profile without conditions, whatever was asked for. checks/v3/gen/run.py and
checks/masks/run.py must then fail, and for that reason alone. Without the fault the same runs must pass. GCC on both sides.
The LLVM IR profiles must draw on purpose what is rare otherwise: conditions with arithmetic inside, products of two constants in a sum,
instructions pushed by the program itself for the profiles that have them, raw code that writes L0 to L7, values changed just before an instruction with fixed registers reads them, and a sum that is assigned to the variable just made from its product.
Then it plants a merge check that never ends. Both runs must end, fail, and name the program (the hang of cond_l8_d6_c7bee9a78d0f, FND-039).
"""
import argparse, contextlib, importlib.util, io, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ['EVIDENCE'] = 'off'  # runs that are meant to fail
import numpy as np
import batch, cover, gen, lang


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, HERE + path)  # both files are called run.py
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # the worker processes look it up
    spec.loader.exec_module(module)
    return module


run, masks = load('v3_run', '/run.py'), load('masks_run', '/../../masks/run.py')
WHY = 'conditions were asked for, and no program had one'


def failed(module, argv):
    out, sys.argv = io.StringIO(), ['run.py', *argv]
    with contextlib.redirect_stdout(out):
        bad = module.main()
    text = out.getvalue()
    return bad, WHY in text, 'FAIL ' in text.replace('FAIL ' + WHY, '').replace('PASS', '').split('the programs:')[0]


def forever(body, *rest, real=lang.run, **more):
    """lang.run, but the judgement never ends. Making and writing a program goes on as before."""
    if sys._getframe(1).f_code.co_name == 'compared':
        while True:
            pass
    return real(body, *rest, **more)


def drawn(profile, n):
    c = cover.Drawn()
    for name in gen.names(profile, n, 1, (1, 8), 6):
        c.add(gen.make(name)[0])
    return c.n


# Raw code that writes a register needs a reservation ("Raw code and fixed registers", spec/interfaces.md, section 8, points 3 and 5): (what, parts, variables made from
# registers, is it a program). A part: [statements, reserved in front, given, words, reserved behind]. The variable t is stored, u is not.
CONST, STORE = ['loadi', 3, [], 7], ['st', 'I32', 40, ['c', 'I', 1]]
OTHER = ['loadi', 2, [], 7]
RESERVED = (
    ('none', [[[], [], [], [CONST], []]], [], False),
    ('given in front', [[[], [], [[3, 'v']], [CONST], []]], [], True),
    ('reserved in front', [[[], [3], [], [CONST], []]], [], True),
    ('reserved behind', [[[], [], [], [CONST], [3]]], [], True),
    ('read behind', [[[], [], [], [CONST], []]], [['t', 'I', 3]], True),
    ('read behind, and nobody uses it', [[[], [], [], [CONST], []]], [['u', 'I', 3]], False),
    ('only other registers', [[[], [2], [[4, 'v']], [CONST], [5]]], [], False),
    ('behind an operation of the program', [[[], [], [], [CONST], []], [[STORE], [3], [], [], []]], [], True),
    ('behind an operation and other raw code', [[[], [], [], [CONST], []], [[STORE], [], [], [OTHER], [2, 3]]], [], False),
    ('behind other raw code of the same run', [[[], [], [], [CONST], []], [[], [], [], [OTHER], [2, 3]]], [], True),
    ('in front of an operation of the program', [[[], [3], [], [], []], [[STORE], [], [], [CONST], []]], [], False),
    ('given again behind, without a read', [[[], [], [], [CONST], []], [[], [], [[3, 'v']], [], []]], [], False),
    ('read in another part of the same run', [[[], [], [], [CONST], []], [[], [], [], [['mov', 4, [3], None]], [3, 4]]], [], True),
    ('read in the middle of the run, and written again behind it', [[[], [], [], [CONST], []], [[], [], [[4, 3]], [CONST], []]], [], True),
    ('given again behind, and read after that', [[[], [], [], [CONST], []], [[], [], [[3, 'v']], [], []]], [['t', 'I', 3]], False),
    ('read in the middle of another run', [[[], [], [], [CONST], []], [[], [], [[4, 3]], [], []], [[STORE], [], [], [CONST], []]], [], False))


def reserved(parts, takes):
    """Does lang.py take this for a program?"""
    body = [['decl', 'v', 'I', ['c', 'I', 5]], ['run', parts, takes], ['st', 'I32', 41, ['v', 'v']], *[['st', 'I32', 42, ['v', n]] for n, *_ in takes if n == 't']]
    try:
        lang.run(body, np.zeros((32, 32), '<u4'))
        return True
    except lang.Bad:
        return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--count', default='40')
    a = ap.parse_args()
    real, wrong = batch.mixed, []
    for what, module, argv in (('v3/gen/run.py', run, ['--conditions', '6', '--count', a.count]), ('masks/run.py', masks, ['--count', a.count])):
        for planted in (False, True):
            run.mixed = batch.mixed = (lambda shares, *rest: real({'arith': 1}, *rest)) if planted else real
            bad, why, other = failed(module, argv)
            good = (bool(bad), why, other) == (planted, planted, False)
            print(f'{"ok  " if good else "FAIL"} {what}{", no conditions drawn" if planted else ""}: {"fails" if bad else "passes"}{" for that reason" if why else ""}')
            wrong += [what] * (not good)
    run.mixed = batch.mixed = real
    fixed = [k for k in cover.Drawn().n if 'just before' in k and 'SFPTRANSP' not in k]  # that one needs 8 live values of one type
    pushed = [k for k in cover.Drawn().n if 'pushed' in k]
    written = [f'with {k}' for k in cover.WRITTEN]
    placed = [f'with {k}' for k in cover.PLACED]
    raw = [f'with {k}' for k in cover.RAW]
    recorded = [f'with {k}' for k in cover.RECORDED]
    chosen = [f'with {k}' for k in cover.CHOSEN]
    call = [f'with {k}' for k in cover.CALLS]
    branched = [f'with {k}' for k in cover.BRANCHED]
    for profile, needs in (('creg', written), ('lreg', placed), ('raw', raw), ('replay', recorded), ('chosen', raw + chosen), ('call', call), ('branched', raw + branched), ('push', pushed), ('irpush', pushed), ('ir', fixed + ['with a product of two constants in a sum', 'with vFloat x = a * b; x = x + c']), ('ircond', [k for k in cover.Drawn().n if 'SFPTRANSP' not in k and k not in pushed + written + placed + raw + recorded + chosen + call + branched]), ('arith', fixed), ('cond', fixed)):
        n = drawn(profile, 200)
        few = [k for k in needs if n[k] < 5]  # a depth of 5 counts too
        print(f'{"FAIL" if few else "ok  "} 200 programs of profile {profile}: ' + ', '.join(f'{k} {v}' for k, v in n.items()))
        wrong += few
    for what, parts, takes, program in RESERVED:
        good = reserved(parts, takes) == program
        print(f'{"ok  " if good else "FAIL"} raw code writes a register. Reservation: {what}. {"A program" if program else "No program"}')
        wrong += [what] * (not good)
    batch.LIMIT, lang.run = 1, forever
    for what, module, argv in (('v3/gen/run.py', run, ['--name', 'cond_l2_d2_000000000001']), ('masks/run.py', masks, ['--count', '1'])):
        out, sys.argv = io.StringIO(), ['run.py', *argv]
        with contextlib.redirect_stdout(out):
            bad = module.main()
        good = bad and re.search(r'^FAIL \w+_l\d_d\d_[0-9a-f]{12}: over time: ', out.getvalue(), re.M)
        print(f'{"ok  " if good else "FAIL"} {what}, a check that never ends: {"fails and names the program" if good else "not as expected"}')
        wrong += [what] * (not good)
    print(f'drawn programs {"FAIL" if wrong else "PASS"}')
    return bool(wrong)


if __name__ == '__main__':
    sys.exit(main())
