#!/usr/bin/env python3
"""V2: Tenstorrent's own compiler tests, with their compiler and with ours.

  run.py [--cc <compiler>] [--mode gcc|llvm|both] [--part accept,counts,lanes] [--tests <pattern>...] [--ir] [--seed n]
         [--differences <file>] [--test-args '...'] [--list]

Of the 226 tests, 109 name a Blackhole processor and 7 name none and are run for Blackhole. The other 110 are for other chips.

mode gcc    The tests as they were meant to run: DejaGnu with GCC's own test library, exact text included. Only GCC can pass it.
mode llvm   The same tests, judged by what the code does. The reference is GCC, run now with the same options.
  accept    the compiler accepts or rejects each test as the test says, and reports each error on the line the test names
  counts    each function has as many of each Tensix instruction as GCC's. For functions with no Tensix instruction: as many of each
            instruction beyond plain RV32I arithmetic, and as many loads, stores, fences and nops. SFPCONFIG is counted for each register it writes.
            Where a test expects a listed fault of GCC, the count comes from the spec (gcc-faults.txt, ADR-012)
  lanes     each function runs on the simulator through V3's runner, with every input set, and leaves the same bits (see lanes.py). Where
            gcc-faults.txt says that GCC's lanes are wrong, the reference is GCC's code with that fault repaired, and the function is counted apart
Without --mode, clang gets mode llvm and GCC gets both. --ir stops after LLVM IR: only `accept` is judged. An error that the back end gives has not come
then. A test that only lacks errors is counted apart, is no evidence, and is judged by the run without --ir. An error on a wrong line still fails.
A difference in counts passes only if --differences (default: differences.txt next to this file) lists it with a reason.
Two short lists hold decisions of the integrator, each line with an ID and a reason: differs.txt (GCC rejects a test, LLVM accepts it on
purpose) and not-kept.txt (a register that holds a value after a function only by GCC's register choice).
The failures whose cause is known are in checks/issues.yaml, and tools/test.py sorts them. They are failures all the same.

What a pass proves: for these tests, the compiler refuses what GCC refuses, chooses the same number of each instruction, and computes the
same lanes for the inputs used, on the simulator.
What it does not prove: that waits between instructions are right (the simulator does not need them: see B6), anything about the card,
instructions built at run time (counted as stores only, but run), or functions listed as not run. --list prints those with the reason.

Evidence covers the spec IDs that ids.txt gives a function, in mode llvm, if the function ran with all its inputs and passed every part, or the
test had to be rejected and was. An ID that also belongs to a function that failed is recorded as failed, and the failure's line names it. If V3
missed a planted difference, no ID is recorded. Each ID is covered as far as the functions use it, not completely.
"""
import argparse, collections, fnmatch, os, random, re, shlex, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, f'{HERE}/../lib', f'{HERE}/../../tools/trace']
import binaries, evidence, gcctests, lanes

SFPI = '/opt/tenstorrent/sfpi'
T = lanes.T
GXX = T + 'g++'
PLAIN = set('''add addi sub lui auipc and andi or ori xor xori sll slli srl srli sra srai slt slti sltu sltiu li mv not neg seqz snez sltz sgtz
beq bne blt bge bltu bgeu beqz bnez blez bgez bltz bgtz bgt ble bgtu bleu j jal jr jalr ret call tail zext.b'''.split())
# Switches for GCC's own passes. They have no meaning for LLVM and do not change results.
GCC_ONLY = {'-mno-tt-tensix-optimize-dce', '-fno-shrink-wrap'}

NOT_RUN = f'{HERE}/not-run.txt'

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--cc', default=GXX)
ap.add_argument('--mode', choices=['gcc', 'llvm', 'both'])
ap.add_argument('--part', default='accept,counts,lanes')
ap.add_argument('--tests', nargs='+', default=['*'])
ap.add_argument('--ir', action='store_true')
ap.add_argument('--seed', type=int, default=1)
ap.add_argument('--differences', default=f'{HERE}/differences.txt')
ap.add_argument('--gcc-faults', choices=['correct', 'copy'], help='expect what spec/ says where gcc-faults.txt names a fault of GCC, or what '
                'GCC does. Default: correct for clang, copy for GCC')
ap.add_argument('--test-args', default='', help='more options for the compiler under test, after those of the test, in mode llvm')
ap.add_argument('--list', action='store_true')
ap.add_argument('--not-run', choices=['skip', 'only', 'update'], default='skip', help='what to do with the programs in not-run.txt: leave '
                'them out, run only those that a card should be able to run, or try everything with GCC and write the list again')
