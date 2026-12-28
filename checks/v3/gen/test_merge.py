#!/usr/bin/env python3
"""Shows that lang.explain() accepts what the merge rules give, chains of them too, and nothing that only looks like it.

  test_merge.py [--count 600] [--seed 1] [--late file]

Everything is built by GCC and runs on the simulator.
1. Small programs in which GCC applies one rule after the other. Its result must be explained by the rules named here. Changed results that look
   similar must not be: all signs, the sign of a zero, the last bit, or the bits of a NaN.
2. Random programs with one mode bit of one SFPMAD, SFPADD or SFPMUL flipped in GCC's output (bad/g++, FAULT=sign). That is a merge that no
   rule allows, and it is really in the object. Every result that is neither GCC's nor what the program means without merging must be refused.
3. Random programs of profile arith on a chip that lacks a wait: SFPSETEXP, SFPSETMAN or SFPSETSGN reads its register before the
   multiply-add in front has written it (HAZ-007 to HAZ-009). The model of that is checks/hw/late/late.py. On the card such a result was once
   taken for MRG-006, because it differed only in NaN lanes. No result that differs from the right one may be explained.
"""
import argparse, base64, collections, copy, importlib.util, itertools, json, os, sys, zlib
from concurrent.futures import ProcessPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, HERE + '/../../../tools/trace']
import batch, evidence, gen, lang, model

SGN = np.uint32(1 << 31)
LEFT = .04  # the greatest share of places that bad/g++ may leave out. Seeds 11 and 12 have 1.4% and 1.7%
LATE = os.path.abspath(HERE + '/../../hw/late/late.py')


def zero(x):
    return x & ~SGN == 0


def nan(x):
    return x & ~SGN > 0x7f800000


ALIKE = {'all signs': lambda x: x ^ SGN, 'the signs of zeros': lambda x: np.where(zero(x), x ^ SGN, x),
         'the last bit': lambda x: np.where(zero(x) | nan(x) | (x & ~SGN == 0x7f800000), x, x ^ np.uint32(1)),
         'the bits of NaN': lambda x: np.where(nan(x), x ^ SGN ^ np.uint32(4), x)}


def op(name, *a):
    return ['op', name, None, *a]


A, B, C, MINUS, ONE = *([['v', n] for n in 'abc']), ['c', 'F', 0xbf800000], ['c', 'F', 0x3f800000]
CASES = {  # the expression, and the rules that change a bit of it
    '-1.0 * (a + a), FND-039': (op('fmul', MINUS, op('fadd', A, A)), ['MRG-007', 'MRG-020']),
    '-1.0 * (a * b)': (op('fmul', MINUS, op('fmul', A, B)), []),  # MRG-007 and MRG-019, which change no bit here
    '(a * b + c) * -1.0': (op('fmul', op('fadd', op('fmul', A, B), C), MINUS), ['MRG-007', 'MRG-017', 'MRG-023']),
    '-(-1.0 * a)': (op('fneg', op('fmul', MINUS, A)), ['MRG-003', 'MRG-007']),
    '1.0 * a * b + c': (op('fadd', op('fmul', op('fmul', ONE, A), B), C), ['MRG-017']),
    'c - -1.0 * (a * b)': (op('fsub', C, op('fmul', MINUS, op('fmul', A, B))), ['MRG-017']),
    '-(a * b) - c': (op('fsub', op('fneg', op('fmul', A, B)), C), ['MRG-017']),
    'a + b': (op('fadd', A, B), []),
    'a * b': (op('fmul', A, B), []),
}

# Random programs that an earlier version of lang.explain() called wrong, though GCC only merges (FND-039).
NAMES = ['cond_l3_d6_222c56a719dc', 'cond_l6_d6_42ada4ba0c28', 'cond_l2_d6_c364f6808504', 'cond_l5_d6_db2368e08f3f',
         'cond_l4_d6_f76b2c86b70a',  # x * 1.0 is left out, and an equal x + 0 ran in another loop round
         'cond_l6_d6_4551ebf03c97']  # LLVM aeeb4e9eb, seed 5154: 256 readings, because x * 1.0 ran and could also have been left out


