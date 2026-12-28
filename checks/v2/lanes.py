"""Turns each function of GCC's tests into a program for V3's runner (checks/v3/run.py).

A program sets every input a function can read, calls it, and copies everything it leaves behind into dst_reg[32..50]:

  before  the vector unit's random numbers start from a fixed seed, L0 to L7 = dst_reg[0..7], arguments and memory = fixed words, call-saved registers = known values, address modes set.
          Functions that a test only declares return 4, 6, 8 or 4, 5, 6 and spoil every register that a call may spoil
  32      1.0 stored under the lane mask the function leaves, so the slot shows the mask
  33..40  L0 to L7      41, 42  returned a0, a1      43..46  memory the function was given
  47..50  L11 to L14, the constants a function can configure
  51      0 if the function kept the stack pointer and the call-saved registers
  dst_reg[0..31] is compared by V3 itself, as for every program.

The function itself comes from an assembly file, one per compiler, found through `-Wa,-I<folder>`. The program around it is the same
bytes on both sides: Tensix instructions are written as words, so that no compiler or assembler under test can change them.

Relies on: GCC's own markers `# WRITE Ln` in its assembly, which say which vector registers a function hands to its caller.
Leaves out: vector registers without such a marker. They hold leftovers, and two correct compilers leave different ones. For the same
reason, functions that read such a leftover themselves are not run.
"""
import re, struct, subprocess

IBUF = 0xffe40000     # writes to this address are executed as Tensix instructions
MEMORY = 0x3c000      # four words in L1 that pointers and global variables lead to. V3 uses 0x30000 to 0x38000.
SEED = 0xffef0000 + 4 * 186      # PRNG_SEED_Seed_Val: a write seeds the vector unit's random numbers
CLOCK = 0xffb121f0    # counts cycles
T = '/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-'
SAVED = [f's{i}' for i in range(1, 12)]
VARS = {'a': 0, 'b': 1}          # global integers of the tests, by name: which word of the memory they are
FUNC = re.compile(r'^\t\.type\t([^\s,]+),\s*@function\n\1:[^\n]*\n(.*?)^\t\.size\t\1,[^\n]*\n', re.M | re.S)


def words(lines, tmp):
    """Tensix instructions as `.4byte` lines, by Tenstorrent's assembler."""
    open(f'{tmp}/words.s', 'w').write('\n'.join(lines) + '\n')
    subprocess.run([T + 'g++', '-mcpu=tt-bh-tensix', '-c', '-o', f'{tmp}/words.o', f'{tmp}/words.s'], check=True)
    subprocess.run([T + 'objcopy', '-O', 'binary', '-j', '.text', f'{tmp}/words.o', f'{tmp}/words.bin'], check=True)
    w = struct.unpack(f'<{len(lines)}I', open(f'{tmp}/words.bin', 'rb').read())
    return [f'.4byte {x:#x}' for x in w]


def functions(asm):
    """Name and body of each function in GCC's assembly text."""
    return {m[1]: m[2] for m in FUNC.finditer(asm)}


def without(asm, names):
    """Assembly text without some of its functions."""
    asm = FUNC.sub(lambda m: '' if m[1] in names else m[0], asm)
    return re.sub(r'^\t\.globl\t(\S+).*\n', lambda m: '' if m[1] in names else m[0], asm, flags=re.M)


def parse(body):
    """Instructions, labels and markers of one function: (kind, name, operands)."""
    out = []
    for l in body.split('\n'):
        if m := re.match(r'\s*# (READ|WRITE) (L\d+)', l):
            out.append((m[1], m[2], []))
        elif m := re.match(r'(\.L\w+):', l):
            out.append(('label', m[1], []))
        elif m := re.search(r'# \d+:(SFP\w+)\t([^#]*)', l):       # an instruction built at run time and written to IBUF
            out.append(('insn', m[1], [x.strip() for x in m[2].split(',')]))
        elif m := re.match(r'\t(?!\.)(\S+)\s*([^#]*)', l):
            out.append(('insn', m[1], [x.strip() for x in m[2].split(',')]))
    return out


def sets(name, ops):
    """Vector registers an instruction changes. Says too many rather than too few."""
    if name in ('SFPSTORE', 'SFPSETCC'):
        return set()
    if name == 'SFPSWAP':
        return set(ops[:2])
    if name in ('SFPTRANSP', 'SFPSHFT2'):
        return {f'L{i}' for i in range(8)}
    return {o for o in ops[:1] if o[0:1] == 'L'} if name.startswith('SFP') else set()


