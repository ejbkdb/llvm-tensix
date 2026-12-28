#!/usr/bin/env python3
"""V8: the user's fast Qwen, with its chip firmware from GCC or LLVM, must give the same answers at the same speed.

  run.py build <name> [--cc <compiler>] [--rules test]      host. A copy of the user's source, built in work/out/HW/v8/<name>. No card
  run.py judge <name> <name of GCC's build>                 host. S1's checker over the firmware of both, by the rule of checks/hw/gate_compare.py. No card
  run.py serve <name> [--rounds 1] [--only a,b]             host, card free: one server run on the 50 prompts, about 6 minutes a round
  run.py speed <name> [--rounds 6] [--users 1]              as serve, but time to the first token and rate, streamed, of the prose prompts. The engine takes 1 to 8 users
  run.py compare <a.jsonl> <b.jsonl> [more of b's build] [--cc <compiler of b>]    are the answers the same? --cc: writes the record v8, by which tools/test.py scores
  run.py faster --gcc <3 files> --other <3 files>           is the other build as fast? For G3

`build` without --cc uses SFPI 7.76.0 as the user's build.sh does, and must give the user's own binary, byte for byte. With --cc every firmware
program is built by that compiler, or those that the rules file of checks/cc names (G3 moves one at a time). The host program is always g++'s. The
engine's own checks of size and of banned instructions run in its make.py. --args '-w -g' adds arguments to that compiler's: -w since make.py stops at any output, -g for `judge`.
`serve` starts firmware of --cc only after `judge` has passed for these very bytes.
`serve` writes work/out/HW/v8/<name>-<time>.jsonl. `compare` fails if an answer, a reason to stop, a token count or a tool call differs. It prints
the speed and does not judge it.
The engine gives no token numbers, so tokens are compared by their text and their count. Four prompts ask for log
probabilities, but the user's build of the engine is older than that feature and ignores it. A wrong digit that never changes the best token stays unseen.
Speed: `faster` must see a difference of 1 %. GCC's own two rounds of 2026-12-28 differed by 3.8 % in their medians, and the second was faster on nearly every prompt. So
the two compilers run in turn, GCC, LLVM, LLVM, GCC, GCC, LLVM, each time `serve <name> --rounds 4`, and the first round of each run does not count. That leaves
9 rounds for each compiler, about 2 hours in all. With the spread of those two rounds, drawn at random 600 times, the result was off by 0.42 % or less in 95 of 100
draws; with 6 rounds by 0.61 %. The limit is therefore 0.5 %, half of what must show. Two rounds are little to learn a spread from, so `faster` first
compares GCC's odd rounds with its even ones and fails, whatever LLVM did, if they differ by more than the limit.
What a pass proves: this build of the firmware gives GCC's answers on these prompts, for one user without drafting.
What it does not prove: other settings, other prompts. Speed is of the whole answer, reading the prompt included.
"""
import argparse, glob, hashlib, json, os, re, shutil, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import answers
ROOT = os.path.abspath(f'{HERE}/../..')
sys.path[:0] = [f'{ROOT}/checks/hw', f'{ROOT}/tools/trace']
import compiler, evidence
WORK = os.path.abspath(f'{ROOT}/../..')
SOURCE, SFPI = f'{WORK}/ref/models/ttlab/source', '/ref/models/ttlab/sfpi'
USER = os.path.expanduser('~/Pictures/pies/regen')
WEIGHTS = 'models--tt-hous--Qwen4-35B-A3B-p150-ttq/snapshots/9a28a3236f6476de726d4a2f1d609a74604f9b8e'      # as fast-model
RATE = lambda x: x['usage']['completion_tokens'] / x['seconds']
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()