def kept():
    """The true form of -a ran in fewer lanes than another allowed form: `x && -a >= a` (ircond_l1_d6_0185603514ba, LLVM seed 771503)."""
    a = ['v', 'a']
    body = [['decl', 'a', 'F', ['c', 'F', 0]], ['set', 'a', op('fneg', op('fsub', a, a))],
            ['if', [[['and', ['cmp', 'gt', 'I', ['ld', 'I', 'I32', 1], ['c', 'I', 0]], ['cmp', 'ge', 'F', op('fneg', a), a]], []]], [['set', 'a', ONE]]],
            ['st', 'F32', 32, a]]
    x, o = gen.inputs(np.random.default_rng(1), ['int']), batch.Options(batch.GXX, strict=False)
    with batch.Folder() as work:
        q = batch.v3([('kept', body, x)], o, work)['kept']
        why = batch.explained(body, x, q, 'ref', o)
    print(f'{"ok  " if why else "FAIL"} -a in the second half of a condition: explained by {why}')
    return not why


def unset():
    """Merging makes a lane undefined: v1 = -(K * 0) is -0 as written and +0 when merged, and x is set only where v1 < 0. What a compiler leaves in x then
    is its own affair, so two compilers may differ there, and nowhere else (C1, cond_l7_d6_a67c686641f6)."""
    zero = op('fmul', ['c', 'F', 0x3dcccccd], ['v', 'a'])  # not a short constant, because SFPMULI keeps the sign change out (MRG-108)
    body = [['decl', 'a', 'F', ['c', 'F', 0]], ['decl', 'b', 'F', ['ld', 'F', 'F32', 1]], ['set', 'a', op('fneg', zero)], ['decl', 'x', 'F', None],
            ['if', [[['cmp', 'lt', 'F', A, ['c', 'F', 0]], [['set', 'x', B]]]], None], ['st', 'F32', 32, ['v', 'x']], ['st', 'F32', 33, B]]
    x, o, bad = gen.inputs(np.random.default_rng(1), ['int']), batch.Options(batch.GXX), 0
    with batch.Folder() as work:
        q = batch.v3([('unset', body, x)], o, work)['unset']
        want = lang.run(body, x)
        there = want.ok[32].all()  # defined as written. If GCC had not merged, the change of dst_reg[32] below would be an error
        for vec, right in ((32, 'same'), (33, 'test wrong')):
            other = copy.copy(q)
            other.dst = {'ref': q.dst['ref'], 'test': q.dst['ref'].copy()}
            other.dst['test'][vec] ^= 1
            # The changed word is in no instruction, so the judge gets a model that has it too.
            before = batch.modelled
            batch.modelled = lambda q, side='test': changed(before(q, 'ref'), q.dst[side])
            try:
                got = batch.judge(body, x, other, o)[:2]
            finally:
                batch.modelled = before
            good = there and got[0] == right
            bad += not good
            print(f'{"ok  " if good else "FAIL"} a lane that merging leaves undefined: dst_reg[{vec}] differs between the compilers: {got[0]}, expected {right}')
    return bad


def across():
    """A product that keeps old lanes, and a sum with it after v_elseif (MRG-102): in the lanes where the product did not run the sum needs the old value. The
    object comes from another program that multiplies again, which is what the wrong merge would give. It must not be explained."""
    def program(term):
        return [*[['decl', n, 'F', ['ld', 'F', 'F32', i]] for i, n in enumerate('abc')], ['decl', 'p', 'F', C],
                ['if', [[['cmp', 'lt', 'F', A, ['c', 'F', 0]], [['set', 'p', op('fmul', A, B)]]],
                        [['cmp', 'lt', 'F', op('fadd', term, C), ['c', 'F', 0]], [['set', 'c', A]]]], None], ['st', 'F32', 32, C], ['st', 'F32', 33, ['v', 'p']]]
    x, o, P = gen.inputs(np.random.default_rng(1), ['any', 'whole']), batch.Options(batch.GXX), ['v', 'p']
    with batch.Folder() as work:
        res = batch.v3([('right', program(P), x), ('wrong', program(op('fmul', A, B)), x)], o, work)
        said = {n: batch.judge(program(P), x, q, batch.Options(batch.GXX, meaning=True))[0] for n, q in res.items()}
    good = said == {'right': 'same', 'wrong': 'test wrong'}
    print(f'{"ok  " if good else "FAIL"} a merge across v_elseif, which no rule allows: {said}')
    return not good


