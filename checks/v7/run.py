#!/usr/bin/env python3
"""V7: Inkling 2 Mini, with its kernels from GCC or LLVM, must give the same answers at the same speed.

  run.py serve <name> [--cc <compiler>] [--rules <file>] [--rounds 1] [--only a,b] [--keep-cache]    host, card free: one server run on the 50 prompts
  run.py speed <name> [same options]        one server run: time to the first token and rate, for 1 and for 16 users
  run.py compare <a.jsonl> <b.jsonl>... [--cc <compiler of b>]     are the answers the same? --cc: writes the record v7, by which tools/test.py scores
  run.py faster --gcc <x.jsonl>... --other <y.jsonl>...      is the other side as fast as GCC? Files of `speed`, three server starts for each side.
                                                                  --also <z.jsonl>: a start of GCC that counts only for its spread

The image, its tt-metal, the weights and every setting are those of the user's launcher ~/Pictures/pies/inkling (the `long` profile with its two fixes),
which is read, not copied: a changed launcher changes this run. Differences: no network, the weights are mounted read-only, and kernels and tensors
go to a new, empty cache under work/out/HW/v7/<name>. The user's own cache is never touched. --keep-cache goes on with the cache of an earlier run
of that name, to leave the long first compilation out.
`speed` must be run in the same way for both compilers: on processors of its own (`card run --own`), with the same number of rounds, after a new server start. <file>.host
says what the host did in each round. Without own processors GCC's rounds differed by 9 % with one user and by 42 % with 16, and 16 users got a third of the speed or less.
`faster` compares a prompt in a round only with the same prompt in the same round of another start. The server guesses tokens ahead only while that serves faster. It
measures this itself, tries the other way for one window of 32 steps in 16, and remembers it from one prompt to the next. So a prompt can be 27 % faster in round 2 than in
round 1 with the same text (prose12, GCC, 2026-12-28), and it is so in every start. The limit is GCC's own spread: each of its starts against the others.
Without --cc the image's own SFPI 7.67.0 builds the kernels. With it, checks/cc puts its switch in the place of the image's sfpi folder. The rules file says
which kernels it builds; G2 goes: readers and writers, unpack and pack, math, all.
`compare` fails if text, reasoning, a tool call, the token counts or a log probability differ, also between repetitions of one side: if GCC does not repeat
itself, there is nothing to compare with.
What a pass proves: these kernels give GCC's answers on these prompts, one request at a time. What it does not prove: other settings and prompts.
"""
import argparse, json, os, re, shlex, shutil, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../..')
WORK = os.path.abspath(f'{ROOT}/../..')
sys.path.insert(0, f'{ROOT}/checks/v8')
import answers
sys.path[:0] = [f'{ROOT}/checks/hw', f'{ROOT}/tools/trace']
import compiler, evidence
LAUNCHER = os.path.expanduser('~/Pictures/pies/inkling')
HF = os.environ.get('HF_HOME', os.path.expanduser('~/.cache/huggingface'))


def launcher():
    """(image, environment, command) from the user's script: its `docker run` is printed by bash instead of run."""
    text = open(LAUNCHER).read()
    a, b = text.index('    docker run -d'), text.index('>/dev/null\n', text.index('    docker run -d'))
    head = text[:text.index('die()')].replace('HERE=', 'IGNORED=')
    show = head + 'docker() { printf "%s\\0" "$@"; }\n' + text[a:b] + '\n'
    words = subprocess.run(['bash', '-c', show], capture_output=True, text=True, check=True).stdout.split('\0')[:-1]
    image = next(w for w in words if w.startswith('tt-model/'))
    before, command = words[:words.index(image)], words[words.index(image) + 1:]
    env = dict(before[i + 1].split('=', 1) for i, w in enumerate(before) if w == '-e')
    return image, env, command


