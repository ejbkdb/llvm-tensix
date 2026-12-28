#!/usr/bin/env python3
"""V3 on random programs: writes them, runs them on the simulator, explains what differs, and makes failures small.

  run.py --count n [--seed n] [--cc compiler] [--conditions depth] [--live n or a-b] [--ir] [--merging strict|allow]
      GCC -O2 against the compiler under test (default: GCC again). --conditions: programs with v_if up to this deep; without it, none.
      --ir: the compiler under test gets LLVM IR with ordinary vector arithmetic, GCC gets the same calculation in SFPI C++.
      With --conditions the arithmetic stands inside v_if, which is written with K1's intrinsics (profile ircond). It goes with none of --stages,
      --gcc-faults and --faults.
      strict: a difference by merging is a failure. allow: it is counted. Default: strict, but allow with --ir.
      --ir stays with allow although LLVM merges now (C1). About 20 of 4,000 programs differ from GCC for reasons that lie in the comparison and
      not in the compiler: in SFPI's C++ a value that nobody reads is still a use, in LLVM IR it is none, and GCC unrolls some loops that LLVM does
      not. The integrator decided so on 2026-12-28: reports/C1.md, part 4, request 4. Watch the number after "only after merging is explained".
  run.py --raw [kernel | chosen | branched | replay | call] --count n [--cc compiler]
      programs with instructions of their own between the statements, which write L0 to L7, and with Dst's counter moved by hand (profile raw). Judged by what
      the program means: "Raw code and fixed registers" in spec/interfaces.md, section 8, points 1 to 5. GCC is only counted, for it keeps less than that: with
      GCC under test this fails. SFPLOADMACRO (point 6) is left out.
  run.py --count n --stages      GCC -O2 against GCC -O2 with passes off (spec/passes/overview.md, PAS-disable)
  run.py --count n --gcc-faults [--cc compiler]
      programs with the forms that GCC gets wrong or refuses (ADR-012, profile fault in gen.py). GCC is not asked: the compiler under
      test must give what the program means. With GCC under test this fails, and shows that the forms are there.
  run.py --faults [--count n] [--inputs n]    plants four faults in GCC's output and says how many are found
  run.py --name <name>... [the options of the failing run]     only these programs
  run.py --again <file> [the options of the run that wrote it, with another --cc]
      the programs that LLVM refused in that run. Each run writes such a file, $OUT/refused/<profile>_<seed>_<compiler>.txt, and prints its name.
      The programs that are built now are printed by name, and the file that this run writes has those that are still refused.

--inputs n: each program runs with n inputs, which come from its name. Default 4, measured with --faults --inputs 16, seeds 1 and 2: of 2,530
planted faults that some input shows, 1 input misses 125, 2 miss 66, 4 miss 32, 8 miss 16, 16 miss 4. For 1,800 programs that took 37, 42, 44, 58
and 70 s, one run each on a shared machine.

A difference that only merging makes is named by the merge rules (MRG) that explain it. If several chains of rules give the same instruction, only the
first is named, so a rule that is not named may have been at work too. This is read from the code (lang.py, once).

Each result is also compared with the meaning of the program, worked out without a compiler (lang.py). So two compilers that are
wrong in the same way are found, and a difference says which side is wrong.
A program that LLVM refuses because it needs more vector registers than there are is a failure like any other, if GCC builds it. No number of them is
allowed. The last line and the evidence count them apart, so that a wrong result does not drown in them and everybody sees what kind of failure it is.
A program that GCC refuses, or whose GCC build uses something the simulator does not have, gives no result. It is replaced, and the
reasons are counted at the end.
A failure is made small and saved in $OUT/found/<name>/ with its input, both compilers' results and the command that repeats it. The name of a
program holds its seed: with the commit of this repository it gives the same program again.
The last lines list how often each spec ID was exercised, and those that never were.
"""
import argparse, collections, hashlib, itertools, json, os, re, shutil, sys, time
from concurrent.futures import ProcessPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, HERE + '/../../lib', HERE + '/../../../tools/trace']
import batch, binaries, cover, evidence, gen, ir, lang, model, old, shrink
from batch import GXX, make, mixed

BAD = HERE + '/bad/g++'
KINDS = ('oarith', 'ocond', 'oloop')  # the profiles of gen.OLD that a GCC can judge. ocreg is for l11.py
FAULTS = {'merge': 'a dropped lane merge', 'move': 'an ordinary move in place of the all-lanes move', 'operand': 'a swapped operand',
          'else': 'a missing v_else', 'half': 'a half load that loses the other half'}