def pushed():
    """Merges across an instruction that the program pushes itself. p = a * b in all lanes and p + c in lane 0 may merge. If p was set in lane 0 only and all
    lanes are on again, the sum needs p's old value in the others. The object for that comes from a program that multiplies again."""
    def program(first, term):
        return [*[['decl', n, 'F', ['ld', 'F', 'F32', i]] for i, n in enumerate('abc')], ['decl', 'p', 'F', C], ['decl', 'r', 'F', A],
                *([['push', 'first', 'store']] if first else []), ['set', 'p', op('fmul', A, B)], ['push', 'all' if first else 'first', 'store'],
                ['set', 'r', op('fadd', term, C)], ['push', 'all', 'store'], ['st', 'F32', 32, ['v', 'r']], ['st', 'F32', 33, ['v', 'p']]]
    x, o, P, M, bad = gen.inputs(np.random.default_rng(1), ['any', 'whole']), batch.Options(batch.GXX, meaning=True), ['v', 'p'], op('fmul', A, B), 0
    with batch.Folder() as work:
        res = batch.v3([('legal', program(False, M), x), ('wrong', program(True, M), x)], o, work)
        for name, first, right in (('legal', False, 'same'), ('wrong', True, 'test wrong')):
            got = batch.judge(program(first, P), x, res[name], o)
            good = got[0] == right and (right != 'same' or 'MRG-017' in got[2])
            bad += not good
            print(f'{"ok  " if good else "FAIL"} a {name} merge across a pushed SFPSETCC or SFPENCC: {got[0]} {got[2]}')
    return bad


def held():
    """-1.0 in a variable that was declared without a value and is set under a condition (MRG-007; cond_l8_d6_9f6450faba54, seed 1798447836). If that one
    assignment reaches every lane that is on, GCC's change of sign is allowed. It is not if some of these lanes have another constant, or none. The
    object of the wrong ones comes from a program that says -a itself."""
    P, less, R = ['v', 'p'], ['cmp', 'lt', 'F', C, ['c', 'F', 0]], ['v', 'r']
    start = [*LET, ['decl', 'p', 'F', None], ['decl', 'r', 'F', B]]
    end = [['st', 'F32', 32, R]]
    times = [['set', 'r', op('fmul', P, A)]]
    one, two = [['set', 'p', MINUS]], [['set', 'p', ['c', 'F', 0x40000000]]]
    x, o, bad = gen.inputs(np.random.default_rng(1), ['edgef', 'edgef']), batch.Options(batch.GXX, meaning=True), 0
    x[0], x[3] = np.resize(np.uint32([0, 1 << 31, 1, 0x7ff12345, 0xffc00000, 0x3f800000, 0xbf800000, 0x7f800000]), 32), np.repeat(np.uint32([0xbf800000, 0x3f800000]), 16)
    neg = [['set', 'r', op('fneg', A)]]
    cases = {  # what the program says, the program that gives the object, and the verdict
        'one assignment, used under the same condition': (start + [['if', [[less, one + times]], None]] + end, None, 'same'),
        'one assignment, used in fewer lanes': (start + [['if', [[less, one + [['if', [[['cmp', 'lt', 'F', A, ['c', 'F', 0]], times]], None]]]], None]] + end, None, None),
        'two assignments, used in all lanes': (start + [['if', [[less, one]], two]] + times + end, start + [['if', [[less, neg]], [['set', 'r', op('fadd', A, A)]]]] + end, 'test wrong'),
        'one assignment, used also where it has not run': (start + [['if', [[less, one]], None]] + times + end, start + neg + end, 'test wrong')}
    with batch.Folder() as work:
        res = batch.v3([(f'p{i}', other or body, x) for i, (body, other, _) in enumerate(cases.values())], o, work)
        for (what, (body, _, right)), q in zip(cases.items(), res.values()):
            got = batch.judge(body, x, q, o)
            good = got[0] == right and (right != 'same' or 'MRG-007' in got[2]) if right else got[0] == 'same'
            bad += not good
            print(f'{"ok  " if good else "FAIL"} -1.0 in a variable, {what}: {got[0]} {got[1]} {got[2]}, expected {right or "same"}')
    return bad