def build(a):
    d = f'{WORK}/out/HW/v8/{a.name}'
    if os.path.exists(d):
        sys.exit(f'{d} exists. Each build starts clean: use another name')
    shutil.copytree(SOURCE, d, ignore=shutil.ignore_patterns('_out'))
    sfpi, log = f'{WORK}/ref/models/ttlab/sfpi', f'{d}/cc.log'
    mounts = ['-v', f'{WORK}/ref/models:/ref/models:ro', '-v', f'{d}:{d}']
    if a.cc:
        sfpi = f'{d}/sfpi'
        subprocess.run([f'{ROOT}/dev.sh', 'HW', 'env', f'CC_LAST_ARGS={a.args}', 'checks/cc/setup', sfpi, SFPI, a.cc, a.rules], cwd=ROOT, check=True)
        for p in (ROOT, os.path.dirname(os.path.dirname(os.path.realpath(a.cc)))):
            mounts += ['-v', f'{p}:{p}:ro']
    else:
        mounts += ['-v', f'{sfpi}:{sfpi}:ro']
    subprocess.run(['docker', 'run', '--rm', '--init', '--name', f'ttllvm-HW-v8build-{os.getpid()}', '--network', 'none', '--memory', '10g', '--memory-swap', '10g', '--oom-score-adj', '800', '--cpus', '16',
                    '--user', f'{os.getuid()}:{os.getgid()}', '-e', f'CC_LOG={log}', *mounts, '-w', d, 'tt-lab-build',
                    'python3', 'make.py', '-j', '16', '--env', f'SFPI_PATH={sfpi}', '_out/tt-lab'], check=True, stdout=subprocess.DEVNULL)
    engine, fail = open(f'{d}/_out/tt-lab', 'rb').read(), []
    for f in sorted(os.listdir(f'{d}/_out')):
        if f.endswith('.elf'):
            c = subprocess.run(['readelf', '-p', '.comment', f'{d}/_out/{f}'], capture_output=True, text=True).stdout
            who = sorted(set(re.findall(r'GCC: \([^)]*\) [\d.]+|clang version [^\n]*', c)))
            with open(f'{d}/_out/{f[:-3]}bin', 'rb') as b:
                inside = b.read() in engine
            print(f'  {f:32} {"inside the engine" if inside else "NOT INSIDE THE ENGINE":22} {", ".join(who)}')
            if not inside:
                fail.append(f)
    os.makedirs(f'{d}/engine/bin')
    shutil.copy(f'{d}/_out/tt-lab', f'{d}/engine/bin/')
    shutil.copytree(f'{USER}/runtime', f'{d}/engine/runtime')
    same = sha(f'{d}/engine/bin/tt-lab') == sha(f'{USER}/bin/tt-lab')
    print(f'{a.name}: the user\'s own binary: {"the same bytes" if same else "other bytes"}')
    if fail or not a.cc and not same:
        sys.exit(f'V8 build FAIL: {fail or "the GCC build is not the user's binary"}')


def loadmacro(d):
    """Uses of SFPLOADMACRO in the engine's sources and in every header that a firmware includes: by name in any spelling, and numbers that are such a word."""
    files = {os.path.join(r, f) for r, _, fs in os.walk(f'{d}/src') for f in fs}
    for f in glob.glob(f'{d}/_out/*risc*.d'):
        with open(f) as x:
            files |= {os.path.normpath(os.path.join(d, w)) for w in re.sub(r'\\\n', ' ', x.read()).split() if not w.endswith(':')}
    found, read = [], 0
    for f in sorted(files):
        try:
            with open(f, errors='replace') as x:
                lines = x.read().splitlines()
        except OSError:
            found.append(f'not readable: {f}')
            continue
        read += 1
        define = False                                 # inside a definition of the library's macros, which alone issues nothing
        for i, l in enumerate(lines, 1):
            define = bool(re.match(r'\s*#\s*define\s+TTI?_(OP_)?SFPLOADMACRO', l)) or define and lines[i - 2].endswith('\\')
            if re.search(r'loadmacro', l, re.I) and not define or re.search(r'\b0x93[0-9a-f]{6}(?![0-9a-f])', l, re.I):
                found.append(f'{f}:{i}: {l.strip()[:120]}')
    print(f'SFPLOADMACRO in the sources: {read} files read, {len(found)} uses')
    return found


def judge(a):
    d, gate = f'{WORK}/out/HW/v8', f'gate-{compiler.checker()}'      # both sides read by the same checker, today's
    for n in (a.name, a.gcc):
        if not os.path.exists(f'{d}/{n}/{gate}'):
            elfs = sorted(f'{d}/{n}/_out/{f}' for f in os.listdir(f'{d}/{n}/_out') if f.endswith('.elf'))
            blind = [f for f in elfs if '.debug_line' not in subprocess.run(['readelf', '-SW', f], capture_output=True, text=True).stdout]
            if blind:       # then nobody knows which line and who wrote an instruction, and the judgement refuses thousands of pairs for that alone
                sys.exit(f'{n}: {len(blind)} programs without debug information, build with --args "-w -g": {blind[0]}')
            subprocess.run([f'{ROOT}/dev.sh', 'HW', 'checks/hw/gate_folder.py', f'{d}/{n}/{gate}', *elfs], cwd=ROOT, check=True)
    macros = loadmacro(f'{d}/{a.name}')
    print('\n'.join(macros) or 'no use')
    r = subprocess.run([f'{ROOT}/checks/hw/gate_compare.py', '--causes', '--all-there-is', f'{d}/{a.name}/{gate}', f'{d}/{a.gcc}/{gate}'])
    if r.returncode == 0:
        with open(f'{d}/{a.name}/judged', 'w') as f:
            f.write(sha(f'{d}/{a.name}/engine/bin/tt-lab'))
    return r.returncode


def serve(a):
    b = f'{WORK}/out/HW/v8/{a.name}'
    if a.unjudged:
        print('No gate has judged this firmware. The comparison of the answers is the test (the integrator, 2026-12-28)')
    elif os.path.exists(f'{b}/sfpi') and (not os.path.exists(f'{b}/judged') or open(f'{b}/judged').read() != sha(f'{b}/engine/bin/tt-lab')):
        sys.exit(f'{a.name} has firmware of another compiler that `judge` has not passed')
    if os.path.exists(f'{b}/sfpi/cc.conf'):
        why = compiler.forbidden(open(f'{b}/sfpi/cc.conf').read())
        if why:
            sys.exit(f'refused, {why}')
    d, hub = f'{WORK}/out/HW/v8', os.environ.get('HF_HUB_CACHE', os.path.expanduser('~/.cache/huggingface/hub'))
    out, e = f'{d}/{a.name}-{"" if a.what == "serve" else f"speed{a.users}-"}{time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())}.jsonl', f'{d}/{a.name}/engine'
    with open(f'{d}/{a.name}/server.json', 'w') as f:       # as fast-model starts it, but on a port inside the container only
        json.dump({'model': 'v8', 'port': 8001, 'stop': 60, 'env': {'TT_LAB_DEVICES': '0'}, 'command': [
            f'{e}/runtime/ld-linux-x86-64.so.2', '--library-path', f'{e}/runtime', f'{e}/bin/tt-lab', 'serve', '--device', '--vchips', '--model-dir', f'/hub/{WEIGHTS}',
            '--host', '127.0.0.1', '--port', '8001', '--served-model-name', 'v8', '--users', str(a.users), '--context', str(a.context), '--mtp', '0', '--no-vision']}, f, indent=1)
    r = subprocess.run([f'{ROOT}/checks/hw/card', 'run', '--name', 'v8', '--own', '--check', f'v8_{a.what}', '--first', '600', '--image', 'tt-lab-build:latest', '-v', f'{hub}:/hub:ro', '--',
                        'python3', '-B', f'{HERE}/job.py', '--config', f'{d}/{a.name}/server.json', '--out', out, '--rounds', str(a.rounds),
                        *(['--speed', str(a.users)] if a.what == 'speed' else []), *(['--only', a.only] if a.only else [])], cwd=ROOT)
    print(out)
    return r.returncode


def compare(a):
    if a.cc:
        compiler.adopt(a.cc)
        evidence.start('v8', target='card')
    one, two = answers.load([a.a]), answers.load(a.b)
    n, fail = answers.same(one, two)
    counts = answers.counts(one, two)
    print(f'{counts["answers_equal"]} of {counts["answers"]} answers equal GCC\'s, {counts["answers_of_gcc_equal"]} of {counts["answers_of_gcc"]} of its own are the same each time')
    text, _ = answers.speed(one, two, RATE, 1)
    print(answers.probabilities(one, two))
    print(f'{n} prompts. Tokens per second of whole answers, median by round: {text}')
    for f in fail[:20]:
        print('FAIL', f)
    if a.cc:      # the run that a release is scored by. Without it this is a look at two files, and leaves no record
        evidence.write('v8', target='card', counts=counts, failures=fail, compilers={'test': (a.cc, None)}, notes='Compared: ' + ', '.join(map(os.path.basename, [a.a, *a.b])) + '. The runs on the card have records of their own')
    print(f'V8 {"FAIL: " + str(len(fail)) + " differences" if fail else "PASS"}')
    return bool(fail)


def faster(a):
    one, two = answers.load(a.gcc), answers.load(a.other)
    text, fail = answers.pace(one, two, RATE)
    print(f'Tokens per second of whole answers: {text}')
    for f in fail:
        print('FAIL', f)
    print(f'V8 speed {"FAIL" if fail else "PASS"}')
    return bool(fail)


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
sub = ap.add_subparsers(dest='what', required=True)
b = sub.add_parser('build'); b.add_argument('name'); b.add_argument('--cc'); b.add_argument('--rules', default='test'); b.add_argument('--args', default='-w')
j = sub.add_parser('judge'); j.add_argument('name'); j.add_argument('gcc')
for x, rounds in ('serve', 1), ('speed', 6):
    s = sub.add_parser(x); s.add_argument('name'); s.add_argument('--rounds', type=int, default=rounds); s.add_argument('--only')
    s.add_argument('--users', type=int, default=1); s.add_argument('--context', type=int, default=131072, help='of each user, as the engine takes it. The user has 131072')
    s.add_argument('--unjudged', action='store_true', help='firmware of another compiler that the gate has not judged. Only for a run that the integrator has decided on')
c = sub.add_parser('compare'); c.add_argument('a'); c.add_argument('b', nargs='+'); c.add_argument('--cc')
c = sub.add_parser('faster'); c.add_argument('--gcc', nargs='+', required=True); c.add_argument('--other', nargs='+', required=True)
a = ap.parse_args()
sys.exit({'build': build, 'judge': judge, 'serve': serve, 'speed': serve, 'compare': compare, 'faster': faster}[a.what](a))
