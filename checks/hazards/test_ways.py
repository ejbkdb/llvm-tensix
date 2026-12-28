#!/usr/bin/env python3
"""Does the checker leave out a way that a program takes? Random programs are run here step by step, and every step has to be one that program.py has.

  test_ways.py [programs] [--seed n]       the seed chooses the programs. Default: SEED of the environment, or one by chance, and it is printed

program.py leaves out ways that it can show to be impossible: the other side of a branch with two known registers, also while it records, where each turn of a loop has registers of
its own, and code that does not belong to the length of a recording (Program._next, _ways, _decided). A mistake there would hide a missing wait without a word. So each program is run some times with other values in the registers and in memory, and at each
instruction four things are compared: the checker reached it, the bits it knows of each register are right, it has the step to the next one, and while something is recorded, Node.never does not have that step, and one of the recording's own copies goes the same way up to its last instruction.
The programs have constants, comparisons that leave 0 or 1 in a register, branches of all six kinds, loops, words on the stack, jump tables behind gp and at a known address, functions called directly and through a pointer, recordings of one of two
lengths, and recordings that a loop fills, exactly, too far or not far enough. Half of them set gp themselves, as those of tt-llk do, and the others find it set, as kernels of tt-metal do.

What it does not prove: anything about what a MOP or a REPLAY issues. The programs have no MOP, and what a recording plays is not compared (Program._expand). Nor does it say that a way is
really impossible in the programs of a compiler: lost.py counts what the two rules take away there.
"""
import argparse, os, random, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pool
import program
from program import M32, branch_target, jal_target, sets, sx
from test_check import GXX

SAVED = ['s0', 's1', 's2']                                       # what a function has to keep, and here simply never writes
FREE = ['a0', 'a1', 'a2', 'a3', 't1', 't2']
REPLAY = {n: program.TABLE['REPLAY'].encode(dict(len=n, load_mode=1)) for n in (2, 5)}


# The comparisons, written once more: with those of program.py a mistake there would be made here as well.
# TAKEN is by the funct3 of a branch, LESS by that of slt, sltu, slti and sltiu.
TAKEN = {0: lambda a, b: a == b, 1: lambda a, b: a != b, 4: lambda a, b: sx(a, 32) < sx(b, 32), 5: lambda a, b: sx(a, 32) >= sx(b, 32), 6: lambda a, b: a < b, 7: lambda a, b: a >= b}
LESS = {2: TAKEN[4], 3: TAKEN[6]}


