#!/usr/bin/env python3
"""Every single form of the generator's language with the headers of an older SFPI: LLVM and the GCC of that release must both do what lang.py says
these headers mean. This is what the random programs of `run.py --sfpi` stand on, and it says at once which operation differs.

  test_old.py [--cc clang++] [--sfpi 7.67.0] [--all]

1. One program for each operation, comparison, test, load and store, and for conditions inside conditions, each with four inputs: edge values of floats and
   of integers (both zeros, NaN with both signs, infinities, denormals, INT_MIN), random floats and random integers.
   - LLVM is right in every lane.
   - GCC is right too, except in the forms of FAULTS, where the named fault must be found. If one of them is right one day, that is a failure too.
   - What has no result is exactly the list NOT_THERE. A form that both compilers refuse for another reason would else look like agreement.
2. Planted faults, all of which must be found:
   - GCC's objects in the forms of FAULTS, put in LLVM's place: really wrong code.
   - The inputs must reach a lane in which a comparison of these headers differs from the newer ones.
--all prints every form with its verdict.
"""
import argparse, collections, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, HERE + '/../../../tools/trace']
import batch, gen, lang, old

INPUTS = ('edgef', 'edgei', 'float', 'int')
NO = 'the headers do not have it'
CHIP = 'the simulator does not have this mode'
NOT_THERE = {  # form -> why there is no result
    **{f'op {n}': NO for n in ('mlt', 'mge', 'meq', 'mne', 'lut16', 'lut32')}, 'transp of eight': NO, **{f'cmp {r} S{z}': NO for r in ('lt', 'ge', 'gt', 'le') for z in ('', ' 0')},
    **{f'op {n}': CHIP for n in ('exp', 'to16a', 'to16az', 'desc8', 'desc8v')}}
FAULTS = {'7.67.0': {  # form -> the fault of GCC, which 7.94.0 does not have.
    # PAS-sfpi767_10 is FND-060. MSK-034 is known for v_and with "or"; here `<=` ends in the same SFPCOMPC, and lanes that were off come on again.
    **{f'I {f}': 'PAS-sfpi767_10' for f in ('v_if(b<0) v_if(a le 0)', 'v_if(b<0) v_if(a le b)', 'v_if(b>a) v_if(a le 0)', 'v_if(b<=0) v_if(a le 0)',
                                         'v_if(b<0) code, v_if(a le 0)', 'v_if(b>b) v_if(a le a)', 'v_block v_and(b<0) v_if(a le 0)', 'v_if(b<0) v_elseif(a le 0)')},
    **{f'{t} {f}': 'MSK-034' for t in 'FI' for f in ('v_if(b<0) v_and(a le 0)', 'v_and(b<0) v_and(a le 0)')}},
    '7.76.0': {f: 'FND-062' for f in ('-(0x8000)', '7 - 0x8000', '5 < 0x7fff')}}


def v(n):
    return ['v', n]


def ld(t, k):
    return ['ld', t, 'F32' if t == 'F' else lang.LOADS[t][0], k]


def cmp(r, t, a, b):
    return ['cmp', r, t, a, b]