ap.add_argument('--card', action='store_true', help='V3 on the card, for the hardware tester')
ap.add_argument('--jobs', type=int, default=int(os.environ.get('JOBS', 24)))
a = ap.parse_args()
PART = {'accept'} if a.ir else set(a.part.split(','))
if PART - {'accept', 'counts', 'lanes'}:
    sys.exit(f'V2: no such part: {a.part}')
OUT = os.environ['OUT']
TARGET = 'card' if a.card else 'simulator' if 'lanes' in PART and a.mode != 'gcc' else 'none'
if a.not_run == 'update':
    os.environ['EVIDENCE'] = 'off'         # makes a list, checks nothing
evidence.start('v2', target=TARGET)
W = tempfile.mkdtemp(prefix='v2-')
t0 = time.time()
fail = collections.defaultdict(list)
if a.mode == 'llvm' and not any(x == '--cc' or x.startswith('--cc=') for x in sys.argv[1:]):
    ap.error('--mode llvm needs --cc: without it GCC would be compared with GCC')
clang = 'clang' in subprocess.run([a.cc, '--version'], capture_output=True, text=True).stdout
MODE = a.mode or ('llvm' if clang else 'both')
ENV = dict(os.environ, LC_ALL='C')


def sh(cmd, env={}):
    return subprocess.run(cmd, capture_output=True, text=True, errors='replace', env=dict(ENV, **env))


def each(f, xs):
    with ThreadPoolExecutor(a.jobs) as ex:
        return list(ex.map(f, xs))


everything = gcctests.load()
tests = [t for t in everything if t.chip == 'Blackhole' and any(fnmatch.fnmatch(t.name, p) for p in a.tests)]
if len(everything) != 226 or not tests:
    sys.exit(f'V2 FAIL: {len(everything)} tests found, expected 226. {len(tests)} chosen')
other = collections.Counter(t.chip for t in everything if t.chip != 'Blackhole')
print(f'V2: {len(tests)} tests for Blackhole, {sum(t.neutral for t in tests)} of them for any processor. '
      f'Not for Blackhole: {", ".join(f"{n} {c}" for c, n in sorted(other.items()))}')


# ---- mode gcc: DejaGnu, one process per group of tests -------------------------------------------------------------------------

def dejagnu(job):
    k, neutral, part = job
    d = f'{W}/dg{k}'
    os.mkdir(d)
    with open(f'{d}/site.exp', 'w') as f:
        f.write(f'set tool g++\nset srcdir {gcctests.ROOT}\nset tmpdir {d}\nset target_triplet riscv-tt-elf\nset target_alias riscv-tt-elf\n'
                f'set host_triplet x86_64-pc-linux-gnu\nset build_triplet x86_64-pc-linux-gnu\nset TESTING_IN_BUILD_TREE 0\n'
                f'set GXX_UNDER_TEST {{{a.cc}}}\n')
    board = 'unix/-mcpu=tt-bh-tensix' if neutral else 'unix'
    r = subprocess.run(['runtest', '--tool', 'g++', '--srcdir', gcctests.ROOT, f'--target_board={board}',
                        'rvtt.exp=' + ' '.join(sorted({os.path.basename(t.path) for t in part}))],
                       cwd=d, capture_output=True, text=True, errors='replace', env=dict(ENV, SFPI=SFPI, USER='dev'))
    try:
        return open(f'{d}/g++.sum', errors='replace').read()
    except FileNotFoundError:
        sys.exit(f'V2 FAIL: DejaGnu did not run: {r.stdout[-300:]}{r.stderr[-500:]}')


