#!/usr/bin/env python3
"""The small programs that show each fault of GCC which the generator found, run again on the simulator.

  found.py [--cc compiler] [--only name ...]

With GCC (default) a case passes if GCC still does what is recorded here: a wrong result in a defined lane, or a refusal with this text. The
variant of a case, a program with the same meaning in another form, must come out right. That shows that the form is at fault, and not the
simulator or the generator's idea of the operation. With clang every program must give what it means (ADR-012), refusals included.
The generator avoids these forms by default, and `run.py --gcc-faults` makes them at random.
Relies on batch.py for the runs and on lang.py for the meaning. Leaves out faults that S2 lists with an example of its own.
"""
import argparse, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, HERE + '/../../../tools/trace']
import batch, evidence, lang

M = 0xffffffff


def ld(k, t='I', layout='I32'):
    return ['ld', t, layout, k]


def v(n):
    return ['v', n]


def c(n, t='I'):
    return ['c', t, n & M]


def cmp(rel, a, n, t='I'):
    return ['cmp', rel, t, v(a), c(n, t)]


def st(k, e, layout='I32'):
    return ['st', layout, 32 + k, e]


def when(cond, then, other=None):
    return ['if', [[cond, then]], other]


ABC = [['decl', n, 'I', ld(k)] for k, n in enumerate('abc')]
TAKE = ['set', 'a', v('b')]
END = [st(0, v('a'))]
OR = ['or', cmp('lt', 'b', -1), cmp('lt', 'a', 0)]
# As the shrinker left it. Without the sum in front it builds.
IN_LOOP = [['decl', 'd', 'I', v('a')], ['set', 'a', ['op', 'iadd', None, v('d'), v('a')]], ['for', 'i', 4, True, [['set', 'x', v('a')]]],
           *END, st(1, v('x'))]
MAN = [['decl', 'f', 'F', ld(0, 'F', 'F32')]]
COPIED = [['decl', 'y', 'I', ld(0)], ['decl', 'x', 'I', v('y')], ['set', 'x', v('y')]]
LOST = [['when', True, [st(2, ['op', 'fneg', None, ['c', 'F', 0x3f800000]], 'Default')], []]]
LATE = [['when', False, [st(1, v('x'), 'F32'), ['when', True, [['set', 'x', ['c', 'F', 0x3f800000]]], []]], []], st(0, v('x'), 'F32')]

# name: (what is wrong, IDs, 'wrong' or the text of the refusal or of the simulator's stop, the program, the variant or None)
def held_at_end(n):
    """A variable in Ln, which nothing reads until the function ends, and a write of a constant to a config register between."""
    return ABC[:1] + [['run', [[[], [], [[n, 'a']], [], []], [[['prgm', 1, c(5)]], [], [], [], []]], []], ['kept', [[n, 41]]]]