OFF = '-fdisable-tree-rvtt_combine'
# Passes that spec/passes/overview.md says can be off. rvtt_immload_shorten changes bits by itself, the others are needed to build.
STAGES = [OFF, f'{OFF} -fdisable-tree-rvtt_immload_combine -fdisable-tree-rvtt_schedule -fdisable-rtl-rvtt_replay',
          f'{OFF} -fdisable-tree-rvtt_immload_combine -fdisable-tree-rvtt_schedule -fdisable-rtl-rvtt_replay -fdisable-tree-rvtt_live '
          '-fdisable-tree-rvtt_cc -fdisable-tree-rvtt_unspec_prop -fdisable-tree-rvtt_dce -fdisable-tree-rvtt_synth_cse']


def one(args):
    """In a worker: judge one result with all its inputs, and run each through the mask model. The last value is the input to look at."""
    (name, body, x), q, o, with_model = args
    gcc = batch.of_reference(body, x, q, o) if o.model else None
    verdict, text, rules, worst = batch.judge_all(body, x, q, o)
    vec = batch.modelled(q) if with_model and 'test' in q.dst else None
    agree = None
    if vec is not None:
        agree = all(not isinstance(m, str) and bool((m.dst[:64] == q2.dst['test']).all()) for m, q2 in
                    [(vec, q)] + [(batch.modelled(q2), q2) for _, q2 in q.more if 'test' in q2.dst])
    if o.model and agree is False and verdict in batch.OK:
        verdict, text = 'model differs', 'the simulator gives what the program means, and the mask model something else' + (f': {vec}' if isinstance(vec, str) else '')
    ran = [v for v in (vec, batch.modelled(q, 'ref') if vec is not None and not o.meaning else None) if v is not None and not isinstance(v, str)]
    return name, verdict, text, rules, cover.ids(body, ran, rules, o.test_args) if verdict in batch.OK[:2] else set(), agree, worst, gcc


def decided_apart(program):
    """In a worker: whether a comparison in the program means something else with the old headers than with those of 7.94.0, for one of its inputs."""
    return any(lang.run(program[0], x, compares=True).apart for x in program[1])


def alike(verdict, text):
    """What two failures have in common. A refusal is of the same kind only with the same reason."""
    return verdict + (': ' + re.sub(r'\d+', 'n', text.split(' (input')[0])[:120] if verdict == 'test refuses' else '')


def side_of(body):
    return 'vector functions' if any(cover.callees(body)) else 'scalar functions' if cover.callees(body) else 'no call'


def no_loss(gcc, verdict, text):
    """With --pushed, --cregs, --lregs and --raw: LLVM refuses a program for lack of registers, but GCC gives no result either, or builds it by moving code that must not move (FND-049)."""
    return gcc in ('wrong', 'no result') and verdict == 'test refuses' and batch.REGISTERS in text


def left_alone(programs, res, o, a):
    """--raw call: of the programs that LLVM refuses for registers and GCC builds right, those that are right in GCC only because the called function leaves the registers of the values alone, by name.
    They are failures like the others. The number says which repair they need: to know what a function writes, or to save values around a call. GCC takes no register as lost at a call.
    To find them GCC builds the program again with functions that also write L0 to L7. If it is right then too, no value was in a register over a call."""
    ask = [(name, shrink.spoiled(body), x) for name, body, x in programs if batch.REGISTERS in res[name].why.get('test', '') and any(cover.callees(body))]
    if a.raw != 'call' or not ask:
        return set()
    with batch.Folder() as work:
        again = batch.v3(ask, batch.Options(None, a.opt), work, a.seed, a.inputs)
        return {name for name, body, x in ask if batch.of_reference(body, x, again[name], o) != 'right'}


def without_calls(programs, o, a):
    """--raw call: what LLVM makes of programs that it refused, when their calls are taken out. {name: what the failure line says}.
    One that is still refused has too many vectors for the rest of its code (ISS-003). One that builds is refused for its call (ISS-004)."""
    if not programs:
        return {}
    with batch.Folder() as work:
        again = batch.v3([(name, shrink.uncalled(body), x) for name, body, x in programs], o, work, a.seed, 1)
    return {name: '. Refused without its calls too' if batch.REGISTERS in r.why.get('test', '') else '. Not built without its calls either, for another reason' if 'test' in r.why else '. Built without its calls'
            for name, r in again.items()}


