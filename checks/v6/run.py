#!/usr/bin/env python3
"""V6: recursive_tbd k22-r16 on the card gives the same output with GCC's kernels and with those of the compiler under test.

  run.py --tbd <recursive_tbd/tt folder> [--cc <compiler>] [--procs brisc,ncrisc,trisc0,trisc1,trisc2]
         [--kernels '*'] [--mode resident,stream] [--frames 2400] [--runs 3]

8192 x 8140 on 110 cores, the settings of the user's run_tbd.sh. Each run is a new process with an empty kernel cache, GCC and the
compiler under test in turn. Compared bit for bit with GCC's first run of the same mode: each frame's top 100 (values and cells) and the
final filter state. Every kernel must name the compiler its processor calls for. --kernels 'k22*' leaves tt-metal's
own dispatch kernels to GCC. If a run differs, $OUT/v6-differs/<UTC time>-<run> gets its programs, results and log beside those of GCC's first run,
and the first frame that differs is named. The free memory and the load of the host are printed before each launch. Speed is judged in resident mode only, by the
cycles on the device and the rule in speed.py: from 3 runs on, and only if GCC's own runs lie within 2 %. Otherwise it is "not judged", which is no pass. Frames a second are a note. Without --cc both sides are GCC, which shows
whether the program repeats itself, and how much its speed varies.
Only for the card, inside a container that checks/hw/card started.
"""
import argparse, collections, fnmatch, glob, hashlib, os, re, shutil, statistics, subprocess, sys, tempfile, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, f'{HERE}/../lib', f'{HERE}/../../tools/trace']
import binaries, cardstate, evidence
import speed as speed_rule

WHEEL = '/opt/venv/lib/python3.10/site-packages/ttnn'
SFPI = '/opt/tenstorrent/sfpi'
PROCS = ['brisc', 'ncrisc', 'trisc0', 'trisc1', 'trisc2']
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--tbd', required=True)
ap.add_argument('--cc', default=f'{SFPI}/compiler/bin/riscv-tt-elf-g++')
ap.add_argument('--procs', default=','.join(PROCS))
ap.add_argument('--kernels', default='*')
ap.add_argument('--mode', default='resident,stream')
ap.add_argument('--frames', type=int, default=2400)
ap.add_argument('--runs', type=int, default=3)
a = ap.parse_args()
cardstate.refuse_if_held()
procs = a.procs.split(',')
if set(procs) - set(PROCS) or set(a.mode.split(',')) - {'resident', 'stream'} or a.frames % 4:
    sys.exit('V6: unknown processor or mode, or a number of frames that is not a multiple of 4')
clang = 'clang' in subprocess.run([a.cc, '--version'], capture_output=True, text=True).stdout
W = tempfile.mkdtemp(prefix='v6-', dir='/tmp')
evidence.start('v6', target='card')
loads = []                       # the host at the start and the end of each run
fail, speed, clocks = [], collections.defaultdict(list), collections.defaultdict(list)
t0 = time.time()


def tree(side):
    """A tt-metal root whose compiler is our wrapper."""
    root, rules = f'{W}/{side}', f'{W}/rules'
    os.makedirs(f'{root}/runtime')
    for f in os.listdir(WHEEL):
        if f != 'runtime':
            os.symlink(f'{WHEEL}/{f}', f'{root}/{f}')
    os.symlink(f'{WHEEL}/runtime/hw', f'{root}/runtime/hw')
    with open(rules, 'w') as f:
        f.write('@firmware * ref\n@query * ref\n@pch * both\n' + ''.join(f'{a.kernels} {p} test\n' for p in procs) + '* * ref\n')
    test = side == 'test'
    subprocess.run([f'{HERE}/../cc/setup', f'{root}/runtime/sfpi', SFPI, a.cc, rules if test else 'ref'] + ([WHEEL] if test else []),
                   check=True)


def host():
    with open('/proc/meminfo') as m, open('/proc/loadavg') as l:
        free = int(re.search(r'^MemAvailable:\s+(\d+)', m.read(), re.M)[1]) // 1048576
        return f'{free} GB of memory free, load {" ".join(l.read().split()[:3])}'