def hand_over(code):
    """Follows the vector registers through GCC's assembly of one function. Returns two sets:

    out        registers that hold a value for the caller on every way out: marked `# WRITE` and not reused since
    leftovers  registers marked `# READ` although the function itself may have put something else there before. The test then reads
               whatever GCC's register choice left behind, and another correct compiler leaves something else.
    """
    labels = {n: i for i, (k, n, _) in enumerate(code) if k == 'label'}
    replayed = set()     # what the recorded instructions change. A playback changes the same.
    for i, (k, n, o) in enumerate(code):
        if n == 'TTREPLAY' and o[3] == '1':
            for _, n2, o2 in [c for c in code[i + 1:] if c[0] == 'insn'][:int(o[1])]:
                replayed |= sets(n2, o2)
    # At each point: registers handed over on every path to it, and registers reused on some path to it.
    seen, todo, out, leftovers = {}, [(0, frozenset(), frozenset())], None, set()
    while todo:
        i, have, reused = todo.pop()
        if i in seen:
            have, reused = have & seen[i][0], reused | seen[i][1]
            if (have, reused) == seen[i]:
                continue
        seen[i] = have, reused
        if i >= len(code):
            out = have
            continue
        k, n, o = code[i]
        nxt = [i + 1]
        if k == 'WRITE':
            have, reused = have | {n}, reused - {n}
        elif k == 'READ' and n in reused:
            leftovers.add(n)
        elif k == 'insn':
            new = replayed if n == 'TTREPLAY' else sets(n, o)
            have, reused = have - new, reused | new
            if n in ('ret', 'jr', 'tail'):
                nxt = [len(code)]
            elif n == 'j':
                nxt = [labels[o[0]]]
            elif n[0] == 'b' and o[-1] in labels:
                nxt.append(labels[o[-1]])
        todo += [(j, frozenset(have), frozenset(reused)) for j in nxt]
    return out or frozenset(), leftovers


def mantissa(body):
    """GCC's code of one function with FND-035 repaired, or None if it does not have the fault. GCC writes a constant mantissa K as SFPSETMAN d, a, K, 1, and the chip puts
    K << 11 there. Here K goes through a register that the function does not use, as GCC itself does for a constant above 4095. SFPMOV with mode 0 changes only
    the lanes that are on, as the instruction it stands for does."""
    free = [f'L{i}' for i in range(7, -1, -1) if not re.search(rf'\bL{i}\b', body)]
    new, n = re.subn(r'^\tSFPSETMAN\t(L\d+), (L\d+), ([1-9]\d*), 1\b.*$',
                     lambda m: f'\tSFPLOADI\t{free[0]}, {m[3]}, 2\n\tSFPSETMAN\t{free[0]}, {m[2]}, 0, 0\n\tSFPMOV\t{m[1]}, {free[0]}, 0' if free else m[0], body, flags=re.M)
    return new if n and free else None


def reload(body):
    """GCC's code of one function with FND-041 and FND-055 repaired, or None if it does not have the fault. The function stores a register as F32 and goes on with the register,
    where the source loads the value again. Here it is loaded: behind the store, which makes denormals zero, and behind each call after it, which can have changed it."""
    store = re.findall(r'^\tSFPSTORE\t(L[0-7]), (\d+), 3, 7\b.*\n', body, re.M)
    if len(store) != 1 or re.search(r'^\tSFPLOAD\t', body, re.M):
        return None
    reg, at = store[0]
    load = f'\tSFPLOAD\t{reg}, {at}, 3, 7\n'
    before, line, after = re.split(r'(^\tSFPSTORE\t.*\n)', body, flags=re.M)
    return before + line + load + re.sub(r'^\tcall\t.*\n', lambda m: m[0] + load, after, flags=re.M)


REPAIRS = {'mantissa': mantissa, 'reload': reload}          # the names that gcc-faults.txt may use


def canary(tmp, source):
    """A function that stores one input over another. Built differently on each side, V3 must report it. If it does not, then the programs
    before it broke something, and agreement means nothing."""
    w = words([f'SFPSTORE L{source}, 0, 4, 7'], tmp)
    return '\t.text\n\t.align\t2\n\t.globl\tv2_canary\nv2_canary:\n' + ''.join(f'\t{x}\n' for x in w) + '\tret\n'


