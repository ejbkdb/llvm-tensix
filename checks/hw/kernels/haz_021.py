#!/usr/bin/env python3
"""HAZ-021 in Tenstorrent's own kernels: is the wait missing in the compiled code, and is any result wrong?

  haz_021.py [--rounds 200]      checks/hw/card run --name kernels --check hazards_kernels --ids HAZ-021 -- checks/hw/kernels/haz_021.py

Builds and runs ttnn.reciprocal, maximum and minimum with GCC twice: with the installed headers unchanged, and with one SFPNOP after
each `SFPCONFIG(.., 8, 1)` in ckernel_sfpu_recip.h and ckernel_sfpu_binary_max_min.h, in a copy. Prints from the compiled code what
stands between the change of Misc and the first SFPLOADMACRO. Compares the results bit for bit between the two and with torch.
What a pass proves: on this card, with these inputs, the wait changes no result. The printed code shows the reason.
What it does not prove: that every other caller of these headers has the same instructions between.
"""
import argparse, glob, os, re, shutil, subprocess, sys, tempfile
import torch
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, f'{HERE}/../../lib')
import cardstate
WHEEL, SFPI = '/opt/venv/lib/python3.10/site-packages/ttnn', '/opt/tenstorrent/sfpi'
DIR = 'tt_metal/hw/ckernels/blackhole/metal/llk_api/llk_sfpu'
HEADERS = 'ckernel_sfpu_recip.h', 'ckernel_sfpu_binary_max_min.h'
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--rounds', type=int, default=200)
a = ap.parse_args()
cardstate.refuse_if_held()
W, fail = tempfile.mkdtemp(prefix='haz021-', dir='/tmp'), []
print(subprocess.run([f'{SFPI}/compiler/bin/riscv-tt-elf-g++', '--version'], capture_output=True, text=True).stdout.splitlines()[0])


def tree(side):
    """A tt-metal root of links. For `wait`, the folders down to the two headers are real and the headers are changed copies."""
    at, src = f'{W}/{side}', WHEEL
    os.makedirs(at)
    for part in DIR.split('/') if side == 'wait' else []:
        for f in os.listdir(src):
            if f != part:
                os.symlink(f'{src}/{f}', f'{at}/{f}')
        at, src = f'{at}/{part}', f'{src}/{part}'
        os.mkdir(at)
    for f in os.listdir(src):
        if side == 'wait' and f in HEADERS:
            text, n = re.subn(r'(TTI_SFPCONFIG\(0x[0-9a-f]+, 8, 1\);)', r'\1 TTI_SFPNOP;', open(f'{src}/{f}').read())
            print(f'{side}: {n} waits added to {f}')
            open(f'{at}/{f}', 'w').write(text)
        else:
            os.symlink(f'{src}/{f}', f'{at}/{f}')


def between(side):
    """Every distinct stretch of compiled code from a change of Misc to the next SFPLOADMACRO in the same section of code."""
    seen = {}
    for elf in sorted(glob.glob(f'{W}/{side}/out/cache/**/trisc1/*.elf', recursive=True)):
        if elf.endswith('.xip.elf') or '/kernels/' not in elf:
            continue
        name = elf.split('/kernels/')[1].split('/')[0]
        code = [l.split('\t')[-2:] for l in subprocess.run([f'{SFPI}/compiler/bin/riscv-tt-elf-objdump', '-d', elf], capture_output=True, text=True).stdout.splitlines() if l.count('\t') >= 2]
        code = [' '.join(x).strip() for x in code]
        for i, l in enumerate(code):
            if re.match(r'sfpconfig\s+(L?8|\w+),.*', l) and re.search(r'\b8,|,8\b', l):
                j = next((j for j in range(i + 1, len(code)) if 'sfploadmacro' in code[j]), None)
                if j:
                    seen.setdefault('\n      '.join(code[i:j + 1][:40]) + (f'\n      ... {j - i - 40} more' if j - i > 40 else ''), []).append(name)
    print(f'{side}: compiled code from SFPCONFIG of Misc to the next SFPLOADMACRO in address order')
    for text, names in seen.items():
        print(f'  {sorted(set(names))}\n      {text}')
    if not seen:
        fail.append(f'{side}: no kernel changes Misc and then uses SFPLOADMACRO')


res = {}
for side in ('as_is', 'wait'):
    tree(side)
    out = f'{W}/{side}/out'
    os.mkdir(out)
    env = dict(os.environ, TT_METAL_HOME=f'{W}/{side}', TT_METAL_RUNTIME_ROOT=f'{W}/{side}', TT_METAL_CACHE=f'{out}/cache', HOME=out, TT_METAL_LOGS_PATH=out)
    for k in ('TT_METAL_SIMULATOR', 'TT_METAL_DISABLE_SFPLOADMACRO', 'TT_METAL_SLOW_DISPATCH_MODE'):
        env.pop(k, None)
    p = subprocess.run([sys.executable, f'{HERE}/haz_021_job.py', out, str(a.rounds)], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace')
    if p.returncode or not os.path.exists(f'{out}/result.pt'):
        print(p.stdout[-4000:])
        fail.append(f'{side}: the operations ended with {p.returncode}')
        continue
    between(side)
    res[side] = torch.load(f'{out}/result.pt')
bits = lambda t: t.view(torch.int16 if t.dtype == torch.bfloat16 else torch.int32)
if len(res) == 2:
    (x, y), (m, n) = res['as_is']['inputs']['f'], res['as_is']['inputs']['i']
    bf = lambda t: t.to(torch.bfloat16)
    want = {'maximum_float32': torch.maximum(x, y), 'minimum_float32': torch.minimum(x, y), 'maximum_int32': torch.maximum(m, n)}
    for name, t in res['as_is']['first'].items():
        w = res['wait']['first'][name]
        other = int((bits(t) != bits(w)).sum())
        d = [res[s]['differ'][name] for s in res]
        if name.startswith('reciprocal'):
            e = 1 / (x if t.dtype == torch.float32 else bf(x).float())
            text = f'largest relative error {float(((t.float() - e) / e).abs().max()):.3g}'
        elif name in want:
            bad = int((bits(t) != bits(want[name])).sum())
            text = f'{bad} words differ from torch'
            if bad:
                fail.append(f'{name}: {text}')
        else:
            text = 'not compared with torch'
        print(f'{name:22} {res["as_is"]["cores"]} cores, {a.rounds} rounds: {other} of {t.numel()} words differ from the kernel with the wait; rounds that differ from the first: {d[0]} as it is, {d[1]} with the wait; {text}')
        if other or any(d):
            fail.append(f'{name}: {other} words differ with the wait, rounds that differ {d}')
for x in fail:
    print('FAIL', x)
print(f'=== HAZ-021 in the kernels: {"FAIL" if fail else "PASS"}')
shutil.rmtree(W, ignore_errors=True)
sys.exit(bool(fail))