def stays(cc):
    """The compiler under test keeps a value over a pushed instruction when it merges. In round 2 only some lanes are on, so v = v * v keeps v's old value,
    and a merge with the sum behind the SFPSETCC would lose the product in lane 0 (LLVM 73934f99a, push_l4_d6_d38239ebe9b3; GCC, FND-049).
    The opposite: without the pushed SFPSETCC the same product and sum must merge, or the first result would show nothing."""
    if not cc:
        return 0
    V, bad = ['v', 'v'], 0
    x = np.random.default_rng(1).integers(0x3f800000, 0x3fc00000, (32, 32), dtype=np.uint32)  # 1 to 1.5: rounding differs when merged
    for style in (None, 'irpush') if 'clang' in os.popen(f'{cc} --version').read() else (None,):
        for push in (True, False):
            body = [['decl', 'v', 'F', ['ld', 'F', 'F32', 1]], ['for', 'i', 2, True, [['set', 'v', op('fmul', V, V)], *([['push', 'rest', 'store']] if push else []),
                     ['set', 'v', op('fadd', V, ['c', 'F', 0xbf666666])]]], ['push', 'all', 'store'], ['st', 'F32', 32, V]]
            o = batch.Options(cc, meaning=True, llvm_ir=style)
            with batch.Folder() as work:
                got = batch.judge(body, x, batch.v3([('stays', body, x)], o, work)['stays'], o)
            good = got[0] in ('same', 'merging') and ('MRG-017' in got[2]) != push
            bad += not good
            print(f'{"ok  " if good else "FAIL"} a product and a sum with {"a pushed SFPSETCC" if push else "nothing"} in between, {"LLVM IR" if style else "C++"}: '
                  f'{got[0]} {got[1]}, merged by {got[2]}')
    return bad


def changed(vec, dst):
    vec.dst[:64] = dst
    return vec


def half(*test):
    """A float comparison in the second half of a condition: its operands are computed only in the lanes where the first half is true."""
    return [['if', [[['and', ['cmp', 'gt', 'I', ['ld', 'I', 'I32', 1], ['c', 'I', 0]], ['cmp', 'ge', 'F', *test]], [['st', 'F32', 34, C]]]], [['st', 'F32', 34, A]]]]


LET = [['decl', n, 'F', ['ld', 'F', 'F32', k]] for k, n in ((0, 'a'), (2, 'b'), (3, 'c'))]
SUM = op('fadd', A, B)
PARTLY = {  # programs in which the same values are computed in all lanes and, in another form, in some
    '-(a + b) in some lanes': [*half(op('fneg', SUM), C)],
    'a + b in all, -(a + b) in some': [['st', 'F32', 32, SUM], *half(op('fneg', SUM), C)],
    '-(a + b) in all and in some': [['st', 'F32', 32, op('fneg', SUM)], *half(op('fneg', SUM), C)],
    'a * b in all, -(a * b) + c in some': [['st', 'F32', 32, op('fmul', A, B)], *half(op('fsub', C, op('fmul', A, B)), A)],
    'a * b + c in all, -(a * b + c) in some': [['st', 'F32', 32, op('fadd', op('fmul', A, B), C)], *half(op('fneg', op('fadd', op('fmul', A, B), C)), B)],
}