LESS = ['if', [[['cmp', 'lt', 'I', v('a'), v('b')], [st(1, v('a'))]]], None]
CASES = {
    'setman_constant': (
        'setman with a constant mantissa: GCC puts 1 in the immediate of SFPSETMAN, which the chip shifts left by 11. Proven on the card (FND-035). The '
        'simulator lacks this immediate and stops, so the wrong value below is the mask model\'s. The card gives the same',
        ['BLT-sfpsetman_i', 'INS-SFPSETMAN'], 'tensix_sfpsetman: imm12_math=1',
        MAN + [st(0, ['op', 'fsetman', None, v('f'), c(1, 'U')], 'F32')],
        MAN + [['decl', 'm', 'U', ld(1, 'U', 'U32')], ['set', 'm', ['op', 'uxor', None, v('m'), v('m')]],
               ['set', 'm', ['op', 'uadd', None, v('m'), c(1, 'U')]], st(0, ['op', 'fsetman', None, v('f'), v('m')], 'F32')]),
    'loop_v_and': (
        'v_and in a loop inside v_if, then an assignment that does not read the old value: lanes that are off lose their value', ['MSK-048'],
        'wrong', ABC + [when(cmp('lt', 'c', 2), [['for', 'i', 2, False, [['narrow', cmp('lt', 'b', 3)], TAKE]]])] + END,
        ABC + [when(cmp('lt', 'c', 2), [['narrow', cmp('lt', 'b', 3)], TAKE, ['narrow', cmp('lt', 'b', 3)], TAKE])] + END),
    'first_set_nested': (
        'a variable without a value, first assigned two conditions deep, then in the outer v_else: the first value is lost', ['MSK-041', 'MSK-042'],
        'wrong', ABC[:1] + [['decl', 'x', 'I', None], when(cmp('ne', 'a', 0), [when(cmp('gt', 'a', 0), [], [['set', 'x', c(7)]])], [['set', 'x', v('a')]]),
                            when(cmp('le', 'a', 0), [st(0, v('x'))])],
        ABC[:1] + [['decl', 'x', 'I', c(0)], when(cmp('ne', 'a', 0), [when(cmp('gt', 'a', 0), [], [['set', 'x', c(7)]])], [['set', 'x', v('a')]]),
                   when(cmp('le', 'a', 0), [st(0, v('x'))])]),
    'v_and_or': (
        'v_and with "or" after other lanes were switched off: lanes that were off come on again', ['MSK-034'], 'wrong',
        ABC + [when(cmp('lt', 'c', 2), [['narrow', OR], TAKE])] + END, ABC + [when(cmp('lt', 'c', 2), [when(OR, [TAKE])])] + END),
    'when_again': (
        'a C++ if inside a condition whose value is tested again later: GCC copies the v_endif and refuses the program', ['MSK-068'],
        "multiple 'v_if' fragments follow", ABC + [when(cmp('lt', 'c', 0), [['when', True, [st(1, v('b'))], [], True]]), ['when', True, [st(2, v('b'))], [], True]] + END,
        ABC + [when(cmp('lt', 'c', 0), [['when', True, [st(1, v('b'))], []]]), ['when', True, [st(2, v('b'))], []]] + END),
    'unset_read': (
        'reading a variable that nothing has set: GCC crashes', ['MSK-069'], 'in gen_reg_rtx',
        ABC + [['decl', 'x', 'I', None], st(1, ['op', 'iadd', None, v('b'), v('x')])] + END,
        ABC + [['decl', 'x', 'I', c(0)], st(1, ['op', 'iadd', None, v('b'), v('x')])] + END),
    'set_in_loop': (
        'an empty variable whose only assignment is in a C++ loop: GCC can crash, though a path has set it', ['MSK-069'], 'in gen_reg_rtx',
        ABC[:1] + [['decl', 'x', 'I', None], *IN_LOOP], ABC[:1] + [['decl', 'x', 'I', c(0)], *IN_LOOP]),
    'self_assign': (
        'x = x before a C++ if and in it: GCC crashes', ['MSK-070'], 'in insert_value_copy_on_edge',
        ABC[:1] + [['decl', 'x', 'I', c(5)], ['set', 'x', v('x')], ['when', True, [['set', 'x', v('x')]], []], st(1, v('x'))] + END,
        ABC[:1] + [['decl', 'x', 'I', c(5)], ['when', True, [['set', 'x', v('x')]], []], st(1, v('x'))] + END),
    'denormal_reuse': (
        'a store as F32 turns a denormal into zero, but GCC goes on with the register instead of loading the value again (FND-041)', ['PAS-schedule'], 'wrong',
        [['decl', 'f', 'F', ['op', 'asUF', None, ld(0, 'U', 'U32')]], st(0, v('f'), 'F32'), st(1, ld(32, 'U', 'U32'), 'U32')],
        [['decl', 'f', 'F', ['op', 'asUF', None, ld(0, 'U', 'U32')]], st(0, v('f'), 'F32'), st(2, v('f'), 'F32'), st(1, ld(32, 'U', 'U32'), 'U32')]),
    'config_kept': (
        'a variable set from a config register, which is then written again: the variable has the new value, because GCC reads the register where the variable is used',
        ['FND-042', 'BLT-sfpreadlreg', 'BLT-sfpwriteconfig_v'], 'wrong',
        ABC[:2] + [['prgm', 2, v('a')], ['decl', 'x', 'I', ['pr', 2]], ['prgm', 2, v('b')], st(0, v('x'))],
        ABC[:2] + [['prgm', 2, v('a')], ['decl', 'x', 'I', ['pr', 2]], st(0, v('x')), ['prgm', 2, v('b')]]),
    'constant_from_if': (
        'x is -1.0, is used, and is set to 0.0 in a C++ if that does not run: the use before it gets the 0.0. No message. Seems to need two values that the chip has in registers',
        ['FND-050', 'MSK-071', 'PAS-live', 'PAS-rtl_unspec_prop'], 'wrong', [['decl', 'x', 'F', ['c', 'F', 0xbf800000]], st(1, v('x'), 'F32'), ['when', False, [['set', 'x', ['c', 'F', 0]]], []], st(2, v('x'), 'F32')],
        [['decl', 'x', 'F', ['c', 'F', 0x40200000]], st(1, v('x'), 'F32'), ['when', False, [['set', 'x', ['c', 'F', 0]]], []], st(2, v('x'), 'F32')]),
    'value_not_set': (
        'x gets 1.0 and then 0.0, is used in a C++ if that does not run, and is set in an if inside that one: GCC sets x only in the outer if and stores a register that nothing has set. No message',
        ['FND-056', 'PAS-live'], 'wrong', [['decl', 'x', 'F', ['c', 'F', 0x3f800000]], ['set', 'x', ['c', 'F', 0]], *LATE],
        [['decl', 'x', 'F', ['c', 'F', 0]], *LATE]),
    'neg_one_from_l11': (
        'a function writes 2.0 into L11 by hand, and then -1.0 is stored: GCC takes it from L11 and stores 2.0. In the variant the function writes -1.0', ['FND-058'], 'wrong',
        [['creg', 11, 0x40000000], st(0, ['c', 'F', 0xbf800000], 'F32'), ['creg', 11, 0xbf800000]], [['creg', 11, 0xbf800000], st(0, ['c', 'F', 0xbf800000], 'F32')]),
    'copied_then_lost': (
        'y, declared without a value, is set in a v_if and copied to x there: x gets the value, y does not. No message. Mostly GCC stops at such a copy',
        ['FND-059', 'MSK-066', 'PAS-live'], 'wrong', [['decl', 'x', 'I', c(0)], ['decl', 'y', 'I', None], ['when', False, [when(cmp('ge', 'x', 9), [])], []],
                                                      when(cmp('ge', 'x', 0), [['set', 'y', c(1)], ['set', 'x', v('y')]]), st(1, v('x')), st(0, v('y'))],
        [['decl', 'x', 'I', c(0)], ['decl', 'y', 'I', None], ['when', False, [when(cmp('ge', 'x', 9), [])], []],
         when(cmp('ge', 'x', 0), [['set', 'y', c(1)], ['set', 'x', c(1)]]), st(1, v('x')), st(0, v('y'))]),
    'loop_self_copy': (
        'x = x in a loop, after x was copied twice from another variable, with a negated constant between: the constant goes into the register of x. No message',
        ['FND-048', 'MSK-070', 'PAS-combine', 'PAS-live'], 'wrong', COPIED + [*LOST, ['for', 'i', 3, False, [st(3, c(0)), ['set', 'x', v('x')]]], st(1, v('x'))],
        COPIED + [*LOST, ['for', 'i', 3, False, [st(3, c(0))]], st(1, v('x'))]),
    'config_over_held': (
        'a constant is written to L13 while sfpwritelreg holds L0, and only the end of the function looks at L0: GCC loads the constant into it (interfaces.md, section 8, point 1). '
        'In the variant L3 is held', ['BLT-sfpwritelreg', 'BLT-sfpwriteconfig_v'], 'wrong', held_at_end(0), held_at_end(3)),
    'constant_over_held': (
        'the same with a constant that is stored: GCC loads it into the held L0 (FND-069). In the variant sfpwritelreg stands behind the store', ['BLT-sfpwritelreg'], 'wrong',
        ABC[:1] + [['out', [['a', 0, 41]], [st(1, c(5))], False]], ABC[:1] + [st(1, c(5)), ['out', [['a', 0, 41]]]]),
    'compare_over_held': (
        'the same with a comparison of two integers: GCC puts the difference into the held register (FND-069). In the variant sfpwritelreg stands behind the condition', ['BLT-sfpwritelreg'], 'wrong',
        ABC[:2] + [['out', [['b', 0, 41]], [LESS], False]], ABC[:2] + [LESS, ['out', [['b', 0, 41]]]]),
    'unused_shuffle': (
        'a shuffled value that is written over: GCC writes SFPSHFT2 L8, which its assembler refuses', ['PAS-dce_4', 'BLT-sfpshft2_subvec_shfl1'], 'only registers L0...L7 permitted',
        ABC + [['set', 'a', ['op', 'ror1', None, v('b')]], ['set', 'a', ['op', 'iadd', None, v('b'), v('b')]]] + END,
        ABC + [['set', 'a', ['op', 'ror1', None, v('b')]], st(1, v('a')), ['set', 'a', ['op', 'iadd', None, v('b'), v('b')]]] + END),
}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--cc', default=batch.GXX)
    ap.add_argument('--only', nargs='+', choices=CASES, default=list(CASES))
    a = ap.parse_args()
    evidence.start('v3.found', target='simulator')
    gcc = a.cc == batch.GXX
    r = np.random.default_rng(1)
    x = r.integers(-5, 6, (32, 32)).astype(np.int32)
    x[0, :8] = np.array([1.5, -2.25, 100, -0.1, 3e9, 1e-9, 7, -1], np.float32).view(np.int32)
    x = x.view(np.uint32)
    programs = [(f'found_{n}{tail}', p, x) for n in a.only for tail, p in (('', CASES[n][3]), ('_variant', CASES[n][4])) if p]
    o = batch.Options(a.cc, meaning=True)
    with batch.Folder() as work:
        res = batch.v3(programs, o, work)
        got = {name: batch.judge(body, x, res[name], o) for name, body, _ in programs}
        ran = {name: batch.modelled(res[name]) for name in got if got[name][0] == 'stops'}
    failures = []
    for n in a.only:
        what, ids, outcome, _, variant = CASES[n]
        verdict, text, _ = got[f'found_{n}']
        good = verdict in batch.OK
        shown = (verdict == 'test wrong' if outcome == 'wrong' else outcome in text) if gcc else good
        print(f'{n} ({", ".join(ids)}): {what}\n  {"shown" if gcc and shown else "right" if shown else "NOT AS EXPECTED"}: {verdict} {text}')
        if verdict == 'stops':
            m, want = ran[f'found_{n}'], lang.run(CASES[n][3], x)
            print('  the mask model: ' + (m if isinstance(m, str) else batch.first(m.dst[:64], want.dst, want.ok)))
        if variant:
            verdict, text, _ = got[f'found_{n}_variant']
            shown &= verdict in batch.OK
            print(f'  the variant: {"right" if verdict in batch.OK else "NOT RIGHT: " + verdict + " " + text}')
        if not shown:
            failures.append(n)
    evidence.write('v3.found', target='simulator', seed=1, failures=failures, counts={'cases': len(a.only), 'passed': len(a.only) - len(failures)},
                   ids=sorted({i for n in a.only if n not in failures for i in CASES[n][1]}))
    print(f'found faults {"FAIL" if failures else "PASS"}: {len(a.only) - len(failures)} of {len(a.only)} '
          f'{"behave in GCC as recorded, and their variants are right" if gcc else "compile to what the program means"}')
    return bool(failures)


if __name__ == '__main__':
    sys.exit(main())
