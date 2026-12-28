#!/usr/bin/env python3
"""Every example in the GCC behaviour specs, run again through the GCC binary and compared.

  examples.py [--update] [--only TEXT] [--gxx PATH] [--list] file...

In a Markdown file an example is a C++ block whose first line names it, followed by a block with GCC's output:

    ```cpp <ID>[/<label>] [out=<kind>] [<compiler flags>...]        ```asm

A program without a function is the body of `void f()`. PRELUDE below goes in front of it, and FLAGS in front of its flags.
Kinds of output:
  asm           the assembly, without directives, comments that hold no operand, marks around `asm`, and a function's last `ret` (default)
  err           the compiler refuses the program; its error and note lines
  warn          warnings, the program builds
  as            GCC accepts the program and the assembler refuses it; the assembler's errors
  tree:<pass>   what is in GCC's dump after the tree pass <pass>, only lines that call a Tensix builtin or hold a PHI,
                also when a later pass fails
  tree:<a>-<b>  the lines above that differ between the dumps of passes a and b, marked - and +
In builtins.yaml an example is `code`, optional `flags` and `out`, and `gives`, a list of lines.

An ID that a file defines (a heading or `id:`) and that has no example is an error, unless its entry says `example: none`
with a reason. Evidence names an ID only if it has examples, all of them were compiled in this run, and all are equal. The compiler
versions in it are read from the assembly files. A program that GCC refuses leaves none. --update writes GCC's output into the files. It is for writing the specs, never for making a check pass.
"""
import argparse, collections, os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
import yaml
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + '/../../tools/trace')
import evidence

SFPI = '/opt/tenstorrent/sfpi'
# SFPI 7.67.0, for examples marked sfpi=7.67.
OLD = '/ref/models/inkling/runtime/sfpi/compiler/bin/riscv-tt-elf-g++'
FLAGS = ['-mcpu=tt-bh-tensix', '-O2', '-std=c++17', '-fno-exceptions', '-fno-rtti',
         # tt-metal's own floating point flags. They decide some merge rules.
         '-ffast-math', '-fno-finite-math-only', '-fsigned-zeros', '-fno-associative-math']
# tt-metal's own declaration of the address that run-time instructions are written to.
PRELUDE = '''extern volatile unsigned long __instrn_buffer[];
namespace ckernel { constexpr inline volatile unsigned long (__attribute__((rvtt_reg_ptr)) &instrn_buffer)[] = __instrn_buffer; }
#include "sfpi.h"
using namespace sfpi;
'''
BUILT = collections.defaultdict(list)  # compiler: the version each assembly file of this run names
ID = r'(?:BLT|PAS|MSK|MRG)-[A-Za-z0-9_-]+'
FENCE = re.compile(r'^```cpp (?P<id>' + ID + r')(?P<label>/\S+)?(?P<opt>[^\n]*)\n(?P<code>.*?)^```\n\s*^```(?P<lang>asm|text)\n(?P<out>.*?)^```$', re.M | re.S)