def as_meant():
    n = max(1, min(a.jobs, len(tests)) - 1)
    jobs = [(f'{k}', False, p) for k in range(n) if (p := [t for t in tests if not t.neutral][k::n])]
    if p := [t for t in tests if t.neutral]:
        jobs.append(('n', True, p))
    results = collections.defaultdict(collections.Counter)
    # Two folders may hold tests of the same file name, and then both run in one job. The full name keeps them apart.
    for text in each(dejagnu, jobs):
        seen = collections.defaultdict(collections.Counter)
        for kind, name, what in re.findall(r'^(\w+): g\+\+\.target/riscv/tt/(\S+)\.C\s+(.*)$', text, re.M):
            seen[name][kind] += 1
            if kind not in ('PASS', 'XFAIL'):
                fail['as GCC meant it'].append(f'{name}: {kind}: {what}')
        for name, c in seen.items():
            results[name] = c
    for t in tests:
        if not results[t.name]['PASS']:
            fail['as GCC meant it'].append(f'{t.name}: no result')
    total = sum(results.values(), collections.Counter())
    bad = {x.split(':')[0] for x in fail['as GCC meant it']}
    print(f'V2: as GCC meant it: {len(tests) - len(bad)} of {len(tests)} tests pass, {total["PASS"]} separate expectations, '
          f'{time.time() - t0:.0f} s')
    counts.update({'tests as GCC meant them': len(tests), 'of them passed': len(tests) - len(bad)})
    if not fail['as GCC meant it']:
        del fail['as GCC meant it']


# ---- mode llvm -----------------------------------------------------------------------------------------------------------------

def compile_one(job):
    """One test by one compiler: to IR, or to assembly and then an object. Returns (exit code, messages, object problem)."""
    side, t = job
    out = f'{W}/{side}/{t.id}'
    if side == 'ref':
        cc, flags = [GXX], t.flags(SFPI)
    else:
        cc, flags = TEST, [f for f in t.flags(f'{W}/sfpi') if not (clang and f in GCC_ONLY)] + shlex.split(a.test_args)
    if a.ir and side == 'test' and clang:
        r = sh([*cc, *flags, '-S', '-emit-llvm', '-o', f'{out}.ll', t.path])
        return r.returncode, r.stderr, None
    r = sh([*cc, *flags, '-S', '-o', f'{out}.s', t.path])
    if r.returncode or t.errors:
        return r.returncode, r.stderr, None
    make = [*cc, '-mcpu=tt-bh-tensix', '-c', '-o', f'{out}.o', f'{out}.s']
    asm = sh(make)
    if asm.returncode:
        # GCC writes a few instructions that its own assembler refuses. There is no reference for those functions, so they are
        # taken out of both sides. Anything else that is refused stays a failure.
        text = open(f'{out}.s').read()
        if side == 'ref':
            lines = {int(n) for n in re.findall(r'\.s:(\d+): Error', asm.stderr)}
            for m in lanes.FUNC.finditer(text):
                first = text[:m.start()].count('\n') + 1
                if any(first <= n <= first + m[0].count('\n') for n in lines):
                    refused[t.name].add(m[1])
        if refused[t.name]:
            open(f'{out}.s', 'w').write(lanes.without(text, refused[t.name]))
            asm = sh(make)
    if asm.returncode:
        return 0, r.stderr, 'its assembly is refused: ' + next((l for l in asm.stderr.splitlines() if 'rror' in l), '')[-200:]
    who, what = binaries.built_by(f'{out}.o')
    if who != ('clang' if side == 'test' and clang else 'gcc'):
        return 0, r.stderr, f'built by the wrong compiler: {what}'
    return 0, r.stderr, None


def count(path):
    """Instructions of each function in an object, by name. Tenstorrent's disassembler reads both compilers' objects."""
    r = sh([T + 'objdump', '-d', '--no-show-raw-insn', path])
    if r.returncode:
        raise SystemExit(f'V2 FAIL: cannot read {path}: {r.stderr[-300:]}')
    out, now = collections.defaultdict(collections.Counter), None
    for l in r.stdout.splitlines():
        if m := re.match(r'[0-9a-f]+ <([^>]+)>:', l):
            if not m[1].startswith('.L'):
                now = out[m[1].split('.')[0]]        # parts such as f.cold belong to f
        elif (m := re.match(r'\s+[0-9a-f]+:\s+(\S+)', l)) and now is not None:
            # Lanes do not show most configuration registers, so writes to different ones count as different instructions.
            to = re.match(r'\s+[0-9a-f]+:\s+sfpconfig\s+(?:L)?(\d+)', l)
            now[m[1] + (f'->{to[1]}' if to else '')] += 1
    return out


def judged(c, tensix):
    vec = {k: n for k, n in c.items() if k.startswith(('sfp', 'tt'))}
    return vec if tensix else {k: n for k, n in c.items() if k not in PLAIN}


def symbols(path):
    """(functions defined, names used but not defined, variables that start at zero)"""
    s = [l.split() for l in sh([T + 'nm', path]).stdout.splitlines()]
    return ([x[2] for x in s if len(x) == 3 and x[1] in 'TW'], [x[-1] for x in s if x[-2] == 'U'],
            [x[2] for x in s if len(x) == 3 and x[1] == 'B'])


