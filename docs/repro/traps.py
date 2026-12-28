#!/usr/bin/env python3
"""Shows again each finding of docs/findings.md that needs only the two compilers and the files in the container.

  docs/repro/traps.py       run in the project's container. Prints one line per finding and writes an evidence file

It compiles small programs written for this purpose and looks at the output. It runs nothing on the simulator or the card. A
finding that no longer shows is a failure: the tool changed, and the finding and what was built on it need another look.
Needs SFPI 7.94.0 (GCC 15.1.0) and clang 23, both in the container image.
"""
import glob, json, os, re, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
sys.path.insert(0, f'{ROOT}/tools/trace')
import evidence

SFPI = '/opt/tenstorrent/sfpi'
BIN = f'{SFPI}/compiler/bin/riscv-tt-elf-'
GXX, CLANG = BIN + 'g++', 'clang++-23'
HELPERS = '/opt/venv/lib/python3.10/site-packages/ttnn/runtime/hw/lib/blackhole'
KERNELS = '/ref/kernels/inkling'
FLAGS = ['-mcpu=tt-bh-tensix', '-std=c++17', '-ffast-math', '-fno-finite-math-only', '-fsigned-zeros', '-fno-associative-math', f'-I{SFPI}/include']
HEAD = '#include <cstdint>\nnamespace ckernel { extern volatile uint32_t *instrn_buffer; }\n#include "sfpi.h"\nusing namespace sfpi;\n'
W = tempfile.mkdtemp(prefix='traps-')
objects = {'gcc': [], 'clang': []}


def sh(*cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, errors='replace')
    return r.returncode, r.stdout + r.stderr


def gcc(body, *flags):
    """Exit code and messages, and the vector instructions of the object, by name."""
    n = len(objects['gcc'])
    with open(f'{W}/{n}.cc', 'w') as f:
        f.write(HEAD + body)
    code, text = sh(GXX, *FLAGS, *(flags or ['-O2']), '-c', f'{W}/{n}.cc', '-o', f'{W}/{n}.o')
    if code:
        return code, text, []
    objects['gcc'].append(f'{W}/{n}.o')
    return code, text, re.findall(r'\b(SFP[A-Z0-9_]+)', sh(BIN + 'objdump', '-d', f'{W}/{n}.o')[1].upper())


def clang(source, name):
    with open(f'{W}/{name}.cc', 'w') as f:
        f.write(source)
    code, text = sh(CLANG, '--target=riscv32-unknown-elf', '-c', f'{W}/{name}.cc', '-o', f'{W}/{name}-clang.o')
    if not code:
        objects['clang'].append(f'{W}/{name}-clang.o')
    return code, text


def declared_builtins():
    code, text = clang('typedef unsigned __xtt_vector __attribute__((vector_size(128)));\n'
                       '__xtt_vector __builtin_rvtt_sfpabs(__xtt_vector, unsigned) __attribute__((nothrow));\n'
                       'void k(__xtt_vector *v) { *v = __builtin_rvtt_sfpabs(*v, 1); }\n', 'builtin')
    undefined = code == 0 and '__builtin_rvtt_sfpabs' in sh(BIN + 'nm', '-u', f'{W}/builtin-clang.o')[1]
    with open(f'{SFPI}/include/tensix_builtins.def') as f:
        declares = '__builtin_rvtt_sfpabs (' in f.read()
    return undefined and declares, 'clang makes an object that calls an undefined __builtin_rvtt_sfpabs, declared in SFPI\'s tensix_builtins.def'


def helper_objects():
    bad = []
    for n in ('substitutes', 'noc', 'tdma_xmov'):
        s = sh(BIN + 'readelf', '-SW', f'{HELPERS}/{n}.o')[1]
        code = [int(x, 16) for x in re.findall(r'PROGBITS\s+\w+ \w+ (\w+) \w+\s+AX', s)]
        if any(code) or 'gnu.lto_' not in s:
            bad.append(n)
    return not bad, 'substitutes.o, noc.o and tdma_xmov.o hold link-time data and 0 bytes of machine code' + (f', but not {bad}' if bad else '')


