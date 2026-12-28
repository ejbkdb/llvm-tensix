#!/usr/bin/env python3
"""Random programs with nested conditions, built by LLVM with its own waits: does the card give what they mean?

  drawn.py prepare <folder> --cc <clang> [--count 400] [--seed n] [--without]      no card. Draws, builds, runs on the simulator, asks S1's checker
  drawn.py run <folder> --cc <clang> [--card] [--without]                          the programs that prepare left. On the card: checks/hw/card run --name drawn --kind v3 -- ...

--kind mask  the programs of checks/masks/run.py: LLVM IR with the condition intrinsics, conditions up to 6 deep, up to 8 live values, integers only. They hold
             no multiply-add, so almost no pair that needs a wait
--kind chain written here: plain SFPI, chains of products and sums, each read at once by an instruction of HAZ-001 to HAZ-011, some inside conditions, without
             constants. Dense in pairs that need a wait. On the simulator, which does not model a missing wait, LLVM's build must give what GCC's gives. The card
             is held against that result of the simulator
prepare leaves out the programs that LLVM refuses, for lack of registers, and fails if the simulator's result is not the program's meaning in every
defined lane, or if S1's checker finds a missing wait: such a program must not go on the card. It writes the digest of every object to <folder>/ready.json.
run passes if every defined lane of all 64 vectors is what the program means (chain: what the simulator gives), and the objects are those of ready.json.
--without: the same programs with LLVM's waits off, only those in which the checker then finds one missing. run then expects wrong lanes, and tells in how many
programs the card shows them. That says how much a pass with the waits is worth.
What a pass proves: this compiler built these programs so that they work on the card. What it does not prove: other programs, or parts of LLVM that are not in them.
"""
import argparse, glob, hashlib, itertools, json, os, random, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../../..')
sys.path[:0] = [f'{HERE}/..', f'{ROOT}/checks/v3/gen', f'{ROOT}/tools/trace']
import batch, compiler, evidence, gen, lang, results
JOBS = int(os.environ.get('JOBS', 12))
NOT_JOINED = '--ref-args=-fdisable-tree-rvtt_combine'      # GCC joins a product and a sum into one multiply-add, clang-b6a does not. The last bit differs. Later compilers join as GCC does (ADR-016): --joined
HEAD = '''// Written by checks/hw/own_waits/drawn.py
using namespace sfpi;
#define F(k) as<vFloat>(vInt(dst_reg[k].mode<DataLayout::I32>()))
#define OUT(k, v) dst_reg[32 + k].mode<DataLayout::I32>() = as<vInt>(v)'''
OFF = '--test-args=-mllvm -riscv-tt-insert-waits=0'


def chain(name):
    """A program of three values and 4 to 10 statements. The name gives the same program again."""
    r = random.Random(name)
    v, lines = ['a', 'b', 'c'], [f'    vFloat {x} = F({r.randrange(32)});' for x in 'abc']
    for k in range(r.randint(4, 10)):
        x, y, z = r.sample(v, 3)
        product = r.choice([f'{x} * {y}', f'{x} + {y}', f'{x} * {y} + {z}', f'{x} * {y}'])
        use = r.choice(['as<vFloat>(as<vInt>(t) & as<vInt>(Q))', 'as<vFloat>(as<vInt>(t) | as<vInt>(Q))', 'as<vFloat>(as<vInt>(t) + as<vInt>(Q))',
                        'as<vFloat>(as<vInt>(t) - as<vInt>(Q))', 'as<vFloat>(shft(as<vInt>(t), as<vInt>(Q)))', 'copyexp(Q, t)', 'copyman(Q, t)', 'copysgn(Q, t)',
                        'min(t, Q)', 'subvec_shflror1(t)', 'subvec_shflshr1(t)', 'abs(t)', 'approx_recip(t)', 't * Q']).replace('Q', r.choice([x, y]))
        body = f'{{ vFloat t = {product}; {x} = {use}; }}'
        if r.random() < .25 and 'subvec' not in use:     # in a condition those would bring in t from lanes that are off, where it has no value
            body = f'v_if (as<vInt>({y}) < as<vInt>({z})) {body} v_endif;'
        lines += [f'    {body}', f'    OUT({k}, {x});']
    return '\n'.join([HEAD, 'void program() {', *lines, '}', ''])


