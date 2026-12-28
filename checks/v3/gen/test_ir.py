#!/usr/bin/env python3
"""Proves that the generator's LLVM IR means what the generator says, without a Tensix compiler.

  test_ir.py [--count 300] [--seed 1]

The container's own clang (version in the output) compiles the IR for the host at -O2, with the intrinsics replaced by the functions in
host.c. The result is compared with lang.py, which for this uses the host's float arithmetic instead of the chip's.
Lanes whose bits LLVM IR leaves open (lang.Run.open) are not compared; the output says how many were compared.
"""
import argparse, ctypes, itertools, os, re, subprocess, sys, tempfile
from concurrent.futures import ProcessPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen, ir, lang

lang.s.mad = lambda a, b, c: bits(f(a) * f(b) + f(c))  # for the lookups, whose tables lang.py works out itself

CLANG = os.environ.get('HOST_CLANG', 'clang')


def f(x):
    return x.view(np.float32)


def bits(x):
    return x.astype(np.float32).view(np.uint32)


HOST = {'fadd': lambda a, b: bits(f(a) + f(b)), 'fsub': lambda a, b: bits(f(a) - f(b)), 'fmul': lambda a, b: bits(f(a) * f(b)),
        'i2fir': lambda a: bits(a.view(np.int32)), 'flush': lambda x: x}


def shim(line):
    """`declare T @name(A, B)` as a definition that calls c_name with vectors by pointer."""
    ret, name, args = re.match(r'declare (.+?) @(\S+?)\((.*)\)', line).groups()
    args = re.findall(r'<32 x i32>|\w+', args)
    body, call = [], []
    for i, a in enumerate(args):
        if a == ir.VECTOR:
            body += [f'  %p{i} = alloca {a}, align 128', f'  store {a} %a{i}, ptr %p{i}, align 128']
        call.append(f'ptr %p{i}' if a == ir.VECTOR else f'{a} %a{i}')
    target = '@c_' + name[len(ir.NAME):].replace('.', '_')
    if ret not in ('void', 'i32'):
        body += [f'  %r = alloca {ret}, align 128', f'  call void {target}({", ".join(["ptr %r", *call])})', f'  %v = load {ret}, ptr %r, align 128',
                 f'  ret {ret} %v']
        types = ['ptr'] + ['ptr' if a == ir.VECTOR else a for a in args]
    else:
        body += [f'  {"" if ret == "void" else "%v = "}call {ret} {target}({", ".join(call)})', '  ret void' if ret == 'void' else f'  ret {ret} %v']
        types = ['ptr' if a == ir.VECTOR else a for a in args]
    return [f'declare {"void" if ret not in ("void", "i32") else ret} {target}({", ".join(types)})',
            f'define {ret} @{name}({", ".join(f"{a} %a{i}" for i, a in enumerate(args))}) {{', *body, '}']


def one(name):
    body, x, _ = gen.make(name)
    x = gen.inputs(np.random.default_rng(int(name[-8:], 16)), ['whole', 'int'] if name.startswith('ir') else ['int', 'int', 'edgei', 'any'])
    text = ir.module(body, name, name.split('_')[0]).replace(' contract', '')  # the host must not fuse either
    prefix = ir.NAME
    out = []
    for l in text.splitlines():
        out += shim(l) if l.startswith('declare') and prefix in l else [l]
    # A store to the instruction buffer would only be a store here. ttinsn is an intrinsic, and has its function in host.c.
    text = re.sub(r'store volatile i32 (\S+), ptr @__instrn_buffer', r'call void @c_pushed(i32 \1)', '\n'.join(out)).replace('@__instrn_buffer = external', 'declare void @c_pushed(i32)\n@__instrn_buffer = internal').replace('global [0 x i32]', 'global [0 x i32] zeroinitializer').replace('@' + prefix, '@host.')
    with tempfile.TemporaryDirectory() as t:
        open(f'{t}/p.ll', 'w').write(text)
        r = subprocess.run([CLANG, '-O2', '-shared', '-fPIC', '-w', '-ffp-contract=off', '-o', f'{t}/p.so', f'{t}/p.ll', f'{HERE}/host.c'],
                           capture_output=True, text=True)
        if r.returncode:
            return name, 'does not compile: ' + r.stderr[:600]
        so = ctypes.CDLL(f'{t}/p.so')
        dst = (ctypes.c_uint32 * 2048).in_dll(so, 'dst')
        want = lang.Run(np.asarray(x, np.uint32), HOST, ir=True)
        dst[:] = [int(w) for w in want.dst.reshape(-1)]
        so.c_begin()
        so.program()
        if not so.c_end():
            return name, 'ends with lanes off or a mask on the stack'
        before = want.dst.copy()
        want.types = lang.types_of(body)
        with np.errstate(all='ignore'):
            want.body(body)
        got = np.array(dst[:], np.uint32).reshape(64, 32)
        wrote = (want.dst != before).any(1)
        d = np.argwhere((got != want.dst) & want.ok)
        return name, f'{len(d)} lanes differ, first dst_reg[{d[0][0]}] lane {d[0][1]}: {got[tuple(d[0])]:08x}, not {want.dst[tuple(d[0])]:08x}' \
            if len(d) else '', int(want.ok[wrote].sum()), int(want.ok[wrote].size)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--count', type=int, default=300)
    ap.add_argument('--seed', type=int, default=1)
    a = ap.parse_args()
    bad = 0
    with ProcessPoolExecutor(int(os.environ.get('JOBS', 32))) as pool:
        for profile in ir.STYLES:
            res = list(pool.map(one, gen.names(profile, a.count, a.seed, (1, 8), 6)))
            wrong = [r for r in res if r[1]]
            bad += len(wrong)
            for r in wrong[:5]:
                print('FAIL', *r[:2])
            print(f'{profile}: {len(res) - len(wrong)} of {len(res)} programs in LLVM IR mean what the generator says; '
                  f'{sum(r[2] for r in res if len(r) > 2)} of {sum(r[3] for r in res if len(r) > 2)} stored lanes compared')
    print(subprocess.run([CLANG, '--version'], capture_output=True, text=True).stdout.splitlines()[0])
    print(f'LLVM IR of the generator {"FAIL" if bad else "PASS"}, seed {a.seed}')
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
