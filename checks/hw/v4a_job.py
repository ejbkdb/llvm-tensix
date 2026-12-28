#!/usr/bin/env python3
"""Runs checks/v4/llk.py unchanged and keeps its result lines, which it deletes with its work folder when all is well.

  v4a_job.py <folder for the .jsonl files> [--parts unpack,math,pack] <arguments of llk.py>       in the job's container, started by checks/hw/v4a.py

--parts: only these parts of each test come from the compiler of --cc, and GCC builds the others and the starter. llk.py by itself wants one compiler for
everything. With --parts each binary has to name the compiler that its part calls for, as checks/v4/metal.py does it, and at least one must be the tested one.

The card's own baseline (v4a.py baseline) needs the outcome of each test. The exit code is that of llk.py.
"""
import glob, os, runpy, shutil, sys
ROOT = os.path.abspath(f'{os.path.dirname(os.path.abspath(__file__))}/../..')
keep, delete = os.path.abspath(sys.argv[1]), shutil.rmtree
os.makedirs(keep, exist_ok=True)


def save(folder):
    for f in glob.glob(f'{folder}/*.jsonl') + glob.glob(f'{folder}/*.log') + glob.glob(f'{folder}/failures.txt'):
        shutil.copy(f, f'{keep}/{os.path.basename(f)}')


def rmtree(path, *args, **kw):
    if os.path.basename(str(path)).startswith('v4-llk-'):
        save(path)
    return delete(path, *args, **kw)


shutil.rmtree = rmtree
rest = sys.argv[2:]
if '--parts' in rest:
    i = rest.index('--parts')
    parts, rest = rest[i + 1].split(','), rest[:i] + rest[i + 2:]
    if not parts or set(parts) - {'unpack', 'math', 'pack'}:
        sys.exit(f'no such part: {parts}')
    PROC = {'unpack': 'trisc0', 'math': 'trisc1', 'pack': 'trisc2'}
    rules = f'{keep}/rules'
    with open(rules, 'w') as f:
        f.write('@firmware * ref\n@query * ref\n@pch * both\n' + ''.join(f'* {PROC[p]} test\n' for p in parts) + '* * ref\n')
    rest += ['--rules', rules]
    sys.path.insert(0, f'{ROOT}/checks/lib')
    import binaries

    def check(want, paths):
        seen, bad, tested = {}, [], 0
        for f in binaries.elfs(paths):
            who, what = binaries.built_by(f)
            seen[what] = seen.get(what, 0) + 1
            mine = os.path.basename(f)[:-4] in parts
            tested += mine
            if who != (want if mine else 'gcc'):
                bad.append((f, what))
        if seen and not tested:
            bad.append((','.join(parts), 'no binary of these parts was built'))
        return seen, bad

    binaries.check = check
sys.argv = [f'{ROOT}/checks/v4/llk.py'] + rest
sys.path[0] = f'{ROOT}/checks/v4'     # as if it had been started itself
job = {}
make = __import__('tempfile').mkdtemp


def mkdtemp(*args, **kw):
    d = make(*args, **kw)
    if os.path.basename(d).startswith('v4-llk-'):
        job['folder'] = d
    return d


__import__('tempfile').mkdtemp = mkdtemp
try:
    runpy.run_path(sys.argv[0], run_name='__main__')
finally:
    if os.path.isdir(job.get('folder', '')):    # still there: something failed
        save(job['folder'])