def text(rng):
    """A program of a main part and two functions."""
    label, words, own = [0], [], rng.random() < .5

    def block(regs, depth, calls):
        out = []
        for _ in range(rng.randint(2, 5)):
            kind = rng.choice('iiiiarrlssbbbwccRRRLLttqqq' if depth else 'iiiarswtq')
            r, x, y = rng.choice(regs), rng.choice(FREE + SAVED), rng.choice(FREE + SAVED + ['zero'])
            small = rng.choice((0, 1, 2, 4, 8, 15, 80, -1))
            if kind == 'i':
                out.append(f'li {r}, {small}')
            elif kind == 'a':
                out.append(f'{rng.choice(("addi", "andi", "xori", "ori"))} {r}, {x}, {small}')
            elif kind == 'r':
                out.append(f'{rng.choice(("add", "sub", "and", "or", "xor"))} {r}, {x}, {y}')
            elif kind == 'q':                                    # a comparison, and often a branch on it or a sum with its result
                op = rng.choice(('slt', 'sltu', 'slti', 'sltiu'))
                out.append(f'{op} {r}, {x}, {small if op.endswith(("i", "iu")) else y}')
                if rng.random() < .3:
                    out += [f'slli {r}, {r}, {rng.choice((1, 10, 24, 31))}', f'add {r}, {r}, {y}']
            elif kind == 'l':
                out.append(f'lw {r}, 0(gp)')                     # anything
            elif kind == 's':
                out.append(rng.choice((f'sw {x}, {rng.choice((0, 4, 8))}(sp)', f'lw {r}, {rng.choice((0, 4, 8))}(sp)')))
            elif kind == 'w':
                out.append('ttnop')
            elif kind == 'c' and calls:
                out.append(rng.choice(('call f', 'call g', 'la a4, g\nsw a4, 4(gp)\nlw a5, 4(gp)\njalr a5')))
            elif kind == 'b':
                label[0] += 1
                n, op = label[0], rng.choice(('beq', 'bne', 'blt', 'bge', 'bltu', 'bgeu'))
                shape = rng.randrange(3)
                if shape == 0:
                    out += [f'{op} {x}, {y}, 1{n}f', *block(regs, depth - 1, calls), f'1{n}:']
                elif shape == 1:
                    out += [f'{op} {x}, {y}, 1{n}f', *block(regs, depth - 1, calls), f'j 2{n}f', f'1{n}:', *block(regs, depth - 1, calls), f'2{n}:']
                else:
                    out += [f'li {r}, {rng.randint(1, 4)}', f'1{n}:', *block([q for q in regs if q != r] or regs, 0, calls), f'addi {r}, {r}, -1', f'bnez {r}, 1{n}b']
            elif kind == 't' and x not in (r, 'zero'):
                # table[x] for x below 3, and mostly by the constant distance of the table from gp
                label[0] += 1
                n, at = label[0], 8 + 4 * len(words)
                words.extend(f'{rng.choice((4, 5, 6))}{n}b' for _ in range(3))
                out += [f'li {r}, 2', f'bltu {r}, {x}, 6{n}f']
                out += [f'addi {r}, gp, {at}'] if rng.random() < .7 else [f'lui {r}, %hi(data+{at})', f'addi {r}, {r}, %lo(data+{at})']
                out += [f'sh2add {r}, {x}, {r}', f'lw {r}, 0({r})', f'jr {r}', f'4{n}:', 'ttnop', f'5{n}:', 'ttnop', f'6{n}:']
            elif kind == 'L' and calls:
                # A loop that fills a recording, mostly with as many turns as it needs. The counter goes up or down, and sometimes a value picks one of two words in each turn.
                label[0] += 1
                n, turns, each, up = label[0], rng.randint(1, 6), rng.choice((1, 1, 2)), rng.random() < .5
                far = rng.choice([q for q in FREE + SAVED if q != r]) if rng.random() < .3 else None      # the end in a register, which can be anything
                length = max(1, turns * each + rng.choice((0, 0, 0, 0, 0, 0, -1, 1, 3)))
                body = ['ttnop'] * each if rng.random() < .6 else [f'andi t0, {r}, 1', f'beqz t0, 2{n}f', *['ttnop'] * each, f'j 3{n}f', f'2{n}:', *['ttnop'] * each, f'3{n}:']
                out += [f'li {r}, {0 if up else turns}'] + [f'li t2, {turns}'] * (up and not far and r != 't2') + [f'ttreplay 0, {length}, 0, 1', f'1{n}:', *body, f'addi {r}, {r}, {1 if up else -1}']
                out += [f'bne {r}, {far or "t2"}, 1{n}b' if up and (far or r != 't2') else f'li t0, {turns}\nbne {r}, t0, 1{n}b' if up else f'bnez {r}, 1{n}b']
            elif kind == 'R' and calls:
                # one of two lengths, and behind it one of two codes: often by the same condition, sometimes with a write between
                label[0] += 1
                n, op, p = label[0], rng.choice(('beq', 'bltu', 'blt')), rng.choice(FREE[:4])
                q = rng.choice([o for o in ('zero', 's0', 'a3') if o != p])
                again = rng.choice((op, op, {'beq': 'bne', 'bltu': 'bgeu', 'blt': 'bge'}[op]))
                out += [f'lw {p}, 0(gp)'] * rng.randint(0, 1) + ['li t0, 0xffe40000', f'li t2, {REPLAY[2]:#x}']
                out += [f'bnez a5, 1{n}f'] * (rng.random() < .3) + [f'{op} {p}, {q}, 1{n}f', f'li t2, {REPLAY[5]:#x}', f'1{n}:']
                out += [f'lw {rng.choice((p, "a1"))}, 0(gp)'] * (rng.random() < .3) + ['sw t2, 0(t0)']
                out += [rng.choice((f'lw {p}, 0(gp)', 'lw t1, 0(gp)', 'call f'))] * (rng.random() < .4)
                out += [f'{again} {p}, {q}, 2{n}f', *['ttnop'] * 5, f'j 3{n}f', f'2{n}:', *['ttnop'] * 2, f'3{n}:']
        return out
    parts = [f'.globl {f}\n.type {f}, @function\n{f}:\n' + '\n'.join(b) for f, b in (
        ('main', ['lui gp, %hi(data)', 'addi gp, gp, %lo(data)'] * own + ['addi sp, sp, -16', *(l for _ in range(3) for l in block(FREE + SAVED, 2, True)), 'ebreak']),
        ('f', ['addi sp, sp, -16', *block(FREE, 1, False), 'addi sp, sp, 16', 'ret']), ('g', ['addi sp, sp, -16', *block(FREE, 1, False), 'addi sp, sp, 16', 'ret']))]
    return '.text\n' + '\n'.join(parts) + '\n.section .rodata\n.balign 4\n.globl data, __global_pointer$\n__global_pointer$:\ndata: .word 0, 0\n' + ''.join(f'.word {w}\n' for w in words)