def combine_switch():
    body = 'void f() { vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2]; dst_reg[3] = a * b + c; }'
    plain, switch, disable = (gcc(body, '-O2', *x)[2] for x in ([], ['-mno-tt-tensix-optimize-combine'], ['-fdisable-tree-rvtt_combine']))
    return 'SFPMAD' in plain and 'SFPMAD' in switch and 'SFPMAD' not in disable and 'SFPMUL' in disable, \
        '-mno-tt-tensix-optimize-combine still gives SFPMAD; -fdisable-tree-rvtt_combine gives SFPMUL and SFPADD'


def unknown_attribute():
    code, text = clang('[[gnu::optimize("Os")]] int g(int x) { return x * 3; }\n', 'attribute')
    return code == 0 and "'gnu::optimize' ignored" in text, 'clang warns that gnu::optimize is ignored, and compiles'


def experiment():
    with open(f'{ROOT}/spike/results.json') as f:
        r = json.load(f)
    n = [sum((x['g'], x['c']) == k for x in r) for k in ((0, 0), (0, 1), (1, 0), (1, 1))]
    return n == [149, 2, 2, 143], f'of {len(r)} builds: both accept {n[0]}, only GCC {n[1]}, only clang {n[2]}, neither {n[3]}'


def loadmacro():
    users = set()
    for f in glob.glob(f'{KERNELS}/*/*/trisc?/*.elf'):
        k = f[len(KERNELS):].split('/')[1]
        if k not in users and 'sfploadmacro' in sh(BIN + 'objdump', '-d', f)[1].lower():
            users.add(k)
    want = {'attn_prefill_compute', 'eltwise_sfpu', 'glue_rows', 'glue_step', 'sdpa_flash_decode'}
    return users == want, f'Inkling kernels with SFPLOADMACRO: {", ".join(sorted(users)) or "none"}'


def crash(body, *flags):
    code, text, _ = gcc(body, *flags)
    m = re.search(r'internal compiler error: ([^\n]*)', text)
    return bool(m), f'GCC stops: internal compiler error: {m[1]}' if m else f'GCC did not crash (exit {code})'


def fence():
    return crash('void f() { vInt a = dst_reg[0], b = dst_reg[1], r = 0; v_if (a < 0 && (b < 0 || b == 5)) { r = 1; } v_endif; dst_reg[2] = r; }')


CHAIN = ('void f() { vInt a = dst_reg[0], r = 0; v_if (a == 0) { r = 1; } ' + ''.join(f'v_elseif (a == {i}) {{ r = {i + 1}; }} ' for i in range(1, 5))
         + 'v_endif; dst_reg[1] = r; }')


def chain():
    ok, what = crash(CHAIN, '-O2')
    return ok and gcc(CHAIN, '-O3')[0] == 0, what + '; with -O3 it builds'


def runtime_value():
    return crash('void f(int x) { vInt a = dst_reg[0], r = 0; v_if (a < 0) { r = x; } v_endif; dst_reg[1] = r; }')


def too_many_live():
    v = [f'v{i}' for i in range(9)]
    code, text, _ = gcc('void f() { vFloat ' + ', '.join(f'{x} = dst_reg[{i}]' for i, x in enumerate(v)) + '; '
                        + ' '.join(f'dst_reg[{i}] = {x};' for i, x in enumerate(reversed(v))) + ' }')
    return code != 0 and 'too few lregs to hold live values' in text, 'with 9 live vectors GCC says: too few lregs to hold live values'


def deleted_value():
    return crash('void f() { vInt a = dst_reg[0], r = 3; v_if (a < 5) { vInt t = a + 2; r = t; dst_reg[2] = t; } v_endif; dst_reg[1] = r; }')


def assembles(text):
    with open(f'{W}/one.s', 'w') as f:
        f.write(text + '\n')
    return sh(GXX, FLAGS[0], '-c', f'{W}/one.s', '-o', f'{W}/one.o')[0] == 0


def assembler_operands():
    return not assembles('sfpaddi L1,1,2') and assembles('sfpaddi L1,1,4'), 'the assembler refuses sfpaddi L1,1,2 and accepts sfpaddi L1,1,4'