def listed(a, profile, full, done):
    """Writes the names of the programs that LLVM refused for registers, so that another compiler can be asked for the same ones (--again)."""
    # clang's version does not name its commit here, so the file is named after the compiler's own contents.
    with open(os.path.realpath(shutil.which(a.cc) or a.cc), 'rb') as f:
        compiler = hashlib.sha256(f.read()).hexdigest()[:12]
    folder = f'{os.environ["OUT"]}/refused'
    os.makedirs(folder, exist_ok=True)
    path = f'{folder}/{profile}{"-ir" * a.ir}{f"-{a.sfpi}" if a.sfpi else ""}_{a.seed}_{compiler}{"_again" if a.again else ""}.txt'
    with open(path, 'w') as f:
        f.write(f'# programs that LLVM refuses for lack of registers: {len(full)}, beside {done} programs that were judged\n# compiler {compiler}, {a.cc}\n# checks/v3/gen/run.py {" ".join(sys.argv[1:])}\n')
        f.write(''.join(f'{name}\t{what}\n' for name, what in full))
    return path


def small(pool, program, failure, o, say):
    """The program cut down as far as it still fails in the same way, with V3 as the judge."""
    def printable(body):
        try:
            return not o.llvm_ir or ir.module(body, '', o.llvm_ir) != ''
        except lang.Bad:
            return False

    def fails(cands):
        with batch.Folder() as work:
            named = [(f'c{i:04}', b, x) for i, (b, x) in enumerate(cands) if printable(b)]
            res = batch.v3(named, o, work) if named else {}
            same = {r[0]: r[1] not in batch.OK and alike(*r[1:3]) == failure and not no_loss(r[7], *r[1:3]) for r in pool.map(one, [(p, res[p[0]], o, False) for p in named], chunksize=4)}
            return [same.get(f'c{i:04}', False) for i in range(len(cands))]
    return shrink.shrink(program[1], program[2], fails, say)