class Copies:
    """The copies that a recording has of the instructions it takes."""
    def __init__(self, n):
        self.of = {c: m for (m, _, _), c in n.rec[2].items()}
        self.first, self.after, self.full = list(n.succ), {c: list(c.succ) for c in self.of}, 0      # full: how often a run filled it

    def behind(self, now, n, succ):
        """The copies behind the instruction n, of those in `now` that are copies of it, or None if there is none. A store that is one of several has a node for each behind it."""
        on = {x for x in now if self.of.get(x) is n}
        ahead = {y for x in on for y in self.after[x]}
        each = {y for y in ahead if self.of.get(y) in succ[n] and succ[n][0].addr == n.addr and n.kind == 'plain'}
        return ahead - each | {z for y in each for z in self.after[y]} if on else None


def run(prog, nodes, succ, copies, rng, most=3000):
    """One run. Returns what the checker did not expect, or None, and how many steps were taken. copies: {REPLAY that records: the class
    Copies of it}"""
    code, at, mem = prog.elf.code, prog.elf.symbols['main'], {}
    r = [0] + [rng.choice((0, 1, 2, 4, 15, 80, M32, rng.getrandbits(32))) for _ in range(31)]
    data, left, chosen, back = prog.elf.symbols['data'], 0, None, {}
    unknown = False                                              # a function was called through a pointer while something was recorded: the checker does not know how much it recorded
    rec, now = None, set()                                       # the recording that is followed, and which of its copies can stand for the instruction at `at`
    r[2], r[3] = 0x7ff00, rng.getrandbits(32) if any(sets(w) == 3 for w in prog.elf.code.values()) else data
    pointer = {v: k for k, v in prog.elf.funcs.items()}.get('g')
    for step in range(most):
        w = code.get(at)
        if w is None or w == 0x00100073:
            return None, step
        if at not in prog.state:
            return f'{at:#x} is reached, and the checker does not have it', step
        for i, (m, v) in enumerate(prog.state[at][:32]):
            if i != 2 and (r[i] ^ v) & m:
                return f'x{i} is {r[i]:#x} at {at:#x}, and the checker knows {v:#x} of it (bits {m:#x})', step
        begins = program.tt(M32, program.unrot(w)).name == 'REPLAY' if w & 3 != 3 else \
            w & 127 == 0x23 and r[w >> 15 & 31] + sx((w >> 25) << 5 | w >> 7 & 31, 12) & M32 == program.INSTRN_BUF
        if begins and left:
            return None, step                                    # a REPLAY while it records is no program
        if rec:
            ahead = rec.behind(now, nodes[at], succ)
            if ahead is None:
                return f'{at:#x} is reached with {left} instructions still to be recorded, and the recording does not have it there', step
            now = ahead
        if w & 3 != 3:
            word = program.tt(M32, program.unrot(w))
            if word.name == 'REPLAY':
                left, chosen, rec = word.f['len'], nodes[at].never, copies.get(nodes[at])
                if not rec and not unknown:
                    return f'the recording at {at:#x} begins, and the checker has none there', step
                now = set(rec.first) if rec else set()
            elif left:
                left -= 1
                if not left and rec:
                    rec.full, rec = rec.full + 1, None
            at += 4
            continue
        op, f3, rd, a, b = w & 127, w >> 12 & 7, w >> 7 & 31, r[w >> 15 & 31], r[w >> 20 & 31]
        to = at + 4
        if op == 0x63:
            to = branch_target(w, at) if TAKEN[f3](a, b) else to
            if left and (nodes[at], nodes.get(to)) in chosen:
                return f'the step from {at:#x} to {to:#x} while it records', step
        elif op == 0x6f:
            to = prog.goes.get(at) or jal_target(w, at)
        elif op == 0x67:
            to = a + sx(w >> 20, 12) & M32 & ~1
            if not rd and w >> 15 & 31 == 1:
                to = back.pop(to)
            elif prog.state[at][w >> 15 & 31][0] == M32:
                to = prog._next(at, prog.state[at])[0][0]
            elif rd:                                             # what is recorded in there is not known. The checker does not know where to: the function has to be there for any registers
                to, rec, unknown = {prog.real.get(e, e): e for e in prog.entered}.get(to, to), None, unknown or left > 0
            else:
                here = [t for t in prog._next(at, prog.state[at])[0] if prog.real.get(t, t) == to]
                if not here:
                    return f'the jump at {at:#x} goes to {to:#x}, and the checker does not have this step', step
                to = here[0]
        elif op == 0x23:
            where = a + sx((w >> 25) << 5 | rd, 12) & M32
            if where == program.INSTRN_BUF:
                # The node of the word that is stored now: one of several, or the store itself. Expanding the recording takes its kind away, but not its word.
                each = [n for n in (nodes[at], *succ[nodes[at]]) if n.tt and n.addr == prog.real.get(at, at) and not (n.tt.value ^ b) & n.tt.mask]
                if not each:
                    return f'the word {b:#x} stored at {at:#x} has no node', step
                left, chosen = program.tt(M32, b).f['len'], set.intersection(*(n.never for n in each))
                rec = copies.get(each[0]) if len(each) == 1 else None       # of two nodes for one word nothing says which has to go this way
                now = set(rec.first) if rec else set()
            elif prog.elf.word(where) is None:
                mem[where] = b
        # The same step has to be there between the nodes, which is where the findings come from. A load or a store that is one of several has a node for each, in front of the next instruction.
        n = nodes[at]
        ahead = [y for x in succ[n] for y in (x, *succ[x])] if n.kind == 'plain' and op in (0x03, 0x23) else succ[n]
        if not (n.kind == 'ret' or nodes.get(to) in ahead or n.kind == 'plain' and op == 0x67 and rd and nodes.get(at + 4) in ahead):
            return f'no way leads from {at:#x} to {to:#x}', step
        new = None
        if op == 0x03:
            where = a + sx(w >> 20, 12) & M32
            new = pointer if where == data + 4 else rng.choice((0, 0, 1, 2, 80, M32, rng.getrandbits(32))) if where == data else prog.elf.word(where)
            new = mem.get(where, rng.getrandbits(32)) if new is None else new
        elif sets(w):
            new = program.step(w, prog.real.get(at, at), [(M32, x) for x in r])[1]
            if new[0] != M32:
                return f'{w:#x} at {at:#x} is not worked out', step
            new = new[1]
            if f3 in LESS and (op == 0x13 or op == 0x33 and w >> 25 == 0):
                new = int(LESS[f3](a, sx(w >> 20, 12) & M32 if op == 0x13 else b))
        if op in (0x6f, 0x67) and rd:
            new, back[prog.real.get(at, at) + 4 & M32] = prog.real.get(at, at) + 4 & M32, at + 4
        if new is not None and rd:
            r[rd] = new
        at = to
    return None, most