def keep(name, *folders):
    """The files of a run that differs, and those of GCC's first run."""
    to = f'{os.environ.get("OUT", W)}/v6-differs/{time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())}-{name.replace(" ", "-")}'
    for d in folders:
        shutil.copytree(d, f'{to}/{os.path.basename(d)}', ignore=shutil.ignore_patterns('*.o', '*.gch', '*.d'), dirs_exist_ok=True)
    print(f'kept in {to}', flush=True)


def run(side, mode, n):
    """One launch. Returns (top 100 of each frame, SHA-256 of the state) or None. Its folder stays until it is compared."""
    d, name = f'{W}/{side}-{mode}-{n}', f'{side} {mode} {n}'
    os.makedirs(d)
    env = {k: v for k, v in os.environ.items() if not re.match(r'(TT_METAL_|BV_)', k)}
    env.update(BV_K22='w', BV_K22_BASE='k23', BV_K22_K='4', BV_K22_WST='5', BV_K22_DPACK='1', BV_SIZE='z4', BV_PASSES='1',
               BV_K20_FRAMES=str(a.frames), TT_METAL_HOME=f'{W}/{side}', TT_METAL_RUNTIME_ROOT=f'{W}/{side}', TT_METAL_CACHE=f'{d}/cache',
               TT_METAL_LOGS_PATH=d, HOME=d, PYTHONUNBUFFERED='1')
    if mode == 'stream':
        env['BV_STREAM'] = '1'
    before = host()
    print(f'--- {name}, {time.strftime("%H:%M:%SZ", time.gmtime())}, {before}', flush=True)
    p = subprocess.Popen(['python3', f'{HERE}/job.py', a.tbd, d], cwd=d, env=env, text=True, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, errors='replace')
    log = []
    for line in p.stdout:
        log.append(line.rstrip())
        if re.match(r'(===|\[k22w?\]|\[k12\]|end)', line):
            print(line, end='', flush=True)
    code = p.wait()
    with open(f'{d}/log', 'w') as f:
        f.write('\n'.join(log))
    if code or log[-1:] != ['end'] and 'end' not in log:
        print('\n'.join(log[-40:]))
        fail.append(f'{name}: ended with {p.returncode}: ' + ' | '.join([l for l in log if 'rror' in l or 'TT_' in l][:3] or log[-3:])[:600])
        return None
    for q in PROCS:
        fs = [f for f in glob.glob(f'{d}/cache/*/kernels/*/*/{q}/*.elf') if not f.endswith('.xip.elf')]
        for want in ('gcc', 'clang'):                  # every program that the run can load, tt-metal's dispatch kernels too
            under_test = lambda f: clang and side == 'test' and q in procs and fnmatch.fnmatch(f.split('/kernels/')[1].split('/')[0], a.kernels)
            mine = [f for f in fs if bool(under_test(f)) == (want == 'clang')]
            seen, bad = binaries.check(want, mine)
            built[side].update(seen)
            fail.extend(f'{name}: {f.split("/kernels/")[1]} should be built by {want}: {w}' for f, w in bad)
        if not any('/kernels/k22' in f for f in fs):
            fail.append(f'{name}: no k22 kernel for {q} was built')
    line = next(l for l in log if re.match(r'\[k22w\] .* pass 0: .*ms/frame', l))
    speed[side, mode].append(float(re.search(r'\(([\d.]+) fps\)', line).group(1)))
    clocks[side, mode].append(float(re.search(r'Mcyc median ([\d.]+)', line).group(1)))
    if 'overlap min' in line and int(re.search(r'frames < 99: (\d+)', line).group(1)):
        fail.append(f'{name}: frames that miss the reference: {line}')
    top = np.load(f'{d}/top100.npy')
    with open(f'{d}/state.npy', 'rb') as f:
        state = hashlib.sha256(f.read()).hexdigest()
    loads.append(f'{name}: {before}, and after it {host()}')
    print(loads[-1])
    print(f'{name}: {speed[side, mode][-1]} fps, top 100 {hashlib.sha256(top.tobytes()).hexdigest()[:16]}, state {state[:16]}, '
          f'{time.time() - t0:.0f} s', flush=True)
    return top, state