def write(args):
    folder, name, compiler_name, kind = args
    if kind == 'chain':
        with open(f'{folder}/{name}.cc', 'w') as f:
            f.write(chain(name))
        return
    _, body, x = batch.make(name)
    gen.write(folder, name, body, x, lang.run(body, x, ir=kind), llvm_ir=kind, compiler=compiler_name)


def meaning(name):
    _, body, x = batch.make(name)
    want = lang.run(body, x, ir=name.split('_')[0])
    return want.dst, want.ok


def missing_waits(path):
    r = subprocess.run([sys.executable, f'{ROOT}/checks/hazards/check.py', path], capture_output=True, text=True)
    found = [l.strip() for l in r.stdout.splitlines() if re.match(r'\s*HAZ-', l)]
    return found if r.returncode in (0, 1) and bool(found) == bool(r.returncode) else [f'the checker ended with {r.returncode}: {(r.stdout + r.stderr)[-200:]}']


def digest(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('what', choices=('prepare', 'run'))
ap.add_argument('folder')
ap.add_argument('--cc', required=True)
ap.add_argument('--count', type=int, default=400)
ap.add_argument('--seed', type=int, default=1)
ap.add_argument('--kind', choices=('mask', 'chain'), default='mask')
ap.add_argument('--card', action='store_true')
ap.add_argument('--joined', action='store_true', help='chain, prepare: GCC joins a product and a sum into one multiply-add, for a compiler that does so too')
ap.add_argument('--only', nargs='+', help='run: these programs of the folder only')
ap.add_argument('--without', action='store_true')
a = ap.parse_args()
compiler.adopt(a.cc)
target = 'card' if a.card and a.what == 'run' else 'simulator'
CHECK = f'drawn_{a.what}' + ('_without' if a.without else '')
evidence.start(CHECK, target=target)
W = tempfile.mkdtemp(prefix='drawn-', dir=os.environ['OUT'])
if a.what == 'prepare':
    if os.path.exists(a.folder):
        sys.exit(f'{a.folder} exists already')
    os.makedirs(a.folder)
    names = [f'chain_{a.seed}_{i}' for i in range(a.count)] if a.kind == 'chain' else list(itertools.islice(batch.mixed({'mask': 1}, a.seed, (1, 8), 6), a.count))
    who = batch.Options(a.cc, llvm_ir='mask').compiler
    with ProcessPoolExecutor(JOBS) as pool:
        list(pool.map(write, [(a.folder, n, who, a.kind) for n in names], chunksize=8))
    ready = {'kind': a.kind, 'joined': a.joined, 'seed': a.seed, 'cc': os.path.realpath(a.cc), 'without': a.without}
else:
    with open(f'{a.folder}/ready.json') as f:
        ready = json.load(f)
    names = sorted(a.only or ready['objects'])
    if a.only:
        folder, a.folder = a.folder, f'{W}/only'
        os.mkdir(a.folder)
        for n in a.only:
            for f in glob.glob(f'{folder}/{n}.*'):
                shutil.copy(f, a.folder)
        shutil.copy(f'{folder}/simulator.npz', a.folder)
    if ready['cc'] != os.path.realpath(a.cc) or ready['without'] != a.without:
        sys.exit('ready.json is for another compiler or build')
HOW = ['--cc', a.cc, '--jobs', str(JOBS), *([OFF] if a.without else []), *([NOT_JOINED] if ready['kind'] == 'chain' and not ready.get('joined') else [])]
got, why = results.run(a.folder, target, W, ready['seed'], args=HOW)
fail, counts = [], {'programs': len(names)}
state = lambda n: why.get((n, 'test')) or why.get((n, 'ref')) or 'GCC: ok; under test: ok'      # V3 has one line for both sides
refused = [n for n in names if 'does not build' in state(n).split('; under test: ')[-1]]        # a refusal of GCC does not matter: it is not asked for the result
good = [n for n in names if (n, 'test') in got and n not in refused]
fail += [f'{n}: {why.get((n, "test"), "no result")[:300]}' for n in names if n not in refused and n not in good]
if ready['kind'] == 'mask':
    with ProcessPoolExecutor(JOBS) as pool:
        want = dict(zip(good, pool.map(meaning, good, chunksize=8)))
elif a.what == 'prepare':
    want = {n: (got[n, 'test'][0], np.ones((64, 32), bool)) for n in good}
else:
    with np.load(f'{a.folder}/simulator.npz') as f:
        want = {n: (f[n], np.ones((64, 32), bool)) for n in good}
wrong = {n: int(((got[n, 'test'][0] != want[n][0]) & want[n][1]).sum()) for n in good}
if ready['kind'] == 'chain' and a.what == 'prepare':      # is LLVM's program right at all? GCC's build of the same source says so, on the simulator
    wrong = {n: int((got[n, 'test'][0] != got[n, 'ref'][0]).sum()) if (n, 'ref') in got else 0 for n in good}
bad = [n for n in good if wrong[n]]
counts.update(refused_by_llvm=len(refused), refused_by_gcc_only=sum('GCC: does not build' in state(n) for n in good), ran=len(good), programs_with_wrong_lanes=len(bad), defined_words=int(sum(want[n][1].sum() for n in good)))
if a.what == 'prepare':
    fail += [f'{n}: {wrong[n]} lanes wrong on the simulator' for n in bad]
    with ThreadPoolExecutor(JOBS) as ex:
        found = dict(zip(good, ex.map(lambda n: missing_waits(got[n, 'test'][2]), good)))
    counts['programs_with_a_missing_wait'] = sum(map(bool, found.values()))
    if a.without:
        good = [n for n in good if found[n]]
    else:
        fail += [f'{n}: {x}' for n in good for x in found[n]]
    left = [n for n in good if n not in bad and (a.without or not found[n])]
    for f in os.listdir(a.folder):
        if f.rsplit('.', 1)[0] not in left:
            os.remove(f'{a.folder}/{f}')
    again = {n: got[n, 'test'][0] for n in left}
    if len(left) != len(names):      # V3 draws the old contents of registers by a program's place in the list, and undefined lanes show them. So once more with the final list
        again = {n: v[0] for (n, side), v in results.run(a.folder, target, W, a.seed, args=HOW)[0].items() if side == 'test'}
        fail += [f'{n}: a second run gives another result' for n in left if ((again[n] != got[n, 'test'][0]) & want[n][1]).any()]
    np.savez_compressed(f'{a.folder}/simulator.npz', **again)
    ready['simulator_ran_the_final_list'] = True
    ready['objects'] = {n: digest(got[n, 'test'][2]) for n in left}
    with open(f'{a.folder}/ready.json', 'w') as f:
        json.dump(ready, f, indent=1)
    counts['left_for_the_card'] = len(left)
    if not left:
        fail.append('no program is left')
else:
    with np.load(f'{a.folder}/simulator.npz') as f:
        sim = {n: f[n] for n in names}
    fail += [f'{n}: the object is not the one that was judged' for n in good if digest(got[n, 'test'][2]) != ready['objects'][n]]
    # A lane without a defined value shows what a register held before the program. That is no fault, so these are counted and not judged.
    counts['undefined_words_not_judged'] = int(sum((~want[n][1]).sum() for n in good))
    counts['of_these_not_the_simulators'] = int(sum(((got[n, 'test'][0] != sim[n]) & ~want[n][1]).sum() for n in good))
    if refused:
        fail.append(f'{len(refused)} programs do not build any more, first {refused[0]}')
    if a.without:
        if a.card and not bad:
            fail.append('nothing went wrong without the waits, so these programs cannot show a missing one')
    else:
        fail += [f'{n}: {wrong[n]} lanes wrong, first ' + batch.first(got[n, 'test'][0], *want[n]) for n in bad]
for f in fail[:20]:
    print('FAIL', f)
print(f'Random programs of kind {ready["kind"]}, {a.what}{", waits off" if a.without else ""} {"FAIL" if fail else "PASS"}: {counts}, seed {ready["seed"]}, {target}')
used = [got[n, 'test'][2] for n in names if (n, 'test') in got]
evidence.write(CHECK, target=target, seed=ready['seed'], counts=counts, failures=fail, ids=[],
               compilers={'reference': (batch.GXX, [got[n, 'ref'][2] for n in names if (n, 'ref') in got]), 'test': (a.cc, used)})
shutil.rmtree(W)
sys.exit(bool(fail))