def flipped():
    """More than one form may be possible for an operation, also one that ran in few lanes. That must not let wrong code through: in GCC's objects of PARTLY
    each mode bit of each float instruction and sign change is flipped, one at a time, and the mask model runs the result."""
    x, o = gen.inputs(np.random.default_rng(3), ['whole', 'whole', 'edgef']), batch.Options(batch.GXX, strict=False)
    x[1], x[2, 16:] = np.arange(32) % 3 - 1, x[0, 16:] ^ SGN  # the first half true in a third of the lanes, and sums that are zero
    step, bad, total = model.Vector.step, 0, collections.Counter()
    with batch.Folder() as work:
        got = batch.v3([(f'p{i}', LET + b, x) for i, b in enumerate(PARTLY.values())], o, work)
        for (what, b), q in zip(PARTLY.items(), got.values()):
            body, k = LET + b, collections.Counter()
            plain, true = lang.run(body, x), batch.modelled(q, 'ref')
            right = batch.explained(body, x, q, 'ref', o)
            for n, bit in itertools.product(range(1, true.n + 1), (1, 2)):
                hit = []

                def other(self, w):
                    if self.n + 1 == n and model.NAMES.get(w >> 24) in ('SFPMAD', 'SFPADD', 'SFPMUL', 'SFPMOV') and not (model.NAMES[w >> 24] == 'SFPMOV' and bit == 2):
                        hit.append(w)
                        w ^= bit
                    step(self, w)
                model.Vector.step = other
                try:
                    vec = model.run(q.obj['ref'], q.wrote)
                finally:
                    model.Vector.step = step
                if hit and ((vec.dst[:64] != plain.dst) & plain.ok).any() and ((vec.dst[:64] != true.dst[:64]) & plain.ok).any():
                    k['wrong'] += 1
                    k['accepted'] += lang.explain(body, x, vec.dst[:64], vec) is not None
            total += k
            fail = right is None or k['accepted'] or not k['wrong']
            bad += bool(fail)
            print(f'{"FAIL" if fail else "ok  "} {what}: GCC explained by {right}, {k["accepted"]} of {k["wrong"]} results with a flipped mode bit accepted')
    return bad


def listed():
    """FND-041: GCC wrong, and right without its scheduling pass. Counted apart by its number, and only if the result is exactly what that fault gives."""
    value = ['ld', 'U', 'U32', 0]
    body = [['st', 'F32', 33, op('asUF', value)], ['st', 'U32', 34, ['ld', 'U', 'U32', 33]]]
    x = gen.inputs(np.random.default_rng(1), ['edgef'])
    o, bad = batch.Options(batch.GXX, test_args='-fdisable-tree-rvtt_schedule'), 0
    with batch.Folder() as work:
        q = batch.v3([('listed', body, x)], o, work)['listed']
        for what, spoil, wanted in (('as it is', 0, 'GCC is wrong'), ('with one more bit wrong', 4, 'reference wrong')):
            q.dst['ref'][34, 5] ^= np.uint32(spoil)
            verdict, text, _ = batch.judge(body, x, q, o)
            good = verdict == wanted and ('FND-041' in text) == (not spoil)
            bad += not good
            print(f'{"ok  " if good else "FAIL"} a listed fault of GCC, {what}: {verdict}, {text}')
    return bad


def unwritten():
    """FND-041 is about lanes that a store wrote. Here lane 0 is stored, all lanes are on again, and the same place is loaded. GCC uses the register in all lanes, also
    where nothing was stored. That is not the listed fault: the change of the lanes is pushed, and GCC does not see it (FND-049)."""
    body = [['decl', 'x', 'F', ['ld', 'F', 'F32', 0]], ['push', 'first', 'store'], ['st', 'F32', 34, ['v', 'x']], ['push', 'all', 'store'], ['st', 'F32', 32, ['ld', 'F', 'F32', 34]]]
    x, o = gen.inputs(np.random.default_rng(1), ['whole']), batch.Options(batch.GXX, test_args='-fdisable-tree-rvtt_schedule')
    with batch.Folder() as work:
        q = batch.v3([('unwritten', body, x)], o, work)['unwritten']
        verdict, text, _ = batch.judge(body, x, q, o)
    good = verdict == 'reference wrong' and 'FND-041' not in text
    print(f'{"ok  " if good else "FAIL"} GCC reuses a stored value in lanes that the store did not write: {verdict}, {text}')
    return not good