built = collections.defaultdict(collections.Counter)
for s in ('ref', 'test'):
    tree(s)
for f in ('k22_run.py', 'k12_run.py', 'kernels/k22_wf_reader.cpp', 'kernels/k22_wf_writer.cpp', 'kernels/k22_compute_r16.cpp'):
    with open(f'{a.tbd}/{f}', 'rb') as x:
        print(f'source {f} {hashlib.sha256(x.read()).hexdigest()[:16]}')
done, same = collections.Counter(), collections.Counter()        # by side: GCC's repeats say nothing about the compiler under test
for mode in a.mode.split(','):
    first = None
    for n in range(1, a.runs + 1):
        for side in ('ref', 'test'):
            r, d, ref = run(side, mode, n), f'{W}/{side}-{mode}-{n}', f'{W}/ref-{mode}-1'
            if r is None:
                keep(f'{side} {mode} {n}', *{d, ref} if os.path.exists(ref) else [d])
                continue
            done[side] += 1
            if first is None:
                if side != 'ref':
                    fail.append(f'{mode}: GCC has no first run to compare with')
                    continue
                first = r
            bad = np.flatnonzero((r[0] != first[0]).any(axis=(1, 2)))
            if len(bad):
                fail.append(f'{side} {mode} {n}: {len(bad)} of {a.frames} frames differ from GCC run 1, first frame {bad[0]}')
            if r[1] != first[1]:
                fail.append(f'{side} {mode} {n}: the final state differs from GCC run 1')
            ok = not len(bad) and r[1] == first[1]
            same[side] += ok
            if not ok:
                keep(f'{side} {mode} {n}', d, ref)
            if d != ref:
                shutil.rmtree(d, ignore_errors=True)
    shutil.rmtree(f'{W}/ref-{mode}-1', ignore_errors=True)
for (side, mode), v in sorted(speed.items(), key=lambda x: x[0][::-1]):
    print(f'V6 {mode} {side}: fps {v}, median {statistics.median(v)}, spread {max(v) - min(v):.1f}; device Mcyc per frame {clocks[side, mode]}')
slow, judged = [], 0             # apart from `fail`: an equal result that comes too late is another matter than a wrong one
if clang:
    for mode in a.mode.split(','):
        word, why = speed_rule.judge(clocks['ref', mode], clocks['test', mode]) if mode == 'resident' else ('not judged', 'only the resident mode is')
        print(f'speed in {mode} mode: {word}: {why}')
        judged += word != 'not judged'
        slow += [f'{mode}: {why}'] * (word == 'FAIL')
for s, n in built.items():
    print(f'V6 {s}: kernels built by ' + ', '.join(f'{k}: {v}' for k, v in n.items()))
for x in fail[:12] + slow:
    print('FAIL', x)
print(f'V6 speed {"FAIL" if slow else "PASS" if judged else "not judged"}')
print(f'V6 results {"FAIL" if fail or not done["test"] else "PASS"}')
print(f'V6 {"FAIL" if fail or slow or not done["test"] else "PASS" if judged else "PASS for the results, speed not judged"}: ' + (f'{same["test"]} of {done["test"]} runs of the compiler under test and {same["ref"]} of {done["ref"]} of GCC equal '
      'GCC run 1 in every frame and in the final state, ') + f'{a.frames} frames, '
      f'{time.time() - t0:.0f} s')
counts = {'runs_test': done['test'], 'runs_test_equal': same['test'], 'runs_ref': done['ref'], 'runs_ref_equal': same['ref'], 'frames_each': a.frames, 'modes_with_speed_judged': judged, 'modes_too_slow': len(slow)}
for (side, mode), v in clocks.items():
    counts[f'kilocycles_per_frame_median_{mode}_{side}'] = round(1000 * statistics.median(v))
evidence.write('v6', target='card', counts=counts, failures=fail + slow, notes='command: ' + ' '.join(sys.argv) + '. The host: ' + '; '.join(loads),
               compilers={'reference': (f'{SFPI}/compiler/bin/riscv-tt-elf-g++', built['ref']), **({'test': (a.cc, built['test'])} if clang else {})})
shutil.rmtree(W, ignore_errors=True)
sys.exit(bool(fail or slow) or not done['test'])