class Frame:
    """The program around a function."""

    def __init__(self, tmp):
        def one(*x):
            return words(list(x), tmp)
        # An address mode adds to the address after a load or store. Modes 0 to 6 add 2, 4, ... 14 rows, so that a wrong mode shows in the
        # results. Mode 7 adds nothing, which is what SFPI expects and V3's driver sets.
        self.load = one('TTSETRWC 0, 0, 0, 0, 0, 4', *[f'TTSETC16 {28 + m}, {2 * m + 2}' for m in range(7)], *[f'SFPLOAD L{i}, {2 * i}, 4, 7' for i in range(8)])
        self.save = one('TTSETRWC 0, 0, 0, 0, 0, 4', 'SFPSTORE L10, 64, 4, 7', 'SFPENCC 3, 10',
                        *[f'SFPSTORE L{i}, {66 + 2 * i}, 4, 7' for i in range(8)],
                        # By way of L0: a store that names L12 or above means something else to the chip.
                        *[x for i in range(11, 15) for x in (f'SFPMOV L0, L{i}, 2', f'SFPSTORE L0, {94 + 2 * (i - 11)}, 4, 7')])
        # Back to what V3's driver needs for the next program: no special lane settings, and address modes that add nothing. The driver
        # copies tiles with mode 3. Left at 8, it moved the inputs of every later program away, and all of them then agreed on nothing.
        self.done = one('SFPCONFIG 15, 0, 1', *[f'TTSETC16 {28 + m}, 0' for m in range(7)])
        self.put = {s: one(f'SFPSTORE L0, {2 * s}, 4, 7') for s in (41, 42, 43, 44, 45, 46, 51)}

    def program(self, include, func, args, undefined, buffers, step=2):
        """C++ text that is one assembly block. args: 32-bit words, or 'memory' for a pointer."""
        def lane(reg, slot):          # a general register into every lane of a slot
            return [f'slli t1, {reg}, 16', 'srli t1, t1, 16', 'li t2, 0x71020000', 'add t1, t1, t2', 'sw t1, 0(t0)',
                    f'srli t1, {reg}, 16', 'li t2, 0x71080000', 'add t1, t1, t2', 'sw t1, 0(t0)', *self.put[slot]]
        # No relaxation: Tenstorrent's linker crashes when it relaxes a reference to a private absolute symbol, such as IBUF's names below.
        c = ['.option norelax', f'.include "{include}"', '.text', '.align 2', '.globl program', '.type program, @function', 'program:', 'addi sp, sp, -64',
             'sw ra, 60(sp)', 'sw s0, 56(sp)'] + [f'sw {r}, {4 * i}(sp)' for i, r in enumerate(SAVED)]
        # Random numbers: the generator advances when an instruction takes one, not with time (VectorUnit.md, "PRNG"; HW saw the same first
        # number 800 and 4,000 cycles after a seed). So with a seed, a function gets the same numbers whatever ran before it. The last lane has
        # its seed after 800 cycles (HAZ-030), and the next write, by the next program, must be 1,800 cycles away (HAZ-031).
        c += [f'li t0, {SEED:#x}', f'li t1, {0x12345:#x}', 'sw t1, 0(t0)', f'li t0, {CLOCK:#x}', 'lw t1, 0(t0)', 'li t3, 2000',
              '1:', 'lw t2, 0(t0)', 'sub t2, t2, t1', 'bltu t2, t3, 1b']
        c += [f'li t0, {IBUF:#x}'] + [x for b in buffers for x in (f'la t1, {b}', 'sw t0, 0(t1)')]
        c += [f'li t0, {MEMORY:#x}'] + [x for i in range(4) for x in (f'li t1, {0x01020304 * (i + 1) ^ 0x80:#x}', f'sw t1, {4 * i}(t0)')]
        c += ['fence'] + self.load
        c += [f'li {r}, {0x1357000 + i}' for i, r in enumerate(SAVED)] + ['mv s0, sp']
        c += [f'li a{i}, {MEMORY if x == "memory" else x:#x}' for i, x in enumerate(args)] + [f'call {func}']
        # t3: zero if the function kept what it had to keep. Nothing else touches t3 to t5.
        c += ['mv t4, a0', 'mv t5, a1', 'xor t3, s0, sp', 'mv sp, s0']
        c += [x for i, r in enumerate(SAVED) for x in (f'li t1, {0x1357000 + i}', f'xor t1, t1, {r}', 'or t3, t3, t1')]
        c += ['fence', *self.save, f'li t0, {IBUF:#x}', *lane('t4', 41), *lane('t5', 42), f'li t6, {MEMORY:#x}']
        c += [x for i in range(4) for x in [f'lw t4, {4 * i}(t6)', *lane('t4', 43 + i)]] + lane('t3', 51) + self.done
        c += [f'lw {r}, {4 * i}(sp)' for i, r in enumerate(SAVED)] + ['lw s0, 56(sp)', 'lw ra, 60(sp)', 'addi sp, sp, 64', 'ret',
              '.size program, .-program']
        for u, is_call in undefined.items():
            if is_call:     # returns 4, 4 + step, ... and spoils every register that a call may spoil
                c += ['.align 2', f'{u}:', 'la t0, v2_calls', 'lw a0, 0(t0)', f'addi a0, a0, {step}', 'sw a0, 0(t0)'] + \
                     [f'li {r}, 0x5a5a5a5a' for r in ('t0 t1 t2 t3 t4 t5 t6 a1 a2 a3 a4 a5 a6 a7').split()] + ['ret']
            else:
                c += [f'.globl {u}', f'.set {u}, {MEMORY + 4 * VARS[u] if u in VARS else IBUF:#x}']
        if any(undefined.values()):
            c[c.index('program:') + 1:c.index('program:') + 1] = ['la t0, v2_calls', f'li t1, {4 - step}', 'sw t1, 0(t0)']
            c += ['.bss', '.align 2', 'v2_calls:', '.zero 4']
        return 'asm(' + '\n'.join(f'"{x}\\n"'.replace(f'"{include}"', f'\\"{include}\\"') for x in c) + ');\n'