def one(seed):
    rng = random.Random(seed)
    with tempfile.TemporaryDirectory(prefix='ways-') as t:
        with open(f'{t}/a.s', 'w') as f:
            f.write(text(rng))
        with open(f'{t}/a.ld', 'w') as f:                        # the linker's own script would set __global_pointer$ to another place
            f.write('SECTIONS { . = 0x10000; .text : { *(.text) } .rodata : { *(.rodata) } }')
        c = subprocess.run([GXX, '-mcpu=tt-bh-tensix', '-nostdlib', '-Wl,--no-relax,-e,main,-T,' + f'{t}/a.ld', f'{t}/a.s', '-o', f'{t}/a.elf'], capture_output=True, text=True)
        if c.returncode:
            return seed, f'does not assemble: {c.stderr[:300]}', 0, 0, 0, 0, 0
        keep = {}
        record = program.Program._record
        def before_recordings(self):                             # later steps of the checker take RISC-V nodes out again
            keep.update(nodes=self.nodes, succ={n: list(n.succ) for m in self.nodes.values() for n in (m, *m.succ)})
            record(self)
            keep['copies'] = {n: Copies(n) for n in self._walk() if n.rec and n.rec != 'all'}
        program.Program._record = before_recordings
        try:
            prog = program.Program(f'{t}/a.elf')
        finally:
            program.Program._record = record
    nodes, succ, steps = keep['nodes'], keep['succ'], 0
    for _ in range(12):
        wrong, n = run(prog, nodes, succ, keep['copies'], rng)
        steps += n
        if wrong:
            return seed, wrong, 0, 0, steps, 0, 0
    tables = sum(prog.elf.code[a] & 127 == 0x67 and r[prog.elf.code[a] >> 15 & 31][0] != M32 and len(prog._next(a, r)[0]) > 0 for a, r in prog.state.items())
    known = sum(prog.elf.code[a] & 127 == 0x63 and len(prog._next(a, r)[0]) == 1 for a, r in prog.state.items())
    return seed, None, known, sum(bool(m.never) for n in nodes.values() for m in (n, *succ[n])), steps, tables, sum(c.full for c in keep['copies'].values())


if __name__ == '__main__':
    p = argparse.ArgumentParser(usage=__doc__)
    p.add_argument('programs', type=int, nargs='?', default=2000)
    p.add_argument('--seed', type=int, default=int(os.environ.get('SEED') or random.randrange(1 << 30)))
    a = p.parse_args()
    count, first = a.programs, a.seed
    out = [r for _, r in sorted(pool.each(one, range(first, first + count), int(os.environ.get('JOBS') or os.cpu_count())), key=lambda r: r[0])]
    wrong = [f'    program {s}: {w}' for s, w, *_ in out if w]
    known, never, steps, tables, full = (sum(r[i] for r in out) for i in (2, 3, 4, 5, 6))
    print('\n'.join(wrong[:20]))
    print(f'test_ways: {count} programs from seed {first}, {steps} steps, {known} branches that go one way, {never} recordings with a side left out, {tables} jump tables, {full} recordings followed until they were full, {len(wrong)} wrong')
    if wrong or not known or not never or not tables or not full or steps < 100 * count:         # each part has to have been tried
        sys.exit('test_ways FAIL')
    print('test_ways PASS')