def single():
    """name -> program, one for each operation, comparison, test, load and store."""
    r = np.random.default_rng(3)
    out = {}
    store = {'F': 'F32', 'I': 'I32', 'U': 'U32', 'S': 'SM32'}
    one = [['set', 'q', ['c', 'I', 1]]]
    seven, end = [['decl', 'q', 'I', ['c', 'I', 7]]], [['st', 'I32', 40, v('q')]]
    ab = lambda t: [['decl', 'a', t, ld(t, 0)], ['decl', 'b', t, ld(t, 1)]]
    for n, op in lang.OPS.items():
        if op.group not in ('cross', 'half'):
            out['op ' + n] = [['decl', f'a{i}', t, ld(t, i)] for i, t in enumerate(op.args)] + [
                ['st', store[op.ret], 40, ['op', n, op.imm(r) if op.imm else None, *[v(f'a{i}') for i in range(len(op.args))]]]]
    for n, i in (('lo14', 1), ('hi15', 1), ('hi8', 0x9234), ('lo10', 0x9234)):
        out['op ' + n] = [['decl', 'a', 'I', ld('I', 0)], ['st', 'I32', 40, ['op', n, i, v('a')]], ['st', 'I32', 41, v('a')]]
    for n in ('ror1', 'shr1'):  # they read other lanes, which is no matter with all lanes on
        out['op ' + n] = [['decl', 'a', 'I', ld('I', 0)], ['st', 'I32', 40, ['op', n, None, v('a')]]]
    for t in 'FIUS':
        for rel in lang.RELATIONS:
            for zero, b in (('', v('b')), (' 0', ['c', t, 0]), (' plain 0', ['num', t, 0]), (' plain 3', ['num', t, 0x40400000 if t == 'F' else 3])):
                if t != 'S' or 'plain' not in zero:
                    out[f'cmp {rel} {t}{zero}'] = ab(t) + seven + [['if', [[cmp(rel, t, v('a'), b), one]], None]] + end
    for t in lang.TESTS:
        out['is ' + t] = ab('F')[:1] + seven + [['if', [[['is', t, v('a')], one]], None]] + end
    for t, modes in lang.LOADS.items():
        for m in modes:
            out[f'ld {t} {m}'] = [['decl', 'a', t, ['ld', t, m, 0]], ['st', lang.STORES[t][0], 40, v('a')]]
    for t, modes in lang.STORES.items():
        for m in modes:
            out[f'st {t} {m}'] = [['decl', 'a', t, ld(t, 0)], ['st', m, 40, v('a')]]
    out['swap'] = ab('F') + [['swap', 'a', 'b'], ['st', 'F32', 40, v('a')], ['st', 'F32', 41, v('b')]]
    out['minmax'] = ab('F') + [['minmax', 'a', 'b', 5], ['st', 'F32', 40, v('a')], ['st', 'F32', 41, v('b')]]
    out['prgm'] = [['decl', 'a', 'I', ld('I', 0)], ['prgm', 1, v('a')], ['st', 'I32', 40, ['pr', 1]]]
    for name, e in (('-(0x8000)', ['op', 'ineg', None, v('a')]), ('7 - 0x8000', ['op', 'isub', None, ['c', 'I', 7], v('a')]), ('b - 0x8000', ['op', 'isub', None, v('b'), v('a')])):
        out[name] = [['decl', 'a', 'I', ['c', 'I', 0x8000]], ['decl', 'b', 'I', ld('I', 1)], ['st', 'I32', 40, e]]
    out['5 < 0x7fff'] = seven + [['if', [[cmp('lt', 'I', ['c', 'I', 5], ['c', 'I', 0x7fff]), one]], None]] + end
    out['transp of eight'] = [['decl', f'a{i}', 'F', ld('F', i)] for i in range(8)] + [['transp', [f'a{i}' for i in range(8)]]] + [
        ['st', 'F32', 40 + i, v(f'a{i}')] for i in range(4)]
    return out


def nested():
    """name -> program: a condition inside another. The lanes that the outer one switched off must stay off."""
    out = {}
    for t in 'FI':
        z, a, b = ['c', t, 0], v('a'), v('b')
        start = [['decl', 'a', t, ld(t, 0)], ['decl', 'b', t, ld(t, 1)], ['decl', 'r', 'I', ['c', 'I', 3]]]
        one, two, code = [['set', 'r', ['c', 'I', 1]]], [['set', 'r', ['c', 'I', 2]]], ['st', 'I32', 41, ['c', 'I', 5]]
        when = lambda c, body, other=None: ['if', [[c, body]], other]
        off = cmp('lt', t, b, z)
        for r in lang.RELATIONS:
            c = cmp(r, t, a, z)
            for name, body in {
                    f'v_if(b<0) v_if(a {r} 0)': [when(off, [when(c, one)])],
                    f'v_if(b<0) v_if(a {r} b)': [when(off, [when(cmp(r, t, a, b), one)])],
                    f'v_if(b>a) v_if(a {r} 0)': [when(cmp('gt', t, b, a), [when(c, one)])],
                    f'v_if(b<=0) v_if(a {r} 0)': [when(cmp('le', t, b, z), [when(c, one)])],
                    f'v_if(b<0) v_if(a {r} 0), code': [when(off, [when(c, one), code])],
                    f'v_if(b<0) code, v_if(a {r} 0)': [when(off, [code, when(c, one)])],
                    f'v_if(b<0) v_if(a {r} 0) v_else': [when(off, [when(c, one, two)])],
                    f'v_if(b<0) v_if(a {r} 0), outer v_else': [when(off, [when(c, one)], two)],
                    f'v_if(b>b) v_if(a {r} a)': [when(cmp('gt', t, b, b), [when(cmp(r, t, a, a), one)])],
                    f'v_block v_and(b<0) v_if(a {r} 0)': [['block', [['narrow', off], when(c, one)]]],
                    f'v_if(b<0) v_elseif(a {r} 0)': [['if', [[off, two], [c, one]], None]],
                    f'v_if(b<0) v_elseif(a {r} 0) v_else': [['if', [[off, two], [c, one]], [['set', 'r', ['c', 'I', 4]]]]],
                    f'v_if(b<0) v_and(a {r} 0)': [when(off, [['narrow', c], *one])],
                    f'v_and(b<0) v_and(a {r} 0)': [['block', [['narrow', off], ['narrow', c], *one]]],
                    f'v_if(b<0 && a {r} 0)': [when(['and', off, c], one)]}.items():
                out[f'{t} {name}'] = start + body + [['st', 'I32', 40, v('r')]]
    return out