def serve(a, extra):
    image, env, command = launcher()
    d = f'{WORK}/out/HW/v7/{a.name}'
    if os.path.exists(d) and not a.keep_cache:
        sys.exit(f'{d} exists. Each run starts with an empty cache: use another name, or --keep-cache')
    os.makedirs(f'{d}/cache/tensors', exist_ok=True)
    os.makedirs(f'{d}/shm', exist_ok=True)
    env.update(TT_METAL_CACHE=f'{d}/cache', INK_TENSOR_CACHE=f'{d}/cache/tensors')
    mounts = ['-v', f'{HF}:/hf:ro']
    if a.cc:
        inside = '/opt/tt-metal/runtime/sfpi'
        if not os.path.exists(f'{d}/sfpi'):
            subprocess.run([f'{ROOT}/dev.sh', 'HW', 'checks/cc/setup', f'{d}/sfpi', '/ref/models/inkling/runtime/sfpi', a.cc, a.rules, '/ref/models/inkling'], cwd=ROOT, check=True)
        llvm = os.path.dirname(os.path.dirname(os.path.realpath(a.cc)))
        mounts += ['-v', f'{d}/sfpi:{inside}:ro', '-v', f'{llvm}:{llvm}:ro']
        judged = not a.unjudged
        if not judged:
            print('No gate has judged these kernels. The comparison of the answers is the test (the integrator, 2026-12-28)')
        if judged and (not os.path.exists(f'{llvm}/allowed') or not os.path.exists(f'{llvm}/bin/judges')):      # the server builds its kernels and starts them at once, so the compiler itself has to know which may run
            sys.exit(f'{a.cc} links any program. Make one with checks/hw/only_judged.sh, as checks/hw/release.sh does')
        if judged:
            real = os.path.dirname(os.path.dirname(open(f'{llvm}/bin/judges').read().strip()))
            mounts += ['-v', f'{real}:{real}:ro']
        env['CC_LOG'] = f'{d}/cc.log'
    with open(f'{d}/server.json', 'w') as f:
        json.dump({'model': command[command.index('--served-model-name') + 1], 'port': int(command[command.index('--port') + 1]), 'stop': 150, 'term': True,
                   'env': env, 'command': command}, f, indent=1)
    out = f'{d}-{a.what}-{time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())}.jsonl'
    # The launcher allows 25 minutes for a first start. vLLM's processes share memory through /dev/shm, which the launcher gives with --ipc host.
    job = [f'{ROOT}/checks/hw/card', 'run', '--name', 'v7', '--kind', f'v7-{a.what}' + ('-warm' if a.keep_cache else ''), '--check', f'v7_{a.what}', '--first', '1800',
           *(['--own'] if a.what == 'speed' else []), '--image', image, *mounts, '-v', '/dev/shm:/dev/shm', '--', 'python3', '-B', f'{ROOT}/checks/v8/job.py',
           '--config', f'{d}/server.json', '--out', out, '--rounds', str(a.rounds), *extra, *(['--only', a.only] if a.only else [])]
    r = subprocess.run(job, cwd=ROOT)
    who = {}
    for top, _, files in os.walk(f'{d}/cache'):
        for f in files:
            if f.endswith('.elf'):
                c = subprocess.run(['readelf', '-p', '.comment', f'{top}/{f}'], capture_output=True, text=True).stdout
                k = ', '.join(sorted(set(re.findall(r'GCC: \([^)]*\) [\d.]+|clang version [^\n]*', c)))) or 'no name'
                who[k] = who.get(k, 0) + 1
    print(f'compilers of the files in the cache: {who}\n{out}')
    return r.returncode


def compare(a):
    if a.cc:
        compiler.adopt(a.cc)
        evidence.start('v7', target='card')
    one, two = answers.load([a.a]), answers.load(a.b)
    n, fail = answers.same(one, two)
    counts = answers.counts(one, two)
    print(f'{counts["answers_equal"]} of {counts["answers"]} answers equal GCC\'s, {counts["answers_of_gcc_equal"]} of {counts["answers_of_gcc"]} of its own are the same each time')
    print(answers.probabilities(one, two))
    for f in fail[:20]:
        print('FAIL', f)
    if a.cc:      # the run that a release is scored by. Without it this is a look at two files, and leaves no record
        evidence.write('v7', target='card', counts=counts, failures=fail, compilers={'test': (a.cc, None)}, notes='Compared: ' + ', '.join(map(os.path.basename, [a.a, *a.b])) + '. The runs on the card have records of their own')
    print(f'V7 {"FAIL: " + str(len(fail)) + " differences" if fail else "PASS"}, {n} prompts')
    return bool(fail)


def faster(a):
    one, two, also, bad = answers.load(a.gcc), answers.load(a.other), answers.load(a.also), False
    for users in sorted({x['users'] for x in one}):
        for name, key, better in (('tokens per second of one user', 'rate', 1), ('seconds to the first token', 'first', -1)):
            text, fail = answers.paired([x for x in one if x['users'] == users], [x for x in two if x['users'] == users], lambda x: x[key], better, [x for x in also if x['users'] == users])
            print(f'{users:2} users, {name}: {text}')
            for f in fail:
                print('FAIL', f)
            bad |= bool(fail)
    print(f'V7 speed {"FAIL" if bad else "PASS"}')
    return bad


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
sub = ap.add_subparsers(dest='what', required=True)
for x in ('serve', 'speed'):
    s = sub.add_parser(x)
    s.add_argument('name'); s.add_argument('--cc'); s.add_argument('--rules', default='test'); s.add_argument('--rounds', type=int, default=1)
    s.add_argument('--only'); s.add_argument('--keep-cache', action='store_true')
    s.add_argument('--unjudged', action='store_true', help="start LLVM's kernels although the gate has not judged them. Only for a run that the integrator has decided on")
s = sub.add_parser('compare'); s.add_argument('a'); s.add_argument('b', nargs='+'); s.add_argument('--cc')
s = sub.add_parser('faster'); s.add_argument('--gcc', nargs='+', required=True); s.add_argument('--other', nargs='+', required=True); s.add_argument('--also', nargs='+', default=[])
a = ap.parse_args()
sys.exit({'serve': lambda: serve(a, []), 'speed': lambda: serve(a, ['--speed', '1,16']), 'compare': lambda: compare(a), 'faster': lambda: faster(a)}[a.what]())