def accepted():
    """Tests that GCC rejects and LLVM accepts by decision: test, ID, reason."""
    out = {}
    for n, l in enumerate(open(f'{HERE}/differs.txt'), 1):
        if l.strip() and l[0] != '#':
            f = l.split(None, 2)
            if len(f) < 3 or not re.fullmatch(r'[A-Z]+-[\w-]+', f[1]):
                sys.exit(f'V2 FAIL: differs.txt:{n}: needs a test, an ID and a reason')
            out[f[0]] = f[1]
    return out


def unkept():
    """L registers that GCC happens to leave a value in and LLVM need not: test and function -> registers."""
    out = collections.defaultdict(set)
    for n, l in enumerate(open(f'{HERE}/not-kept.txt'), 1):
        if l.strip() and l[0] != '#':
            f = l.split(None, 4)
            if len(f) < 5 or not re.fullmatch(r'L[0-7]', f[2]) or not re.fullmatch(r'[A-Z]+-[\w-]+', f[3]):
                sys.exit(f'V2 FAIL: not-kept.txt:{n}: needs test, function, register, ID and reason')
            out[f[0], f[1]].add(f[2])
    return out


def allowed():
    """Listed differences in counts: test, function, instruction, GCC's count, ours, reason."""
    out = {}
    for n, l in enumerate(open(a.differences), 1) if os.path.exists(a.differences) else []:
        if l.strip() and l[0] != '#':
            f = l.split(None, 5)
            if len(f) < 6:
                sys.exit(f'V2 FAIL: {a.differences}:{n}: needs test, function, instruction, two counts and a reason')
            out[tuple(f[:3])] = (int(f[3]), int(f[4]))
    return out


def faults():
    """Tests whose expected output holds a fault of GCC that spec/ lists (ADR-012). Two results: {(test, function): {instruction: right count}}, and
    {(test, function): (repair, ID)} for those whose lanes are wrong. Nothing if GCC is to be copied."""
    count, lane = collections.defaultdict(dict), {}
    if not (a.gcc_faults == 'correct' or clang and not a.gcc_faults):
        return count, lane
    for n, l in enumerate(open(f'{HERE}/gcc-faults.txt'), 1):
        if l.strip() and l[0] != '#':
            t, f, k, x, why = l.split(None, 4)
            if k == 'lanes':
                if x not in lanes.REPAIRS or not (i := re.search(r'\b(FND-\d+)\b', why)):
                    sys.exit(f'V2 FAIL: gcc-faults.txt:{n}: needs one of {sorted(lanes.REPAIRS)} and the ID of the finding')
                lane[t, f] = x, i[1]
            else:
                count[t, f][k] = int(x)
    return count, lane


def compare_counts():
    ok, used, n = allowed(), set(), 0
    right = faults()[0]
    for t in good:
        ref, got = count(f'{W}/ref/{t.id}.o'), count(f'{W}/test/{t.id}.o')
        for f in sorted(ref):
            if f in refused[t.name]:
                continue
            n += 1
            tensix = any(k.startswith(('sfp', 'tt')) for k in [*ref[f], *got[f]])
            for k, v in right.get((t.name, f), {}).items():
                ref[f][k] = v
            r, g = judged(ref[f], tensix), judged(got[f], tensix)
            for k in sorted({*r, *g}):
                x = r.get(k, 0), g.get(k, 0)
                if x[0] == x[1]:
                    continue
                if ok.get((t.name, f, k)) == x:
                    used.add((t.name, f, k))
                else:
                    fail['counts'].append(f'{t.name}: {f}: {k}: {"spec" if k in right.get((t.name, f), ()) else "GCC"} {x[0]}, under test {x[1]}')
        if extra := set(got) - set(ref):
            fail['counts'].append(f'{t.name}: functions that GCC does not have: {sorted(extra)}')
    if a.tests == ['*']:
        for k in sorted(set(ok) - used):
            fail['counts'].append(f'{k[0]}: {k[1]}: {k[2]}: listed as a difference, but it is not there')
    print(f'V2: counts: {n} functions compared, {len({tuple(x.split(": ")[:2]) for x in fail["counts"]})} differ, '
          f'{len(used)} listed differences')
    counts['functions compared by count'] = n