def overwritten():
    """FND-048, FND-056 and FND-059 are named only if the program has the form and GCC is right without the passes that they need. The other faults are of other passes or
    have another form."""
    import found
    bad, o = 0, batch.Options(batch.GXX, strict=False)
    for name, wanted in (('loop_self_copy', 'FND-048'), ('value_not_set', 'FND-056'), ('copied_then_lost', 'FND-059'), ('constant_from_if', None), ('loop_v_and', None), ('first_set_nested', None)):
        got = batch.overwritten(found.CASES[name][3], gen.inputs(np.random.default_rng(1), ['int']), o)
        bad += got != wanted
        print(f'{"ok  " if got == wanted else "FAIL"} {name} is named {got}, expected {wanted}')
    # The same with GCC on both sides, as in the mask model's check: a listed fault is named, any other stays a failure.
    o = batch.Options(None, strict=False)
    for name, wanted in (('copied_then_lost', 'FND-059'), ('loop_v_and', None)):
        body, x = found.CASES[name][3], gen.inputs(np.random.default_rng(1), ['int'])
        with batch.Folder() as work:
            q = batch.v3([(name, body, x)], o, work)[name]
            verdict = batch.judge(body, x, q, o)[0]
            again = batch.unsteady((name, body, x), q, o, verdict)
        good = verdict == 'both wrong' and (again[1][0] == 'GCC is wrong' and wanted in again[1][1] if wanted else again is None)
        bad += not good
        print(f'{"ok  " if good else "FAIL"} GCC on both sides, {name}: {verdict}, {"named " + wanted if wanted else "stays a failure"}')
    first, late, once = ['decl', 'x', 'F', found.ld(0, 'F', 'F32')], found.LATE, [['when', False, [found.st(1, found.v('x'), 'F32')], []]]
    for what, body, wanted in (('two values, the second made from the first', [first, ['set', 'x', ['op', 'fsetexp', 229, found.v('x')]], *late], True),
                               ('one value', [first, *late], False), ('two values, none in an inner if', [first, ['set', 'x', ['c', 'F', 0]], *once], False)):
        good = batch.sets_late(body) == wanted
        bad += not good
        print(f'{"ok  " if good else "FAIL"} {what}: {"" if wanted else "not "}the form of FND-056')
    return bad


def stored():
    """NAMES as programs: merged.json has the program and its input as they were when the check got them wrong. The names mean others today."""
    kept = json.load(open(HERE + '/merged.json'))
    return [(n, kept[n]['program'], np.frombuffer(zlib.decompress(base64.b64decode(kept[n]['input'])), '<u4').reshape(32, 32)) for n in NAMES]


def named(cc):
    """Programs that an earlier version of this check called wrong although only merging differs. With --cc also the code of the compiler under test."""
    bad, programs = 0, stored()
    o = batch.Options(cc or batch.GXX)
    with batch.Folder() as work:
        for (n, body, x), q in zip(programs, batch.v3(programs, o, work, 1, 4).values()):
            for side in ('ref', 'test') if cc else ('ref',):
                why = [batch.explained(body, x2, q2, side, o) if side in q2.dst else None for x2, q2 in [(x, q), *q.more]]
                bad += None in why
                print(f'{"FAIL" if None in why else "ok  "} {n}, {"GCC" if side == "ref" else "under test"}: 4 inputs, explained by {sorted({i for w in why for i in w or []})}')
    return bad