def results(forms, o):
    """form -> for each input: (verdict, what each side gave, why a side gave nothing, the Run of the meaning, program, input)."""
    names = list(forms)
    programs = [(f'p{i:04}n{k}', forms[f], gen.inputs(np.random.default_rng(k), [kind])) for i, f in enumerate(names) for k, kind in enumerate(INPUTS)]
    out = collections.defaultdict(list)
    with batch.Folder() as work:
        q = batch.v3(programs, o, work)
        for name, body, x in programs:
            verdict = batch.judge(body, x, q[name], o, explain=False)[0]
            out[names[int(name[1:5])]].append((verdict, q[name].dst, q[name].why, lang.run(body, x), body, x))
    return out


def wrong(dst, want):
    """How many lanes are not as the program says."""
    return int(((dst != want.dst) & want.ok).sum())


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--cc', default=f'{os.environ.get("LLVM_BUILD", "")}/bin/clang++')
    p.add_argument('--sfpi', choices=old.SFPI, default='7.67.0')
    p.add_argument('--all', action='store_true')
    a = p.parse_args()
    llvm, gcc = old.compilers(a.sfpi, a.cc)
    faults = FAULTS.get(a.sfpi, {})
    none_there = NOT_THERE | ({'op lut6': 'GCC refuses the mode that its own header gives', 'op hi8': 'mode 9 there', 'op lo10': 'mode 11 there'} if a.sfpi == '7.67.0' else {})
    forms = {**single(), **nested()}
    bad, missing, differ = [], set(), set()
    for form, rs in results(forms, batch.Options(llvm, strict=False, reference=gcc)).items():
        lanes = {s: sum(wrong(dst[s], want) for _, dst, _, want, _, _ in rs if s in dst) for s in ('test', 'ref')}
        none = [why for _, dst, why, *_ in rs if len(dst) < 2]
        if a.all:
            print(form, '|', rs[0][0], lanes, str(none[:1])[:200])
        if none:
            missing.add(form)
            if form not in none_there:
                bad.append(f'{form}: no result for {len(none)} of {len(rs)} inputs: {str(none[0])[:300]}')
            continue
        if lanes['test']:
            bad.append(f'{form}: LLVM is wrong in {lanes["test"]} lanes')
        if bool(lanes['ref']) != (form in faults):
            bad.append(f'{form}: GCC is wrong in {lanes["ref"]} lanes, and the list says {faults.get(form, "no fault")}')
        if form.startswith('cmp ') and any(lang.run(body, x, compares=True).apart for *_, body, x in rs):
            differ.add(' '.join(form.split()[1:3]))
    bad += [f'{form}: has a result, and is listed with: {why}' for form, why in none_there.items() if form not in missing]
    print(f'{len(forms) - len(missing)} of {len(forms)} forms ran with {len(INPUTS)} inputs on both compilers, {len(missing)} have no result. '
          f'Comparisons that differ from 7.94.0 in a lane: {", ".join(sorted(differ)) or "none"}')
    if bool(differ) != (a.sfpi == '7.67.0'):  # 7.76.0 compares as 7.94.0 does
        bad.append(f'{len(differ)} comparisons differ. None: no input reaches a lane in which a comparison differs from 7.94.0, so for 7.67.0 the inputs show nothing about it')
    for form, rs in results({f: forms[f] for f in faults}, batch.Options(gcc, strict=False, reference=llvm)).items() if faults else ():
        if 'test wrong' not in [r[0] for r in rs]:
            bad.append(f'planted: the wrong code of GCC for {form} is not found in LLVM\'s place: {[r[0] for r in rs]}')
    print(f'planted: the wrong code of GCC for {len(faults)} forms in LLVM\'s place')
    for b in bad:
        print('FAIL', b)
    print('test_old', 'FAIL' if bad else 'PASS', f'SFPI {a.sfpi}')
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