def arguments(kinds, rng, k, tensix):
    """Words for the arguments of call number k."""
    out = []
    for x in kinds:
        if x.endswith('*'):
            out.append('memory')
        elif 'long long' in x:
            out += [rng.getrandbits(32), rng.getrandbits(32)]
        else:
            # Even and small where vectors are involved: arguments become loop counts and addresses, and the simulator has no odd rows.
            out.append([0, 2, rng.randrange(4, 9, 2)][k] if tensix else [0, 1, 0xffffffff][k] if k < 3 else rng.getrandbits(32))
    return out


def not_run():
    """Programs that GCC's own build cannot run here: {program: (kind, reason)}. `simulator`: the simulator lacks something, a card may
    run it. `undefined`: the test's code is only meant to be looked at. It breaks a rule of the chip or needs code around it."""
    if a.not_run == 'update' or not os.path.exists(NOT_RUN):
        return {}
    return {f[0]: (f[1], f[2]) for l in open(NOT_RUN) if l.strip() and l[0] != '#' for f in [l.rstrip('\n').split(None, 2)]}


def inputs(name):
    """dst_reg[0..31] for one program. A lane holds the same kind of number in every vector, so that lanes 0 to 15 see ordinary arithmetic,
    where rounding shows, and the others see small integers, any bits, and special values. V3's own inputs mix the kinds."""
    r = np.random.default_rng([a.seed, *name.encode()])
    x = (r.normal(0, 4, (32, 32)) * 2.0 ** r.integers(-3, 4, (32, 32))).astype(np.float32).view(np.uint32)
    x[:, 16:22] = r.integers(-20, 21, (32, 6)).astype(np.int32).view(np.uint32)
    x[:, 22:24] = r.integers(0, 1 << 32, (32, 2), dtype=np.uint32)
    special = np.array([0, 0x80000000, 0x7f800000, 0xff800000, 0x7fc00000, 1, 0x80000001, 0x007fffff, 0x00800000, 0x7f7fffff, 0x3f800000,
                        0xbf800000, 0x3f000000, 0x7fffffff, 0xffffffff, 0xff7fffff], np.uint32)
    # Every vector meets all 16 of them in two programs that follow each other.
    half = 8 * (int(re.search(r'\d*$', name)[0] or 0) % 2)
    for v in range(32):
        x[v, 24:] = np.random.default_rng([a.seed, v]).permutation(special)[half:half + 8]
    # Some vectors are equal in some lanes, or a comparison for equality would never be true.
    same = r.random((32, 32)) < 0.15
    same[:, 24:] = False
    return np.where(same, x[0], x).astype('<u4')