def cases():
    r, bad, programs = np.random.default_rng(1), 0, []
    x = np.array([gen.fbits(r.normal(0, 4, 32)) for _ in range(32)], np.uint32)
    x[:3, 8:12] = np.array([1, 0x80000001, 0x000fffff, 0x800fffff], np.uint32)
    x[:3, 12:16] = np.array([0, 0x80000000, 0, 0x80000000], np.uint32)
    x[:2, 20:24] = 0x1f000000, 0x9f000000, 0x1f000000, 0x1f000001  # products too small for a number
    x[0, 16:20] = np.array([0x7fc00000, 0xffc00001, 0x7f800001, 0x7f800000], np.uint32)
    for k, (e, _) in enumerate(CASES.values()):
        programs.append((f'case{k}', [['decl', n, 'F', ['ld', 'F', 'F32', i]] for i, n in enumerate('abc')] +
                         [['decl', 'r', 'F', e], ['st', 'F32', 32, ['v', 'r']]], x))
    with batch.Folder() as work:
        res = batch.v3(programs, batch.Options(batch.GXX), work)
        for (n, body, _), (name, (_, rules)) in zip(programs, CASES.items()):
            got, vec = res[n].dst['ref'], batch.modelled(res[n], 'ref')
            why = lang.explain(body, x, got, vec)
            good = why is not None and set(rules) <= set(why)
            print(f'{"ok  " if good else "FAIL"} {name}: {int((got != lang.run(body, x).dst).sum())} lanes are not the plain meaning, explained by {why}')
            bad += not good
            for how, change in ALIKE.items():
                other = got.copy()
                other[32] = change(got[32])
                vec.dst[:64] = other  # as if the instructions had given it: the rules alone must refuse it
                why = lang.explain(body, x, other, vec)
                vec.dst[:64] = got
                if why is not None or not (other != got).any():
                    print(f'FAIL   {how} changed in {int((other != got).sum())} lanes, and still explained by {why}')
                    bad += 1
    print(f'{len(CASES)} programs, each with {len(ALIKE)} look-alikes: {bad} mistakes')
    return bad


def accepts(counts, why):
    """Counts whether a wrong result was accepted. Too many readings is no acceptance, but no refusal either."""
    try:
        counts['accepted'] += why() is not None
    except lang.Undecided:
        counts['not decided'] += 1


def limited():
    """A limit that is used up is never "wrong": with one reading allowed, a program with several is not decided, and one with a single reading still is."""
    bad, limit, o = 0, lang.TRIES, batch.Options(batch.GXX, strict=False)
    one = ('one', LET + [['st', 'F32', 32, op('fmul', A, B)]], gen.inputs(np.random.default_rng(1), ['whole', 'whole', 'edgef']))
    programs = [('several readings', stored()[4]), ('one reading', one)]
    with batch.Folder() as work:
        got = batch.v3([p for _, p in programs], o, work)
        for text, (name, body, x) in programs:
            many = text == 'several readings'
            vec = batch.modelled(got[name], 'ref')
            vec.dst[:64] ^= 4
            lang.TRIES = 1
            try:
                said = 'wrong' if lang.explain(body, x, vec.dst[:64], vec) is None else 'explained'
            except lang.Undecided:
                said = 'not decided'
            finally:
                lang.TRIES = limit
            good = said == ('not decided' if many else 'wrong')
            bad += not good
            print(f'{"ok  " if good else "FAIL"} a wrong result, {text}, a limit of one: {said}')
    return bad


def spoiled(args):
    (name, body, x), q = args
    out = collections.Counter()
    if not os.path.exists(q.obj['test'] + '.fault'):
        return name, out, ''
    for i, (x2, q2) in enumerate([(x, q), *q.more]):
        if 'test' in q2.dst and 'ref' in q2.dst and ((q2.dst['test'] != q2.dst['ref']) & lang.run(body, x2).ok).any():
            plain = lang.run(body, x2)
            if not ((q2.dst['test'] != plain.dst) & plain.ok).any():
                out['meant'] += 1
                continue
            out['wrong'] += 1
            accepts(out, lambda: batch.explained(body, x2, q2, 'test', batch.Options()))
    note, _, left = open(q.obj['test'] + '.fault').read().strip().partition('\nleft out: ')
    out['left out'], out['places'] = map(int, left.split(' of '))
    return name, out, note