def compile_one(gxx, code, flags, kind):
    if 'sfpi=7.67' in flags:
        gxx, flags = OLD, [f for f in flags if f != 'sfpi=7.67']
    if not re.search(r'^\s*(?:[\w:<>*&\[\]]+\s+)+\w+\s*\([^;]*\)\s*(?:->[^{]*)?\{', code, re.M):
        code = 'void f() {\n' + code + '}\n'
    inc = os.path.realpath(os.path.join(os.path.dirname(gxx), '../../include'))
    with tempfile.TemporaryDirectory() as d:
        open(f'{d}/x.cc', 'w').write(PRELUDE + '#line 1\n' + code)
        dumps = re.match(r'tree:(\w+)(?:-(\w+))?$', kind)
        extra = [f'-fdump-tree-{p}' for p in dumps.groups() if p] if dumps else []
        r = subprocess.run([gxx, *FLAGS, f'-I{inc}', '-S', '-o', 'x.s', *flags, *extra, 'x.cc'], cwd=d, capture_output=True, text=True)
        if os.path.exists(f'{d}/x.s'):
            BUILT[gxx].extend(re.findall(r'^\s*\.ident\s+"(.*)"', open(f'{d}/x.s').read(), re.M))
        # A message about code in SFPI's headers keeps the header's name but not its line.
        diag = [re.sub(r'^x\.cc:(\d+):\d+: ', r'\1: ', re.sub(r'^/\S*/(\w+\.h):\d+:\d+: ', r'\1: ', l)) for l in r.stderr.splitlines()
                if re.search(r'(error|warning|note): ', l) and 'in expansion of macro' not in l and 'disable pass' not in l]
        if kind == 'err':
            return diag if r.returncode else ['(accepted)']
        if kind == 'as':
            r = subprocess.run([gxx, *FLAGS, '-c', '-o', 'x.o', *flags, 'x.s'], cwd=d, capture_output=True, text=True) if not r.returncode else r
            return [re.sub(r'^x\.s:\d+: ', '', l) for l in r.stderr.splitlines() if ' Error: ' in l] if r.returncode else ['(accepted)']
        if r.returncode and not (dumps and any(re.search(r'\dt\.' + dumps[1] + '$', n) for n in os.listdir(d))):
            return ['(refused)'] + (diag or r.stderr.splitlines()[:4])
        if kind == 'warn':
            return diag
        if dumps:
            def dump(p):
                f = [n for n in os.listdir(d) if re.search(r'\d+t\.' + p + '$', n)]
                t = open(f'{d}/{f[0]}').read() if f else ''
                return [clean(l) for l in t.splitlines() if re.search(r'^  .*(__builtin_rvtt|PHI)|<bb', l) and not l.startswith('  cond:')]
            a, b = dumps.groups()
            if not b:
                return dump(a)
            x, y = dump(a), dump(b)
            return ['- ' + l for l in x if l not in y] + ['+ ' + l for l in y if l not in x]
        return asm(open(f'{d}/x.s').read())


def clean(l):
    return re.sub(r' \[local count.*?\]', '', re.sub(r'\s+', ' ', l.replace('__builtin_rvtt_', '').replace('&__instrn_buffer', 'ib').replace(' [return slot optimization]', '').replace(' [tail call]', ''))).strip()


def asm(text):
    out, funcs = [], re.findall(r'^\s*\.type\s+(\S+), @function', text, re.M)
    inside = False
    for l in text.splitlines():
        l = l.rstrip()
        if re.match(r'\w+:$', l):
            inside = l[:-1] in funcs
            if inside and len(funcs) > 1:
                out.append(l)
        elif re.match(r'\.L(FE|fe|func_end)\w*:', l) or re.match(r'\s+\.size', l):
            if inside and out and out[-1] == 'ret':  # a return in the middle stays, because the code after it is another path
                out.pop()
            inside = False
        elif inside and re.match(r'\.L\d+:', l):
            out.append(l)
        elif inside and l.strip() and not re.match(r'\s+(\.(?!ttinsn)|#)', l) and not re.match(r'# \d+ "', l):
            out.append(re.sub(r'\s+', ' ', l.strip()))
    used = set(re.findall(r'\.L\d+', '\n'.join(o for o in out if not o.endswith(':'))))
    out = [o for o in out if not o.startswith('.L') or o[:-1] in used]
    names = {}
    for o in out:
        for n in re.findall(r'\.L\d+', o):
            names.setdefault(n, f'.L{len(names) + 1}')
    return [re.sub(r'\.L\d+', lambda m: names[m[0]], o) for o in out]


def built_by():
    """For evidence: each compiler that ran, with the versions its output names and how often."""
    return {'sfpi_7.67.0' if g == OLD else 'reference': (g, collections.Counter(v)) for g, v in BUILT.items()}