def compare_lanes():
    listed, left_out = not_run(), {}
    free = unkept() if clang else {}
    frame = lanes.Frame(W)
    P, mended = f'{W}/programs', set()
    os.mkdir(P)
    programs, skipped, blind, canaries = {}, collections.defaultdict(list), [], set()
    wrong = {who: x for who, x in faults()[1].items() if any(t.name == who[0] for t in tests)}
    for side, reg in (('ref', 1), ('test', 2)):
        with open(f'{W}/{side}/v2_canary.s', 'w') as o:
            o.write(lanes.canary(W, reg))
    for t in good:
        asm = open(f'{W}/ref/{t.id}.s').read()
        text = lanes.functions(asm)
        fs, undefined, buffers = symbols(f'{W}/ref/{t.id}.o')
        for f in {f for x, f in wrong if x == t.name}:
            repaired = lanes.REPAIRS[wrong[t.name, f][0]](text.get(f, ''))
            if not repaired:         # the list is out of date, or the fault was never there
                fail['lanes'].append(f'{t.name}: {f}: gcc-faults.txt lists {wrong[t.name, f][1]}, but GCC\'s code does not have it')
                continue
            asm, text[f] = asm.replace(text[f], repaired), repaired
            with open(f'{W}/ref/{t.id}.s', 'w') as o:
                o.write(asm)
        for f in refused[t.name]:
            skipped["GCC's own assembler refuses it"].append(f'{t.name}: {f}')
        for f in fs:
            if f not in text:
                sys.exit(f'V2 FAIL: {t.name}: {f} is in the object but not in the assembly')
            code = lanes.parse(text[f])
            if any(n == 'ebreak' for _, n, _ in code):
                skipped['it stops the core on purpose'].append(f'{t.name}: {f}')
                continue
            plain = sh([T + 'c++filt', f]).stdout.strip()
            while '<' in plain:         # template arguments may hold brackets and commas of their own
                plain = re.sub(r'<[^<>]*>', '', plain)
            if m := re.search(r'(\w+)\((.*)\)$', plain):
                name, kinds = m[1], [x.strip() for x in m[2].split(',') if x.strip()]
            else:                       # extern "C": the name says nothing about the arguments
                name, kinds = f, t.parameters(f)
            tensix = any(n.startswith(('SFP', 'TT', '.ttinsn')) for _, n, _ in code)
            back = t.returns(name)
            hand, leftovers = lanes.hand_over(code)
            hand = [x for x in hand if x not in free.get((t.name, f), ())]
            if leftovers:
                skipped['it reads a vector register after GCC reused it'].append(f'{t.name}: {f}: {", ".join(sorted(leftovers))}')
                continue
            seen = hand or back or 'memory' in arguments(kinds, random.Random(0), 0, tensix) or \
                any(n.startswith(('SFPSTORE', 'TT', '.ttinsn')) or (n == 'SFPCONFIG' and int(o[0]) in range(11, 15)) for _, n, o in code) or any(u in lanes.VARS for u in undefined)
            if not seen:
                blind.append(f'{t.name}: {f}')
            calls = {u: bool(re.search(rf'^\t(?:call|tail)\t{re.escape(u)}$', asm, re.M)) for u in undefined}
            numbers = [x for x in kinds if not x.endswith('*')]
            for k in range(2 if not numbers else 3 if tensix else 6):          # each with its own input
                n = f'{t.id}__{f}__{k}'
                # What the simulator lacks is GCC's wrong instruction, so a repaired function runs there. On the card it belongs to the list as before.
                here = n in listed and (t.name, f) in wrong and not a.card and a.not_run == 'skip'
                if here:
                    mended.add(n)
                if not here and ((n in listed) != (a.not_run == 'only') or (a.not_run == 'only' and listed[n][0] != 'simulator')):
                    if n in listed:
                        left_out[n] = (t.name, f)
                    continue
                programs[n] = (t.name, f)
                args = arguments(kinds, random.Random(f'{a.seed} {n}'), k, tensix)
                with open(f'{P}/{n}.cc', 'w') as o:
                    o.write(frame.program(f'{t.id}.s', f, args, calls, buffers, 2 - k % 2))
                inputs(n).tofile(f'{P}/{n}.in')
                with open(f'{P}/{n}.undef', 'w') as o:
                    o.writelines(f'{33 + i} ffffffff\n' for i in range(8) if f'L{i}' not in hand)
                    o.writelines(f'{41 + i} ffffffff\n' for i in range(back, 2))
        if any(p[0] == t.name for p in programs.values()):         # V3 runs programs by name, so this one comes after all of the test's
            n = f'{t.id}__zz_canary'
            canaries.add(n)
            inputs(n).tofile(f'{P}/{n}.in')
            with open(f'{P}/{n}.cc', 'w') as o:
                o.write(frame.program('v2_canary.s', 'v2_canary', [], {}, []))
            with open(f'{P}/{n}.undef', 'w') as o:
                o.writelines(f'{i} ffffffff\n' for i in range(32, 64))
    os.mkdir(f'{W}/out')
    r = sh([sys.executable, f'{HERE}/../v3/run.py', P, '--cc', a.cc, '--seed', str(a.seed), '--jobs', str(a.jobs), '--limit', '20',
            f'--ref-args=-Wa,-I{W}/ref', f'--test-args=-Wa,-I{W}/test', *(['--card'] if a.card else [])],
           {'OUT': f'{W}/out', 'EVIDENCE': 'off'})        # its planted differences would be recorded as failures
    done = re.search(r'^V3: (\d+) of (\d+) programs agree', r.stdout, re.M)
    if not done or int(done[2]) != len(programs) + len(canaries):
        sys.exit(f'V2 FAIL: the V3 runner stopped:\n{r.stdout[-1500:]}{r.stderr[-1500:]}')
    bad, found, alive, files = set(), {}, set(), set()
    m = re.search(r'failures are in (\S+)', r.stdout)
    for l in open(f'{m[1]}/failures.txt') if m else []:
        n = re.match(r'\w+', l)[0]
        if n in canaries:
            if re.search(r'\d+ lanes differ, first dst_reg\[0\]', l):
                alive.add(n)
                continue
        t, f = programs.get(n, (n, ''))
        if a.not_run == 'update' and (e := re.search(r': GCC: \[\d+\] ERROR: (\w+): (.*?); under test', l)):
            found[n] = ('simulator' if e[1] == 'UnsupportedFunctionality' else 'undefined', e[2])
            continue
        bad.add((t, f))
        files |= {x for x in os.listdir(m[1]) if x.startswith(n + '.')}
        fail['lanes'].append(f'{t}: {f}: {l.strip()}')
    for n in sorted(canaries - alive):
        fail['lanes'].append(f'{n}: V3 does not see a planted difference after this test, so its other results mean nothing')
    if files:
        kept = tempfile.mkdtemp(prefix='v2-fail-', dir=OUT)
        for x in files:
            shutil.copy(f'{m[1]}/{x}', kept)
        print(f'V2: programs, inputs and results of the lane failures are in {kept}')
    if a.not_run == 'update':
        head = [l for l in open(NOT_RUN) if l[0] == '#'] if os.path.exists(NOT_RUN) else []
        with open(NOT_RUN, 'w') as o:
            o.writelines(head + [f'{n} {k} {why}\n' for n, (k, why) in sorted(found.items())])
        left_out = {n: programs.pop(n) for n in found}
        listed = found
    ran = set(programs.values())
    ran_whole.update(ran - set(left_out.values()))
    unseen.update(canaries - alive)
    for n, who in left_out.items():
        if who not in ran:
            what = {'simulator': 'the simulator lacks something', 'undefined': 'it is not a valid program by itself'}[listed[n][0]]
            if not any(x.startswith(f'{who[0]}: {who[1]}: ') for x in skipped[what]):       # one reason for each function
                skipped[what].append(f'{who[0]}: {who[1]}: {listed[n][1]}')
    if a.tests == ['*'] and a.not_run == 'skip':
        for n in sorted(set(listed) - set(left_out) - mended):
            fail['lanes'].append(f'{n}: in not-run.txt, but there is no such program')
    print(f'V2: lanes: {len(ran) - len(bad)} of {len(ran)} functions agree, in {len(programs)} programs, seed {a.seed}, '
          f'{"card" if a.card else "simulator"}. {len(set(blind) & {f"{t}: {f}" for t, f in ran})} of them leave nothing but the mask. '
          f'V3 saw {len(alive)} of {len(canaries)} planted differences in between')
    if listed_wrong := sorted(who for who in wrong if who in ran):
        print(f'V2: GCC wrong by a listed fault: {len(listed_wrong)} functions, judged against GCC\'s code with the fault repaired: '
              + ', '.join(f'{t} {f} ({wrong[t, f][1]})' for t, f in listed_wrong))
    counts.update({'GCC wrong by a listed fault': len(listed_wrong), 'functions run': len(ran), 'functions that agree': len(ran) - len(bad), 'programs': len(programs),
                   'functions not run': sum(map(len, skipped.values())), 'planted differences': len(canaries), 'planted differences seen': len(alive)})
    for why, x in skipped.items():
        print(f'V2: not run, {why}: {len(x)} functions')
        if a.list:
            print(*[f'      {y}' for y in x], sep='\n')
    if a.list:
        print('V2: leave nothing but the mask:', *[f'      {y}' for y in blind], sep='\n')