def tardy(args):
    (name, body, x), q, path = args
    spec = importlib.util.spec_from_file_location('late', path)
    late = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(late)
    out = collections.Counter()
    for x2, q2 in [(x, q), *q.more]:
        if 'ref' not in q2.dst:
            continue
        try:
            m, vec = late.run(q2.obj['ref'], q2.wrote), model.run(q2.obj['ref'], q2.wrote)
        except (model.Fault, model.Unknown):
            continue
        d = (m.dst[:64] != vec.dst[:64]) & lang.run(body, x2).ok
        if d.any():
            out['wrong'] += 1
            out['only NaN'] += bool(nan(np.where(d, m.dst[:64], SGN - 1)).all())
            plain = lang.run(body, x2)
            accepts(out, lambda: lang.explain(body, x2, m.dst[:64], vec) if ((m.dst[:64] != plain.dst) & plain.ok).any() else [])
    return name, out, ''


def many(pool, work, profiles, a, options, inputs=4):
    programs = [p for k in profiles for p in pool.map(batch.make, gen.names(k, a.count, a.seed, (1, 8), 6), chunksize=8)]
    return list(zip(programs, batch.v3(programs, options, work, a.seed, inputs).values()))


def report(what, found, least):
    n = sum((f[1] for f in found), collections.Counter())
    for name, k, note in found:
        if k['accepted']:
            print('accepted', name, note)
    if n['places']:  # x - x has no wrong sign, see bad/g++. More than this share would mean that the exception has grown
        print(f'     places where a flipped sign is legal, left out: {n["left out"]} of {n["places"]}')
    bad = n['wrong'] < least or n['accepted'] or n['not decided'] or n['left out'] > LEFT * n['places']
    print(f'{"FAIL" if bad else "ok  "} {what}: {n["accepted"]} of {n["wrong"]} wrong results accepted, {n["not decided"]} not decided' +
          (f', {n["only NaN"]} of them differ only in lanes that are NaN' if n['only NaN'] else '') +
          (f'. {n["meant"]} more differ from GCC, but are what the program means without merging' if n['meant'] else ''))
    return bool(bad)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--count', type=int, default=600)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--cc', help='a compiler under test, for the named programs')
    ap.add_argument('--late', default=LATE)
    a = ap.parse_args()
    if not os.path.exists(a.late):
        raise SystemExit(f'merge rules FAIL: {a.late} is missing. It comes with package HW')
    evidence.start('v3.merge', target='simulator')
    bad = cases() + named(a.cc) + kept() + unset() + across() + pushed() + held() + stays(a.cc) + limited() + flipped() + listed() + unwritten() + overwritten()
    with ProcessPoolExecutor(int(os.environ.get('JOBS', 32))) as pool:
        os.environ['FAULT'] = 'sign'
        with batch.Folder() as work:
            bad += report('one mode bit flipped in the object', list(pool.map(spoiled, many(pool, work, ('arith', 'cond'), a, batch.Options(HERE + '/bad/g++')),
                                                                             chunksize=4)), 100)
        del os.environ['FAULT']
        with batch.Folder() as work:
            bad += report('a missing wait', list(pool.map(tardy, [(p, q, a.late) for p, q in many(pool, work, ('arith',), a, batch.Options(batch.GXX))],
                                                          chunksize=4)), 5)
    evidence.write('v3.merge', target='simulator', seed=a.seed, failures=[f'{bad} mistakes, see the log'] if bad else [],
                   counts={'cases': len(CASES), 'random programs per kind': a.count}, ids=sorted({i for _, rules in CASES.values() for i in rules}))
    print(f'merge rules {"FAIL" if bad else "PASS"}, seed {a.seed}')
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