def parse_opt(s):
    kind, flags = 'asm', []
    for w in s.split():
        if w.startswith('out='):
            kind = w[4:]
        else:
            flags.append(w)
    return kind, flags


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('files', nargs='+')
    ap.add_argument('--update', action='store_true')
    ap.add_argument('--only')
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--gxx', default=f'{SFPI}/compiler/bin/riscv-tt-elf-g++')
    a = ap.parse_args()
    jobs, problems, covered = [], [], set()  # job: (file, id, code, flags, kind, wanted)
    texts, data = {}, {}
    for f in a.files:
        t = texts[f] = open(f).read()
        if f.endswith('.yaml'):
            data[f] = yaml.safe_load(t)
            for e in data[f]['builtins']:
                covered |= {e['id']} if e.get('examples') else set()
                if not e.get('examples') and not e.get('example_none'):
                    problems.append(f'{f}: {e["id"]} has no example')
                for x in e.get('examples', []):
                    jobs.append((f, e['id'], x['code'], x.get('flags', '').split(), x.get('out', 'asm'), x.get('gives', []), x))
        else:
            for m in FENCE.finditer(t):
                kind, flags = parse_opt(m['opt'])
                covered.add(m['id'])
                jobs.append((f, m['id'] + (m['label'] or ''), m['code'], flags, kind, m['out'].splitlines(), None))
            if len(re.findall(r'^```cpp', t, re.M)) != len(FENCE.findall(t)):
                problems.append(f'{f}: a C++ block has no ID or no output block')
            defs = re.findall(r'^#+ (' + ID + r')\b', t, re.M)
            for d in {d for d in defs if defs.count(d) > 1}:
                problems.append(f'{f}: {d} is defined twice')
            for d in defs:
                body = re.split(r'^#+ ' + re.escape(d) + r'\b', t, maxsplit=1, flags=re.M)[1]
                body = re.split(r'^#+ ' + ID, body, maxsplit=1, flags=re.M)[0]
                if not re.search(r'^```cpp ' + re.escape(d) + r'\b', t, re.M) and 'example: none' not in body.lower():
                    problems.append(f'{f}: {d} has no example')
    if a.only:
        jobs = [j for j in jobs if a.only in j[1]]
    if a.list:
        print('\n'.join(sorted(covered)))
        return 0
    if not a.update:
        evidence.start('s2.examples', target='none')
    with ThreadPoolExecutor(int(os.environ.get('JOBS', 8))) as ex:
        got = list(ex.map(lambda j: compile_one(a.gxx, *j[2:5]), jobs))
    bad = [(j, g) for j, g in zip(jobs, got) if g != list(j[5])]
    if a.update:
        for f in a.files:
            if f.endswith('.yaml'):
                sys.exit('builtins.yaml is updated by the script that writes it')
            res = iter([g for j, g in zip(jobs, got) if j[0] == f])
            only = a.only

            def put(m):
                if only and only not in m['id'] + (m['label'] or ''):
                    return m[0]
                g = next(res)
                return m[0][:m.start('out') - m.start()] + ''.join(l + '\n' for l in g) + '```'
            open(f, 'w').write(FENCE.sub(put, texts[f]))
        print(f'{len(bad)} of {len(jobs)} outputs written')
        return 0
    for (f, i, code, flags, kind, want, _), g in bad:
        print(f'DIFFERS {f} {i} {" ".join(flags)}\n--- spec\n' + '\n'.join(want) + '\n--- GCC\n' + '\n'.join(g) + '\n')
    for p in problems:
        print('PROBLEM', p)
    print(f'{len(jobs) - len(bad)} of {len(jobs)} examples equal, {len(covered)} IDs covered, {len(problems)} problems')
    ran, differs = {j[1].split('/')[0] for j in jobs}, {j[1].split('/')[0] for j, _ in bad}
    evidence.write('s2.examples', target='none', counts={'examples': len(jobs), 'equal': len(jobs) - len(bad)},
                   failures=[f'{j[0]}: {j[1]} differs' for j, _ in bad] + problems, ids=ran - differs, compilers=built_by())
    return 1 if bad or problems else 0


if __name__ == '__main__':
    sys.exit(main())