def by_effect():
    global TEST, good
    r = sh([f'{HERE}/../cc/setup', f'{W}/sfpi', SFPI, a.cc, 'test'])
    if r.returncode:
        sys.exit(f'V2 FAIL: {r.stderr[-500:]}')
    conf = dict(l.split('=', 1) for l in open(f'{W}/sfpi/cc.conf').read().splitlines())
    TEST = [a.cc] + (shlex.split(shlex.split(conf['TEST_ARGS'])[0]) if shlex.split(conf['TEST_ARGS']) else []) 
    for d in ('ref', 'test'):
        os.mkdir(f'{W}/{d}')
    res = {}
    for s in ('ref', 'test'):         # GCC first: it decides which functions have a reference
        res.update(zip([(s, t) for t in tests], each(compile_one, [(s, t) for t in tests])))
    good = []
    # GCC itself is always judged by what the tests say.
    decided, differ = accepted() if clang else {}, []
    for t in tests:
        if why := t.verdict(*res['ref', t][:2]) or res['ref', t][2]:
            fail['reference'].append(f'{t.name}: GCC: {why}')
        why = t.verdict(*res['test', t][:2])
        if t.name in decided:
            why = None if why == 'wrongly accepted' else f'differs.txt says that LLVM accepts it, but: {why or "it is rejected as the test says"}'
            differ += [t.name] if not why else []
        if why and a.ir and t.lacks_errors_only(*res['test', t][:2]):
            later.add(t.name)
        elif why:
            fail['accept'].append(f'{t.name}: {why}')
        elif res['test', t][2]:
            fail['assemble'].append(f'{t.name}: {res["test", t][2]}')
        elif not t.errors:
            good.append(t)
    no = sum(bool(t.errors) for t in tests)
    print(f'V2: accept: {len(tests) - len(fail["accept"]) - len(later)} of {len(tests)} tests as they say: {len(tests) - no} to accept, {no} to reject'
          + (f'. {len(differ)} accepted by decision: ' + ' '.join(differ) if differ else ''))
    if later:
        print(f'V2: not judged here, {len(later)} tests that lack errors after LLVM IR. The run without --ir judges them: ' + ' '.join(sorted(later)))
    counts.update({'tests judged by effect': len(tests) - len(later), 'errors not come yet after LLVM IR': len(later),
                   'accepted or rejected as they say': len(tests) - len(fail['accept']) - len(later) - len(differ),
                   'accepted by decision': len(differ)})
    for s in built:
        built[s].update(binaries.built_by(f'{W}/{s}/{t.id}.o')[1] for t in good if os.path.exists(f'{W}/{s}/{t.id}.o'))
    if 'counts' in PART:
        compare_counts()
    if 'lanes' in PART:
        compare_lanes()


