#!/usr/bin/env python3
"""What S1's checker finds in one linked program, with everything that the gate decides on.

  gate_read.py <elf> <file>       writes <file> as check.py prints it, and <file>.json. Prints "<certain> <possible>", or "error 0" if there is no verdict.

The JSON has, for each finding, the row, the distance, and for both instructions the word with its known bits, the source line and who chose it: S1's kernels.py says
hand-written, compiler or undecided. `words` are all Tensix words that the program is known to hold in a register or to issue. GCC often keeps two words for a choice
that LLVM makes while it compiles, and the checker names only one of them. The upper half of a constant, between LUI and its ADDI, is no such word.
`vector` are the vector instructions, which only the math thread may issue while a program that runs at the same time uses SFPLOADMACRO, and `macro` says whether
this program does. `maybe_macro` are the places that issue a word of which the checker does not know enough to rule SFPLOADMACRO out.
`hidden` are the places that push a MOP or a REPLAY, or a word that could be one: more instructions than one can come from there.
`line` of an instruction is the source line that names it, `unknown` are the pushes of which the checker does not know the whole word, with the lines that name an
instruction, and `several` are those of them that name more than one: gate_compare.py asks whether GCC's program writes LLVM's pair too.
`limits` are the places where the checker lost sight of the program: an instruction could be pushed there too.
Runs at the link, since the sources that the debug information names are gone when the check ends. If no path could be followed to its end, there is no verdict.
"""
import json, os, sys, traceback
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'hazards'))
import kernels
from program import BY_OPCODE, M32, branch_target, jal_target

path, out = sys.argv[1:]


def halves(prog):
    """The values that only stand in a register between a LUI and the ADDI that completes them."""
    code, half, whole = prog.elf.code, set(), set()
    for a in prog.state:
        if a not in code or code[a] & 0x7f != 0x37:
            continue
        rd, todo, seen, only = code[a] >> 7 & 31, [a + 4], set(), True
        while todo and only:
            at = todo.pop()
            if at in seen:
                continue
            seen.add(at)
            if at not in code:
                only = False
                break
            x = code[at]
            op, to = x & 0x7f, x >> 7 & 31
            if op & 3 != 3:         # a Tensix instruction uses no register of RISC-V
                todo.append(at + 4)
                continue
            if op == 0x67 or op == 0x6f and to:       # a call or a return: whoever is there can read it
                only = False
            elif rd in {x >> 15 & 31} | ({x >> 20 & 31} if op in (0x33, 0x23, 0x63) else set()) and op not in (0x37, 0x17, 0x6f):
                only = op == 0x13 and x >> 12 & 7 == 0 and x >> 20 != 0
            if op == 0x63:
                todo += [at + 4, branch_target(x, at)]
            elif op == 0x6f:
                todo.append(jal_target(x, at))
            elif op == 0x23 or to != rd:        # a store writes no register
                todo.append(at + 4)
        (half if only else whole).add(code[a] & 0xfffff000)
    return half - whole


try:
    prog, found, where = kernels.read(path)       # not check(): that stops at the first pair on a path, and the gate lets some of those pass
    if prog.limits.get('states not followed'):
        raise RuntimeError('paths not followed to their end')
    def half(n):
        src = where.get(n.addr, [])
        d = dict(text=n.text(), addr=n.addr, origin=kernels.origin(n.text(), src), src=src[:1], line=kernels.key(kernels.naming_line(n.text(), src)))
        return dict(d, op=n.tt.name, mask=n.tt.mask, value=n.tt.value) if n.tt else dict(d, op=' '.join([n.kind] + ([n.where[0]] if n.where else [])), place=n.where and n.where[1])
    words = {n.tt.value for n in prog.issued if n.tt and n.tt.known}
    words |= {v for regs in prog.state.values() for m, v in regs[:32] if m == M32 and v >> 24 in BY_OPCODE} - halves(prog)
    names = {n.tt.name for n in prog.issued if n.tt}
    vector = sorted({(n.tt.name, n.addr, kernels.key(kernels.naming_line(n.text(), where.get(n.addr, []))) or '') for n in prog.issued if n.tt and n.tt.vector})
    def asked(src):     # the innermost source line outside SFPI's headers: who asked for the vector instruction, whoever chose it
        return next((kernels.key(loc) or '' for f, loc in src if not f.startswith('sfpi::') and '/sfpi/' not in loc and kernels.source(loc)), '')
    asked_by = {n.addr: asked(where.get(n.addr, [])) for n in prog.issued if n.tt and n.tt.vector}
    unknown = {n.addr: sorted({kernels.key(loc) for f, loc in where.get(n.addr, []) if kernels.macros_on(loc)}) for n in prog.issued if n.tt and not n.tt.known}
    several = sorted({kernels.key(loc) for a in unknown for f, loc in where.get(a, []) if len(kernels.macros_on(loc)) > 1})
    code = next(k for k, v in BY_OPCODE.items() if v.name == 'SFPLOADMACRO')
    maybe = sorted({n.addr for n in prog.issued if n.tt and n.tt.name != 'SFPLOADMACRO' and not (n.tt.value >> 24 ^ code) & n.tt.mask >> 24 and n.tt.mask >> 24 != 0xff})
    stands_for = [k for k, v in BY_OPCODE.items() if v.name in ('MOP', 'REPLAY')]
    hidden = sorted({n.addr for n in prog.issued if n.tt and ('in ttmop' in n.via or 'in ttreplay' in n.via or any(not (n.tt.value >> 24 ^ k) & n.tt.mask >> 24 for k in stands_for))})
    rows = [dict(row=f.haz, certain=f.certain, alone=f.alone, unplayed=f.unplayed, short=f.short, distance=f.second.addr - f.first.addr, halves=[half(f.first), half(f.second)]) for f in found]
except Exception:
    with open(out, 'w') as f:
        f.write(traceback.format_exc())
    print('error 0')
    sys.exit(0)
with open(out, 'w') as f:
    f.writelines(x.line() + '\n' for x in found)
    f.writelines(f'limit: {v} {k}\n' for k, v in prog.limits.items() if v)
with open(f'{out}.json', 'w') as f:
    json.dump(dict(found=rows, words=sorted(words), vector=vector, asked_by=asked_by, hidden=hidden, macro='SFPLOADMACRO' in names, maybe_macro=maybe, unknown=unknown, several=several, limits={k: v for k, v in prog.limits.items() if v}), f)
print(sum(x.certain for x in found), sum(not x.certain for x in found))