def save(name, folder, verdict, text, program, cut, o, command):
    os.makedirs(folder, exist_ok=True)
    for n, (body, x) in {'original': program, 'small': cut or program}.items():
        gen.write(folder, n, body, x, lang.run(body, x, ir=o.llvm_ir), f' ({name})', llvm_ir=o.llvm_ir, compiler=o.compiler)
    with batch.Folder() as work:
        q = batch.v3([('small', *(cut or program))], o, work)['small']
        now = batch.judge(*(cut or program), q, o)
        for side in q.dst:
            np.asarray(q.dst[side], '<u4').tofile(f'{folder}/small.{side}.out')
    with open(f'{folder}/why.txt', 'w') as f:
        f.write(f'{verdict}: {text}\nsmall: {now[0]}: {now[1]}\nagain: {command}\n')
    return now


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--count', type=int, default=1000)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--cc', default=GXX)
    ap.add_argument('--opt', default='-O2')
    ap.add_argument('--conditions', type=int, metavar='DEPTH')
    ap.add_argument('--live', type=gen.span, help='variables that live all the time. Default: 1-8, with --sfpi 1-5 and with --kind half 1-6, because GCC often refuses more')
    ap.add_argument('--ir', action='store_true')
    ap.add_argument('--merging', choices=('strict', 'allow'), help='default: strict, with --ir allow')
    ap.add_argument('--inputs', type=int, default=4, help='inputs per program')
    ap.add_argument('--stages', action='store_true')
    ap.add_argument('--faults', action='store_true')
    ap.add_argument('--gcc-faults', action='store_true')
    ap.add_argument('--pushed', action='store_true', help='programs that push SFPSETCC and SFPENCC themselves')
    ap.add_argument('--cregs', action='store_true', help='programs with functions that write L11 to L14 by hand')
    ap.add_argument('--lregs', action='store_true', help='programs whose values come from L0 to L7 and go back to them, in random orders, with groups between')
    ap.add_argument('--sfpi', choices=old.SFPI, help='both compilers with the headers of this release, and its GCC as the reference')
    ap.add_argument('--kind', choices=(*KINDS, 'half'), help='with --sfpi: only this profile. Default: each a third. half goes without --sfpi')
    ap.add_argument('--raw', nargs='?', const='raw', choices=('raw', 'kernel', 'chosen', 'replay', 'call', 'branched'), help='kernel: with runs of the sizes that real kernels have. chosen: with words that a condition chooses at run time. branched: with an if/else around each raw word. replay: with recordings, MOPs, assembly text and functions of raw code. call: no raw code, but calls of functions that are not inlined while variables live. programs with instructions of their own between the statements, which write L0 to L7 and move Dst\'s counter')
    ap.add_argument('--again', metavar='FILE', help='only the programs that a run listed in this file, because LLVM refused them for registers and GCC builds them')
    ap.add_argument('--name', nargs='+')
    ap.add_argument('--batch', type=int, default=1920)
    ap.add_argument('--shrink', type=int, default=5, help='how many failures to make small')
    a = ap.parse_args()
    if a.again:
        if a.name:
            ap.error('--again and --name both name programs')
        a.name = [line.split()[0] for line in open(a.again) if line.strip() and line[0] != '#' and line.split('\t')[1].strip() in ('GCC builds it', 'GCC builds it right')]
        if not a.name:
            ap.error(f'{a.again} lists no program that GCC builds')
    # An option that has no effect would let a run pass for something that it did not test.
    unused = [o for o, on in (('--stages', a.stages), ('--gcc-faults', a.gcc_faults), ('--faults', a.faults)) if a.ir and on]
    if unused:
        ap.error(f'--ir does not use {" or ".join(unused)}')
    if a.ir and 'clang' not in os.popen(f'{a.cc} --version').read():
        ap.error('--ir needs --cc with a clang. GCC reads no LLVM IR and would get the C++ program')
    if a.pushed and (a.stages or a.gcc_faults or a.faults):
        ap.error('--pushed goes only with C++ or --ir')
    if a.raw and (a.stages or a.gcc_faults or a.faults or a.pushed or a.cregs or a.lregs or a.ir or a.sfpi or a.kind):
        ap.error('--raw goes only with C++ and alone')
    if (a.cregs or a.lregs) and (a.stages or a.gcc_faults or a.faults or a.pushed or a.ir or a.cregs and a.lregs):
        ap.error('--cregs and --lregs go only with C++ and alone')
    if a.sfpi and (a.stages or a.gcc_faults or a.faults or a.pushed or a.cregs or a.lregs or a.ir or a.cc == GXX) or a.kind and (a.kind in KINDS) != bool(a.sfpi) or a.kind == 'half' and (a.stages or a.gcc_faults or a.faults or a.pushed or a.cregs or a.lregs or a.ir):
        ap.error('--sfpi goes only with C++, alone, and with --cc. --kind goes only with --sfpi, and half only without')
    a.live = a.live or ((1, 5) if a.sfpi else (1, 6) if a.kind == 'half' else (3, 8) if a.lregs else (1, 3) if a.raw == 'kernel' else (1, 6) if a.raw else (1, 8))
    if a.faults:
        return faults(a)
    evidence.start('v3.random', target='simulator')
    a.pushed = a.pushed or bool(a.name) and a.name[0].split('_')[0] in gen.PUSH
    a.cregs = a.cregs or bool(a.name) and a.name[0].startswith('creg_')
    a.lregs = a.lregs or bool(a.name) and a.name[0].startswith('lreg_')
    a.raw = a.raw or (a.name[0].split('_')[0] if a.name and a.name[0].startswith(('raw_', 'kernel_', 'chosen_', 'replay_', 'call_', 'branched_')) else None)
    alone = bool(a.pushed or a.cregs or a.raw or a.lregs and a.cc != GXX)  # judged by the program's meaning, not by GCC
    depth = a.conditions or 6 * (alone or a.lregs or bool(a.sfpi) and a.kind != "oarith")
    shares = {'irpush' if a.ir else 'push': 1} if a.pushed else {'creg': 1} if a.cregs else {'lreg': 1} if a.lregs else {a.raw: 1} if a.raw else {a.kind: 1} if a.kind else dict.fromkeys(KINDS, 1) if a.sfpi else {'arith': 2, 'cond': 2, 'mask': 1} if a.stages else {'ircond' if depth else 'ir': 1} if a.ir else {'fault': 1} if a.gcc_faults else {'cond': 3, 'mask': 1} if depth else {'arith': 1}
    style = a.name[0].split('_')[0] if a.name else next(iter(shares))
    if a.ir and style not in ir.STYLES:
        ap.error(f'a program of profile {style} cannot be written as LLVM IR, only those of {", ".join(ir.STYLES)}')
    options = [batch.Options(a.cc, a.opt, test_args=f, strict=False, plain=True, refuse=True) for f in STAGES] if a.stages else \
        [batch.Options(a.cc, a.opt, strict=(a.merging or ('allow' if a.ir else 'strict')) == 'strict',
                       llvm_ir=style if a.ir else None, meaning=alone, model=alone)]
    reference = GXX
    if a.sfpi:
        # Merging differs from release to release, so only results that no reading of the rules gives are failures.
        options[0].cc, reference = old.compilers(a.sfpi, a.cc)
        options[0].reference, options[0].strict = reference, False
    # Without a reference no merge can be the wrong one of two that the rules allow.
    if alone:
        options[0].strict = False
    if a.gcc_faults:
        a.live, options = (min(a.live[0], 4), min(a.live[1], 4)), [batch.Options(a.cc, a.opt, strict=False, meaning=True)]
    names = iter(a.name) if a.name else mixed(shares, a.seed, a.live, depth or 6)
    want = len(a.name) if a.name else a.count
    done, verdicts, refused, by_rule, seen = 0, collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    shapes = collections.Counter()  # with --raw: the forms of the programs with a wrong result
    gcc = collections.Counter()  # with --pushed, --cregs, --lregs and --raw: what GCC made of the programs
    apart, short = 0, []  # with --sfpi: programs with a comparison that the old headers decide differently, and those that LLVM refuses for registers
    drawn, unsteady = cover.Drawn(), []  # unsteady: programs for which GCC has more than one answer (FND-048)
    registers = collections.Counter()  # programs that LLVM refuses because too many vectors are live. Each is a failure, but no wrong result
    full = []  # (name, what GCC made of it) for every program that LLVM refuses for registers, also where GCC is not right either
    untouched = 0  # with --raw call: see left_alone()
    for_call = 0  # with --raw call: failures that are gone when the calls are taken out, see without_calls()
    by_call = collections.Counter()  # with --raw call: outcomes by what the called functions do
    kinds = collections.Counter()  # failures by verdict, refusals also by reason
    failures, bad, tried, agree, built, t0 = [], [], 0, collections.Counter(), {'ref': {}, 'test': {}}, time.time()
    with ProcessPoolExecutor(int(os.environ.get('JOBS', 32))) as pool:
        for turn in itertools.count():
            o = options[turn % len(options)]
            # Some more than needed, because GCC refuses some.
            part = list(itertools.islice(names, min(a.batch, int(max(0, want - done) * (1.1 if a.name is None else 1)) + 40)))
            if done >= want or not part:
                break
            programs, counted = list(pool.map(make, part, chunksize=8)), []
            tried += len(part)
            with batch.Folder() as work:
                res = batch.v3(programs, o, work, a.seed, a.inputs)
                alone_by = left_alone(programs, res, o, a)
                judged = list(zip(pool.map(one, [(p, res[p[0]], o, True) for p in programs], chunksize=8), programs))
                # With GCC on both sides: the programs in which it breaks point 1 of interfaces.md, section 8. With LLVM the meaning judges, and nothing is excused.
                ended = batch.hold_ended([p for r, p in judged if r[1] == 'both wrong'], o, a.seed, a.inputs) if a.lregs and a.cc == GXX else ()
                calls = without_calls([p for r, p in judged if r[1] == 'test refuses' and batch.REGISTERS in r[2] and r[7] == 'right' and cover.callees(p[1])], o, a) if a.raw == 'call' else {}
                for (name, verdict, text, rules, ids, same, worst, theirs), p in judged:
                    if name in ended:
                        verdict, text = 'GCC is wrong', 'FND-069: it does not hold a register over a statement without a vector result; ' + text
                    if a.sfpi and batch.REGISTERS in res[name].why.get('test', ''):
                        short.append((name, 'GCC refuses it too' if 'ref' in res[name].why else 'GCC builds it'))
                    if no_loss(theirs, verdict, text):
                        verdict, text = 'refused', 'LLVM refuses it for lack of registers, and GCC ' + ('is wrong' if theirs == 'wrong' else 'gives no result')
                    if verdict == 'test refuses' and batch.REGISTERS in text:
                        full.append((name, 'GCC builds it right' if theirs == 'right' else 'GCC builds it'))
                    elif verdict == 'refused' and text.startswith('LLVM refuses'):
                        full.append((name, text.split('and ')[1]))
                        by_call[side_of(p[1]) + ', refused, GCC wrong or without a result'] += a.raw == 'call'
                    if verdict == 'refused':
                        refused[text] += 1
                        continue
                    if done >= want and verdict in batch.OK:
                        continue
                    again = batch.unsteady(p, res[name], o, verdict) if name not in ended and len(unsteady) + len(failures) - sum(registers.values()) < 40 else None
                    if again and again[1][0] == 'GCC is wrong':
                        verdict, text = again[1]
                    elif again:
                        seen_by_gcc = ', '.join(f'{n} times {k}' for k, n in again[0].most_common())
                        unsteady.append(name)
                        print(f'reference not repeatable: {name}: {seen_by_gcc}. By its meaning alone: {again[1][0]} {again[1][1]}', flush=True)
                        if again[1][0] in batch.OK:
                            continue  # no reference, and no pass either
                        verdict, text, rules = *again[1], []
                    done += 1
                    gcc[theirs] += 1
                    counted.append((p[1], [p[2], *(x for x, _ in res[name].more)]))
                    drawn.add(p[1])
                    verdicts[verdict] += 1
                    seen.update(ids)
                    by_rule.update(rules)
                    agree[same] += 1
                    if verdict == 'GCC is wrong':
                        print(f'GCC is wrong in {name}: {text}', flush=True)
                    if a.raw == 'call':
                        untouched += name in alone_by and theirs == 'right'
                        by_call[side_of(p[1]) + (', right' if verdict in batch.OK else ', refused, GCC right' if batch.REGISTERS in text else ', other failures')] += 1
                    if verdict not in batch.OK:
                        failures.append(f'{name}: {verdict}: {text}' + calls.get(name, ''))
                        for_call += calls.get(name) == '. Built without its calls'
                        kinds[alike(verdict, text)] += 1
                        shapes[cover.shape(p[1])] += bool(a.raw) and 'wrong' in verdict
                        if verdict == 'test refuses' and batch.REGISTERS in text:
                            registers['with a lookup in a condition' if cover.lookup_inside(p[1]) else 'without one'] += 1
                        bad.append(((name, p[1], worst), verdict, text, o))
                        print('FAIL', failures[-1], flush=True)
                apart += sum(pool.map(decided_apart, counted, chunksize=8)) if a.sfpi else 0
                for side in ('ref', 'test'):
                    for name in res:
                        if side in res[name].dst:
                            what = binaries.built_by(res[name].obj[side])[1]
                            built[side][what] = built[side].get(what, 0) + 1
            print(f'{done} of {want} programs, {len(failures)} failures, {time.time() - t0:.0f} s', flush=True)
        for p, verdict, text, o in [b for b in bad if b[1] != 'over time'][:a.shrink]:
            folder = f'{os.environ["OUT"]}/found/{p[0]}'
            again = f'checks/v3/gen/run.py --name {p[0]} --inputs {a.inputs}' + (' --stages' if a.stages else '') + (' --ir' if a.ir else '') + (' --pushed' if a.pushed else '') + (' --cregs' if a.cregs else ' --lregs' if a.lregs else f' --raw {a.raw}' if a.raw else '') + (f' --sfpi {a.sfpi}' if a.sfpi else '') + (' --gcc-faults' if a.gcc_faults else '') + \
                (f' --cc {a.cc}' if a.cc != GXX else '') + (f' --opt={a.opt}' if a.opt != '-O2' else '')
            now = save(p[0], folder, verdict, text, p[1:], small(pool, p, alike(verdict, text), o, lambda *_: None), o, again)
            print(f'\nsmall program for {p[0]} ({now[0]}: {now[1]}), saved in {folder}:\n{open(folder + "/small.cc").read()}', flush=True)
    for text in drawn.missing(0 if a.lregs and a.name else depth, a.pushed and not a.name, a.cregs and not a.name, a.lregs and not a.name, a.raw in ('raw', 'chosen') and not a.name, a.raw == 'replay' and not a.name, a.raw == 'chosen' and not a.name, a.raw == 'call' and not a.name, a.raw == 'branched' and not a.name):
        failures.append(text)
        print('FAIL', text)
    for k, n in kinds.most_common():
        print(f'{n} failures: {k}')
    print('the programs:', ', '.join(f'{k} {n}' for k, n in drawn.n.items()))
    for rule, n in sorted(by_rule.items()):
        print(f'{rule} explains {n} results that are not the plain meaning')
    print(f'mask model: agrees with the simulator on {agree[True]} programs, differs on {agree[False]}')
    print(f'no reference for {sum(refused.values())} of {tried} programs:', '; '.join(f'{n} {w}' for w, n in refused.most_common()))
    print(f'reference not repeatable: {len(unsteady)} programs')
    if a.raw:
        print('wrong results, by a form that the program has: ' + (', '.join(f'{k}: {n}' for k, n in shapes.most_common() if n) or 'none'))
    defined = cover.defined()
    print('IDs exercised:', ', '.join(f'{i} {seen[i]}' for i in sorted(seen) if i in defined))
    never = collections.defaultdict(list)
    for i in sorted(set(defined) - set(seen)):
        never[i[:3]].append(i)
    for kind, l in never.items():
        print(f'never exercised, {kind}: {len(l)}' + (': ' + ', '.join(l) if kind in ('MSK', 'MRG', 'BLT') else ''))
    n, theirs = verdicts['same'] + verdicts['merging'], verdicts['GCC is wrong']
    text = f'{n} of {done} programs agree ({verdicts["merging"]} only after merging is explained), ' + \
        (f'in {theirs} GCC is wrong by a listed fault{"" if a.cc == GXX else " and the other side is right"}, ' if theirs else '') + f'seed {a.seed}'
    few = sum(registers.values())
    lost, lacks = (sum(n for w, n in refused.items() if w.startswith(k)) for k in ('LLVM refuses', 'simulator: '))
    if failures or alone:
        text += f'. {few} programs that GCC builds are refused for registers ({registers["with a lookup in a condition"]} with a lookup in a condition). {len(failures) - few} other failures, ' \
            f'{sum("wrong" in v and v != "GCC is wrong" and k for v, k in verdicts.items())} of them with a wrong result'
    if a.raw == 'call':
        print('by the called functions:', '; '.join(f'{k}: {n}' for k, n in sorted(by_call.items())))
        text += f'. {untouched} of the refused programs that GCC builds are right in GCC only because the callee leaves the registers alone'
        text += f'. {for_call} of the refused programs that GCC builds are built when their calls are taken out'
    if alone:
        text += f'. Another {lost} programs are refused for registers that GCC gets wrong too or does not build; they are not in the total'
        text += f'. GCC, which is no reference here, is right in {gcc["right"]}, wrong in {gcc["wrong"]} and gives no result in {gcc["no result"]}. Not in the total either: ' \
            f'{lacks} programs that need a mode which the simulator does not have'
    ok = not failures and done >= want
    if a.sfpi:
        gone = sum(refused.values())
        text += f'. SFPI {a.sfpi}: GCC gives no result for {gone} of {gone + done} programs, which are not counted. In {apart} programs a comparison means something else than with 7.94.0. ' \
            f'LLVM refuses {len(short)} for registers, of which GCC refuses {sum(w == "GCC refuses it too" for _, w in short)} too'
        for name, what in short:
            print(f'refused for registers: {name}: {what}')
    evidence.write('v3.random', target='simulator', seed=a.seed, failures=failures,
                   counts={'programs': done, 'passed': n, 'inputs per program': a.inputs, 'explained by merging': verdicts['merging'], 'GCC wrong by a listed fault': theirs, 'reference not repeatable': len(unsteady), 'refused by GCC or not in the simulator': sum(refused.values()),
                           'refused for registers': few, 'refused for registers, with a lookup in a condition': registers['with a lookup in a condition'],
                           'other failures': len(failures) - few, **({'a comparison differs from 7.94.0': apart, 'refused for registers by LLVM': len(short), 'by GCC too': sum(w == 'GCC refuses it too' for _, w in short)} if a.sfpi else {}),
                           'mask model agrees': agree[True], **({f'GCC {k}': n for k, n in gcc.items()} | {'refused for registers, GCC not right either': lost, 'not in the simulator': lacks} if alone else {}), **({'refused for registers, right in GCC only because the callee leaves the registers alone': untouched, 'refused for registers, built without the calls': for_call} | by_call if a.raw == 'call' else {}), **drawn.n},
                   ids=sorted(i for i in seen if i in defined), compilers={'reference': (reference, built['ref']), 'test': (a.cc, built['test'])})
    if a.again:
        still = {name for name, _ in full}
        print('built now:', ' '.join(n for n in a.name if n not in still) or 'none')
    print('refused for registers, by name:', listed(a, style if len(shares) == 1 else 'mixed', full, done))
    print(f'V3 random {"PASS" if ok else "FAIL"}: {text}, {time.time() - t0:.0f} s')
    return 0 if ok else 1