def covered():
    """The spec IDs of functions that passed, and those of functions that failed. See the top of this file. Adds the latter to the lines of the
    failures."""
    if MODE == 'gcc':
        return set(), set()
    lines = [l.split() for l in open(f'{HERE}/ids.txt') if l[0] != '#']
    whole, wrong = {t.name for t in tests if t.errors} - later, set()
    for part, x in fail.items():
        for i, l in enumerate(x):
            t, f = (l.split(': ') + [''])[:2]
            hit = [y for y in lines if y[0] == t]
            hit = [y for y in hit if y[1] == f] or ([] if part == 'lanes' else hit)      # one function, or the test as a whole
            if hit:
                bad = {y for h in hit for y in h[3:]}
                wrong |= bad
                x[i] += f' [{" ".join(sorted(bad))}]'
    if unseen:
        return set(), set()
    return {i for t, f, _, *ids in lines if (f == '*' and t in whole) or (t, f) in ran_whole for i in ids} - wrong, wrong


refused = collections.defaultdict(set)
later = set()       # with --ir: tests whose errors the back end gives
counts, ran_whole, unseen, built = {}, set(), set(), {'ref': collections.Counter(), 'test': collections.Counter()}
good = []
if MODE in ('gcc', 'both'):
    as_meant()
if MODE in ('llvm', 'both'):
    by_effect()
ids, failed = covered()
for k, v in fail.items():
    if v:
        print(f'FAIL {k}: {len(v)} in {len({x.split(":")[0] for x in v})} tests, for example')
        for x in v[:8]:
            print('   ', x[:300])
bad = any(fail.values())
if bad:
    with open(f'{OUT}/v2-failures.txt', 'w') as f:
        f.writelines(f'{k}: {x}\n' for k, v in fail.items() for x in v)
    print(f'all failures: {OUT}/v2-failures.txt')
if 'functions compared by count' in counts:
    more, fewer = set(), set()
    for x in fail['counts']:
        if m := re.fullmatch(r'(.*?: .*?): \S+: GCC (\d+), under test (\d+).*', x):
            (more if int(m[3]) > int(m[2]) else fewer).add(m[1])
    counts.update({'functions with more instructions': len(more - fewer), 'functions with fewer instructions': len(fewer - more), 'functions with other instructions': len(more & fewer)})
shutil.rmtree(W, ignore_errors=True)
print(f'V2 {"FAIL" if bad else "PASS"} in {time.time() - t0:.0f} s')
evidence.write('v2', target=TARGET, seed=a.seed, counts=counts, failures=[f'{k}: {x}' for k, v in fail.items() for x in v], ids=ids | failed, failed_ids=failed,
               compilers={'reference': (GXX, built['ref']), 'test': (a.cc, built['test'])}, notes=f'mode {MODE}, parts {",".join(sorted(PART))}, tests {" ".join(a.tests)}')
sys.exit(bad)
