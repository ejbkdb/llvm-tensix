"""Runs check V3 on a folder of programs and gives back every result word, also of programs that agree. For checks under checks/hw."""
import os, re, shutil, subprocess, sys
import numpy as np
ROOT = os.path.abspath(f'{os.path.dirname(os.path.abspath(__file__))}/../..')
v, l = np.divmod(np.arange(1024), 32)
PLACE = (4 * (v // 2) + l // 8) * 16 + 2 * (l % 8) + v % 2  # V3's order of lanes in a tile


def mirror(folder, changes, runner={}):
    """A second checks/v3 made of links, with a changed copy of its driver. Returns its run.py. changes: {text: its replacement}, each found once.
    runner: the same for run.py itself."""
    v3 = f'{folder}/checks/v3'
    os.makedirs(f'{v3}/driver')
    for f in os.listdir(f'{ROOT}/checks'):
        if f != 'v3':
            os.symlink(f'{ROOT}/checks/{f}', f'{folder}/checks/{f}')
    os.symlink(f'{ROOT}/tools', f'{folder}/tools')
    for f in os.listdir(f'{ROOT}/checks/v3'):
        if f != 'driver' and not (runner and f == 'run.py'):
            os.symlink(f'{ROOT}/checks/v3/{f}', f'{v3}/{f}')
    for f in os.listdir(f'{ROOT}/checks/v3/driver'):
        shutil.copy(f'{ROOT}/checks/v3/driver/{f}', f'{v3}/driver')
    for name, wanted in (('driver/driver.cpp', changes), ('run.py', runner)):
        if not wanted:
            continue
        with open(f'{ROOT}/checks/v3/{name}') as f:
            t = f.read()
        for a, b in wanted.items():
            if t.count(a) != 1:
                sys.exit(f"V3's {name} changed: {t.count(a)} times {a!r}")
            t = t.replace(a, b)
        with open(f'{v3}/{name}', 'w') as f:
            f.write(t)
        shutil.copymode(f'{ROOT}/checks/v3/{name}', f'{v3}/{name}')
    return f'{v3}/run.py'


def run(folder, target, scratch, seed=1, args=(), v3=f'{ROOT}/checks/v3/run.py'):
    """{(program, side): (64 result vectors, 32 input vectors, object file)}, {(program, side): why there is none}. Side `ref` is GCC."""
    names = sorted(f[:-3] for f in os.listdir(folder) if f.endswith('.cc'))
    never = f'{scratch}/never.py'  # V3 keeps the results of programs that fail only, so it is asked for a word that no program writes
    with open(never, 'w') as f:
        f.write(f'import numpy as np\nEXPECT = {{n: lambda x: {{63: np.full(32, 0x0BADF00D, np.uint32)}} for n in {names!r}}}\n')
    r = subprocess.run([sys.executable, v3, folder, '--seed', str(seed), '--expect', never, *args] +
                       ['--card'] * (target == 'card'), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       env=dict(os.environ, EVIDENCE='off'))
    kept = re.search(r'of the failures are in (\S+)', r.stdout)
    if not kept:
        raise SystemExit(f'V3 kept nothing:\n{r.stdout[-3000:]}')
    got, missing = {}, {}
    for n in names:
        for side in ('ref', 'test'):
            p = f'{kept[1]}/{n}.{side}'
            if not os.path.exists(f'{p}.out'):
                missing[n, side] = next((x for x in open(f'{kept[1]}/failures.txt').read().splitlines() if x.startswith(f'{n}:')), 'no reason given')
                continue
            t = np.fromfile(f'{p}.out', '<u4').reshape(3, 1024)
            o = shutil.copy(f'{p}.raw.o', f'{scratch}/{target}.{n}.{side}.o')
            got[n, side] = np.concatenate([t[0][PLACE], t[1][PLACE]]).reshape(64, 32), np.fromfile(f'{kept[1]}/{n}.in', '<u4').reshape(32, 32), o
    shutil.rmtree(kept[1])
    return got, missing