def differs(body, x, q):
    """Whether V3 itself sees a difference between GCC and GCC with a fault. The program's meaning is not asked: GCC's merging differs from it
    with no fault at all."""
    return bool('test' in q.why or q.notes or 'ref' in q.dst and ((q.dst['ref'] != q.dst['test']) & lang.run(body, x).ok).any())


def planted(args):
    """In a worker: what one planted fault did: the first of the program's inputs that finds it in V3, or -1, the text of the fault, and
    whether the mask model finds it with the same inputs. For a fault that no input finds, the model tries eight others: does it matter?"""
    (name, body, x), q, o = args
    if q.why.get('ref') or not os.path.exists(q.obj['test'] + '.fault'):
        return name, 'no place', '', False, -1
    note = open(q.obj['test'] + '.fault').read().strip()
    mine = [(x, q), *q.more]
    at = next((i for i, (x2, q2) in enumerate(mine) if differs(body, x2, q2)), -1)
    r, by_model, matters = np.random.default_rng(1), False, at >= 0
    for i in range(len(mine) + 8):
        x2 = mine[i][0] if i < len(mine) else gen.inputs(r, ['int', 'whole', 'float', 'edgef', 'edgei'])
        words = q.wrote.copy()
        words[:32] = np.asarray(x2).reshape(32, 32)
        ok = lang.run(body, x2).ok
        out = []
        for side in ('ref', 'test'):
            try:
                out.append(model.run(q.obj[side], words).dst[:64])
            except model.Fault as e:
                out.append(None)
        differ = out[1] is None or bool(((out[0] != out[1]) & ok).any())
        by_model |= differ and i < len(mine)
        matters |= differ
        if by_model or matters and i >= len(mine) - 1:
            break
    return name, 'found' if at >= 0 else 'missed' if matters else 'no effect', note, by_model, at