def unused_shift():
    code, text, _ = gcc('void f() { vFloat a = dst_reg[0]; vFloat b = subvec_shflror1(a); b = a * a; dst_reg[1] = b; }')
    m = re.search(r'Error: ([^\n]*)', text)
    return code != 0 and 'only registers L0...L7' in text, f'an unused subvec_shflror1 does not assemble: {m[1] if m else "but it did"}'


def linker_crash():
    with open(f'{W}/call.s', 'w') as f:
        f.write('.globl f, p\nf: call p\nret\n.set p, 0x3c000\n')
    sh(BIN + 'as', f'{W}/call.s', '-o', f'{W}/call.o')
    sh(BIN + 'ld', '-r', f'{W}/call.o', '-o', f'{W}/global.o')
    sh(BIN + 'objcopy', '--keep-global-symbol', 'f', f'{W}/global.o', f'{W}/local.o')
    local, other = (sh(BIN + 'ld', '-e', 'f', f'{W}/{n}.o', '-o', f'{W}/{n}.elf')[0] for n in ('local', 'global'))
    return local < 0 and other == 0, f'ld ends with signal {-local} on a call to a local absolute symbol, and with {other} on a global one'


def jump_back():
    return crash('void f(int n) { vInt a = dst_reg[0]; again: v_if (a < 0) { dst_reg[1] = a; } v_else { if (n--) goto again; } v_endif; }', '-Os')


def builtin_effects():
    """The mask modes of sfplz, the register of sfpwriteconfig_i, and the random numbers of sfpreadconfig."""
    code, text, _ = gcc('void f() { vInt a = dst_reg[0]; dst_reg[1] = lz(a, LZMode::IgnoreSign); }')
    refused = code != 0 and 'outside of pushc/popc' in text
    lz = [gcc('void f() { vInt a = dst_reg[0]; __builtin_rvtt_sfppushc(0); __builtin_rvtt_sfplz(a.get(), %d); dst_reg[1] = a; '
              '__builtin_rvtt_sfppopc(0); }' % m)[2] for m in (2, 10)]
    kept = 'SFPLZ' in lz[0] and lz[1] and 'SFPLZ' not in lz[1]
    unused = gcc('void f() { __builtin_rvtt_sfpreadconfig(9); }')
    n = len(objects['gcc'])
    gcc('void f(unsigned x) { (__builtin_rvtt_sfpwriteconfig_i)(ckernel::instrn_buffer, x, 0, 0, 2, 15); }', '-O2', '-S')
    with open(f'{W}/{n}.o') as f:
        config = re.findall(r'SFPCONFIG\s+(\w+)', f.read())
    objects['gcc'].pop()  # assembly text, not a binary
    return bool(refused and kept and unused[0] == 0 and not unused[2] and config == ['2']), \
        f'lz(IgnoreSign) refused outside v_if: {refused}; sfplz mode 10 deleted, mode 2 kept: {bool(kept)}; ' \
        f'unused read of the random generator deleted: {not unused[2]}; asked to write register 15, writes {config}'


CHECKS = [('FND-001', declared_builtins), ('FND-002', helper_objects), ('FND-003', combine_switch), ('FND-006', loadmacro),
          ('FND-007', unknown_attribute), ('FND-008', experiment), ('FND-012', fence), ('FND-013', chain), ('FND-014', runtime_value),
          ('FND-017', too_many_live), ('FND-020', deleted_value), ('FND-023', assembler_operands), ('FND-024', unused_shift),
          ('FND-025', linker_crash), ('FND-027', jump_back), ('FND-028', builtin_effects)]
evidence.start('traps', target='none')
fail = []
for id, f in CHECKS:
    ok, what = f()
    print(f'{"shown" if ok else "NOT SHOWN"} {id}: {what}')
    if not ok:
        fail.append(f'{id}: {what}')
print(f'traps: {len(CHECKS) - len(fail)} of {len(CHECKS)} findings show again')
evidence.write('traps', target='none', counts={'findings': len(CHECKS), 'shown': len(CHECKS) - len(fail)}, failures=fail, ids=[i for i, _ in CHECKS],
               compilers={'gcc': (GXX, objects['gcc']), 'clang': (CLANG, objects['clang'])})
sys.exit(bool(fail))