def faults(a):
    """Every fault is planted at one random place in each program's assembly. A program where that changes no compared lane, whatever
    the input, is no test of the check."""
    evidence.start('v3.planted', target='simulator')
    total, lost, built, t0 = {}, [], {'ref': {}, 'test': {}}, time.time()
    with ProcessPoolExecutor(int(os.environ.get('JOBS', 32))) as pool:
        for fault, words in FAULTS.items():
            os.environ['FAULT'] = fault
            o = batch.Options(BAD, a.opt)
            shares = {'cond': 1} if fault == 'operand' else {'half': 1} if fault == 'half' else {'cond': 1, 'mask': 1}
            programs = list(pool.map(make, itertools.islice(mixed(shares, a.seed, a.live, 6), a.count), chunksize=8))
            n, example, first = collections.Counter(), None, collections.Counter()
            with batch.Folder() as work:
                res = batch.v3(programs, o, work, a.seed, a.inputs)
                for name, what, note, by_model, at in pool.map(planted, [(p, res[p[0]], o) for p in programs], chunksize=8):
                    n[what] += 1
                    n['by model'] += by_model
                    first[at] += what == 'found'
                    if what == 'found' and not example:
                        example = f'{name}, {note}'
                    if what == 'missed':
                        lost.append(f'{fault}: {name}: {note}')
                for side in built:
                    for q in res.values():
                        if side in q.dst:
                            what = binaries.built_by(q.obj[side])[1]
                            built[side][what] = built[side].get(what, 0) + 1
            total[fault] = n
            print(f'{words}: {n["found"]} of {n["found"] + n["missed"]} found by V3, {n["by model"]} by the mask model alone; '
                  f'{n["no effect"]} changed no compared lane for any input. New with each input: '
                  f'{" ".join(str(first[i]) for i in range(a.inputs))}. First: {example}', flush=True)
    del os.environ['FAULT']
    for x in lost[:10]:
        print(f'missed with all {a.inputs} inputs', x)
    # A program shows a fault only if one of its inputs reaches it, so a few are missed one by one. A kind of fault must never be. With 4 inputs
    # the worst kind, a swapped operand, had 38 found for each one missed (seeds 1 and 2). With 1 input it had 12, and fails this limit.
    bad = [f for f, n in total.items() if n['found'] < 20 or n['found'] < 19 * n['missed']]
    evidence.write('v3.planted', target='simulator', seed=a.seed, failures=[f'{FAULTS[f]}: found in too few programs' for f in bad],
                   counts={'programs': a.count * len(FAULTS), 'passed': len(FAULTS) - len(bad), 'inputs per program': a.inputs,
                           **{f'{f} {k}': total[f][k] for f in FAULTS for k in ('found', 'missed', 'no effect', 'by model')}},
                   ids=[], compilers={'reference': (GXX, built['ref']), 'test': (BAD, built['test'])})
    print(f'V3 planted faults {"FAIL" if bad else "PASS"}: {len(FAULTS) - len(bad)} of {len(FAULTS)} kinds found, seed {a.seed}, {time.time() - t0:.0f} s')
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
