#!/usr/bin/env python3
"""Plants missing waits of every origin and checks what `kernels.py --judge` says of each.

  test_judge.py [--keep FOLDER]

Each case is a small C++ program with SFPMAD and then SFPSHFT2 reading its result (HAZ-011), or a vector instruction and then SEMGET (HAZ-059). A
macro named as the library's makes a hand-written instruction. A function in namespace sfpi makes one of the compiler, wherever its file lies: kernels.py sees only
where the instruction comes from, and GCC itself puts the wait into this pair (it forgets others: FND-038).
What it relies on: Tenstorrent's GCC for the programs and their debug information.
What a pass proves: hand-written pairs, listed places and pairs of unknown origin (line 0 in the line table) give exit code 0, the last with a line that says so. A pair of the compiler, a mixed one, one nobody can decide, an unreadable
program and an empty folder give 1, and only the first three say "compiler". Old results in the output folder are used only for the same question. A pair of the compiler is found behind a hand-written one, too.
A program is judged whatever its name, and each file that is not judged is named.
What it does not prove: that another compiler's debug information is as good. If it is worse, more pairs count as the compiler's, not fewer.
"""
import argparse, os, re, shutil, subprocess, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from table import ROOT, load
sys.path.insert(0, os.path.join(ROOT, 'tools', 'trace'))
import evidence

# LLVM gives code that it merged line 0. GNU's assembler writes no row for that line, so a case is built with this line, and then the table is changed.
MERGED_LINE = 1000000

GXX = '/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++'
OBJDUMP = '/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-objdump'
T = load()
WORD = {'MAD': T['SFPMAD'].encode(dict(vd=1, va=2, vb=3, vc=4)), 'SHFT2': T['SFPSHFT2'].encode(dict(vd=5, vc=1, mod1=3)),
        'NOP': T['SFPNOP'].encode({}), 'GET': T['SEMGET'].encode(dict(sem_sel=2)),
        'MVMUL': T['MVMUL'].encode({}), 'LOAD': T['SFPLOAD'].encode({})}
HEAD = '#define WORD(x) asm volatile (".ttinsn %0" :: "i" (x))\n' + ''.join(
    f'#define TTI_{m}() WORD({WORD[k]:#x}u)\n' for k, m in (('MAD', 'SFPMAD'), ('SHFT2', 'SFPSHFT2'), ('NOP', 'SFPNOP'), ('GET', 'SEMGET'), ('MVMUL', 'MVMUL'), ('LOAD', 'SFPLOAD'), ('MAD', 'SFP_MAD'))) + '''
#define INLINE [[gnu::always_inline]] inline
#define TENSIX_INST_BASE 0xffe40000u
#define PHYS_WR32(addr, data) do { *(volatile unsigned *)(addr) = data; } while (0)
#define STORE(data) PHYS_WR32(TENSIX_INST_BASE, data)
namespace sfpi {
INLINE void mad() { WORD(MAD_WORD); }
INLINE void shft2() { WORD(SHFT2_WORD); }
INLINE void load() { WORD(LOAD_WORD); }
INLINE void stored(unsigned word) { STORE(word); }
INLINE void merged_mad() {
MERGED(MAD_WORD);
}
struct vFloat { int x; };
template <int N> INLINE void mad_of() { WORD(MAD_WORD); }
}
namespace user {
template <class T> INLINE sfpi::vFloat returns(T) { TTI_SFPMAD(); return {}; }
template <class T> INLINE int argument(int) { TTI_SFPMAD(); return 0; }
INLINE void parameter(sfpi::vFloat) { TTI_SFPMAD(); }
struct converts { INLINE operator sfpi::vFloat() const { TTI_SFPMAD(); return {}; } };
}
template <unsigned long WaitRes> INLINE void _llk_packer_set_math_semaphore_() { TTI_SEMGET(); }
INLINE void other_release() { TTI_SEMGET(); }
INLINE void push(unsigned word) {
WORD(word);
}
[[gnu::noinline, gnu::unused]] static void begin() { WORD(REPLAY_WORD); }      // records one instruction, which its caller pushes
INLINE void op(unsigned word) { PHYS_WR32(TENSIX_INST_BASE, word); }
#define TT_OP_SFPMAD(x) x
#define TTI_SFPMAD_AND(x) x
extern "C" void _start() {
BODY
  for (;;);
}
'''.replace('MAD_WORD', f'{WORD["MAD"]:#x}u').replace('SHFT2_WORD', f'{WORD["SHFT2"]:#x}u').replace('LOAD_WORD', f'{WORD["LOAD"]:#x}u').replace('REPLAY_WORD', f'{T["REPLAY"].encode(dict(len=1, load_mode=1)):#x}u')

def slots(n, first, second):
    """n slots of the replay buffer, each recorded with one of two instructions, and all of them played: up to 6 slots the checker follows every way, with 12 it takes the
    contents of each slot on its own. In the two slots in the middle one of the two is `first` and `second`."""
    word = lambda *f: f'{T["REPLAY"].encode(dict(zip(("start_idx", "len", "execute_while_loading", "load_mode"), f))):#x}u'
    pairs = [(f'WORD({T["INCRWC"].encode({}):#x}u);', f'WORD({T["INCRWC"].encode(dict(rwc_a=1)):#x}u);')] * (n // 2 - 1)
    pairs += [(first, 'TTI_SFPNOP();'), ('TTI_SFPNOP();', second), *pairs]
    return ('unsigned any; asm volatile ("" : "=r" (any));\n' + '\n'.join(f'if (any >> {i} & 1) {{ WORD({word(i, 1, 0, 1)}); {x} }} else {{ WORD({word(i, 1, 0, 1)}); {y} }}' for i, (x, y) in enumerate(pairs))
            + f'\nWORD({word(0, n, 0, 0)});')


def unplayed(first, second):
    """A recording of two instructions that is not executed at once, and no REPLAY."""
    return f'WORD({T["REPLAY"].encode(dict(start_idx=0, len=2, execute_while_loading=0, load_mode=1)):#x}u);\n{first}\n{second}'


# name: statements, one a line; debug information; exit code; text the output must have; text it must not have
CASES = {
    'hand-written, spelled with an underscore': ('TTI_SFP_MAD();\nTTI_SFPSHFT2();', True, 0, 'HAZ-011 hand-written', "compiler's"),
    'hand-written': ('TTI_SFPMAD();\nTTI_SFPSHFT2();', True, 0, 'HAZ-011 hand-written', "compiler's"),
    'compiler': ('sfpi::mad();\nsfpi::shft2();', True, 1, "HAZ-011 counts as the compiler's", None),
    'compiler, with its wait': ('sfpi::mad();\nTTI_SFPNOP();\nsfpi::shft2();', True, 0, 'judge PASS', "compiler's"),
    'mixed, compiler first': ('sfpi::mad();\nTTI_SFPSHFT2();', True, 1, "HAZ-011 counts as the compiler's", None),
    'mixed, compiler second': ('TTI_SFPMAD();\nsfpi::shft2();', True, 1, "HAZ-011 counts as the compiler's", None),
    'undecided: no line numbers': ('TTI_SFPMAD();\nTTI_SFPSHFT2();', False, 1, '(undecided)', None),
    'undecided: a line without the macro': (f'WORD({WORD["MAD"]:#x}u);\nTTI_SFPSHFT2();', True, 1, '(undecided)', None),
    'undecided: a macro of another instruction': (f'TTI_SFPNOP(); WORD({WORD["MAD"]:#x}u);\nTTI_SFPSHFT2();', True, 1, '(undecided)', None),
    'hand-written, through a helper': (f'push(TT_OP_SFPMAD({WORD["MAD"]:#x}u));\nTTI_SFPSHFT2();', True, 0, 'HAZ-011 hand-written', "compiler's"),
    'undecided: a helper, and a line without the macro': (f'push({WORD["MAD"]:#x}u);\nTTI_SFPSHFT2();', True, 1, '(undecided)', None),
    # tt-lab pushes a word that a variable holds. The line of the store does not name the instruction, and says itself that the source stores it.
    'hand-written, a store of a variable': (f'unsigned word = {WORD["MAD"]:#x}u;\nPHYS_WR32(TENSIX_INST_BASE, word);\nTTI_SFPSHFT2();', True, 0, 'HAZ-011 hand-written', "compiler's"),
    'hand-written, a store in a helper': (f'op({WORD["MAD"]:#x}u);\nop({WORD["SHFT2"]:#x}u);', True, 0, 'HAZ-011 hand-written', "compiler's"),
    'compiler, a store beside one of the source': (f'PHYS_WR32(TENSIX_INST_BASE, {WORD["NOP"]:#x}u); sfpi::stored({WORD["MAD"]:#x}u);\nTTI_SFPSHFT2();', True, 1, "HAZ-011 counts as the compiler's", None),
    'undecided: a store beside one of the source': (f'PHYS_WR32(TENSIX_INST_BASE, {WORD["NOP"]:#x}u); STORE({WORD["MAD"]:#x}u);\nTTI_SFPSHFT2();', True, 1, '(undecided)', None),
    'undecided: no store, beside one of the source': (f'PHYS_WR32(TENSIX_INST_BASE, {WORD["NOP"]:#x}u); WORD({WORD["MAD"]:#x}u);\nTTI_SFPSHFT2();', True, 1, '(undecided)', None),
    'undecided: a store of the source without lines': (f'op({WORD["MAD"]:#x}u);\nop({WORD["SHFT2"]:#x}u);', False, 1, '(undecided)', None),
    'both in one program': (f'op({WORD["MAD"]:#x}u);\nop({WORD["SHFT2"]:#x}u);\nTTI_SFPNOP();\nsfpi::mad();\nsfpi::shft2();', True, 1, "HAZ-011 counts as the compiler's, 1 times", None),
    'compiler, on a line with the macro': ('TTI_SFPMAD_AND(sfpi::mad());\nTTI_SFPSHFT2();', True, 1, "HAZ-011 counts as the compiler's", None),
    # The debug information names a template with its return type in front, so a name can begin with sfpi:: and be the user's, or not begin with it and be SFPI's.
    'compiler, in a template with a return type': ('sfpi::mad_of<1>();\nTTI_SFPSHFT2();', True, 1, '(compiler), then', '(undecided)'),
    'compiler, in a template, on a line that names the instruction': ('sfpi::mad_of<1>(); if (0) TTI_SFPMAD();\nTTI_SFPSHFT2();', True, 1, "HAZ-011 counts as the compiler's", None),
    'hand-written, in a template that returns a type of sfpi': ('user::returns(0);\nTTI_SFPSHFT2();', True, 0, 'HAZ-011 hand-written', "compiler's"),
    'hand-written, a template argument of sfpi': ('user::argument<sfpi::vFloat>(0);\nTTI_SFPSHFT2();', True, 0, 'HAZ-011 hand-written', "compiler's"),
    'hand-written, a parameter of sfpi': ('user::parameter({});\nTTI_SFPSHFT2();', True, 0, 'HAZ-011 hand-written', "compiler's"),
    'hand-written, a conversion to a type of sfpi': ('(void)(sfpi::vFloat)user::converts();\nTTI_SFPSHFT2();', True, 0, 'HAZ-011 hand-written', "compiler's"),
    'line 0 and hand-written': (f'MERGED({WORD["MAD"]:#x}u);\nTTI_SFPSHFT2();', True, 0, 'HAZ-011 is of unknown origin', 'compiler'),
    'line 0 twice': (f'MERGED({WORD["MAD"]:#x}u);\nMERGED({WORD["SHFT2"]:#x}u);', True, 0, '1 missing waits of unknown origin', 'compiler'),
    'line 0 and the compiler': (f'MERGED({WORD["MAD"]:#x}u);\nsfpi::shft2();', True, 1, "HAZ-011 counts as the compiler's", 'unknown origin'),
    'line 0 and undecided': (f'MERGED({WORD["MAD"]:#x}u);\nWORD({WORD["SHFT2"]:#x}u);', True, 1, '(undecided)', 'unknown origin'),
    'line 0 in a function of sfpi': ('sfpi::merged_mad();\nTTI_SFPSHFT2();', True, 1, "HAZ-011 counts as the compiler's", 'unknown origin'),
    'behind a hand-written pair on the same path': ('TTI_MVMUL();\nTTI_SFPLOAD();\nsfpi::load();', True, 1, "HAZ-047 counts as the compiler's", None),
    'a second hand-written pair on the same path': ('TTI_MVMUL();\nTTI_SFPLOAD();\nTTI_SFPLOAD();', True, 0, 'HAZ-047 hand-written: ', "compiler's"),
    'the programmer starts the danger again': ('sfpi::mad();\nTTI_SFPNOP();\nTTI_SFPMAD();\nTTI_SEMGET();', True, 1, "HAZ-059 counts as the compiler's", None),
    'behind a listed place': ('sfpi::mad();\n_llk_packer_set_math_semaphore_<0>();\nother_release();', True, 1, "HAZ-059 counts as the compiler's", None),
    'mixed, at a listed place': ('sfpi::mad();\n_llk_packer_set_math_semaphore_<0>();', True, 0, "HAZ-059 mixed, 1 times: the programmer's", "compiler's"),
    'mixed, the same release elsewhere': ('sfpi::mad();\nother_release();', True, 1, "HAZ-059 counts as the compiler's", None),
    'a listed place excuses only its row': ('sfpi::mad();\nsfpi::shft2();\n_llk_packer_set_math_semaphore_<0>();', True, 1, "HAZ-011 counts as the compiler's", None),
    'the compiler, on a way that is shown': (slots(4, 'sfpi::mad();', 'sfpi::shft2();'), True, 1, "HAZ-011 counts as the compiler's, 1 times", 'one by one'),
    'the compiler, on a way that nobody has shown': (slots(12, 'sfpi::mad();', 'sfpi::shft2();'), True, 1, "HAZ-011 counts as the compiler's, contents taken one by one, 1 times", None),
    'hand-written, on a way that nobody has shown': (slots(12, 'TTI_SFPMAD();', 'TTI_SFPSHFT2();'), True, 0, 'judge PASS. 1 pairs on ways that nobody has shown (contents taken one by one), 0 of them', "compiler's"),
    'the compiler, in a recording that nothing plays': (unplayed('sfpi::mad();', 'sfpi::shft2();'), True, 1, "HAZ-011 counts as the compiler's, nothing is seen to play the recording, 1 times", None),
    'mixed, in a recording that nothing plays': (unplayed('TTI_SFPMAD();', 'sfpi::shft2();'), True, 1, 'judge FAIL. 1 pairs in recordings that nothing is seen to play, 1 of them', None),
    'hand-written, in a recording that nothing plays': (unplayed('TTI_SFPMAD();', 'TTI_SFPSHFT2();'), True, 0, 'judge PASS. 1 pairs in recordings that nothing is seen to play, 0 of them', "compiler's"),
    'the compiler, last in a recording that nothing plays': (unplayed('TTI_SFPNOP();', 'sfpi::mad();'), True, 1, "HAZ-001 counts as the compiler's, nothing is seen to play the recording", None),
    'hand-written, last in a recording that nothing plays': (unplayed('TTI_SFPNOP();', 'TTI_SFPMAD();'), True, 0, 'HAZ-001 has a neighbour that is not known', "compiler's"),
    'the compiler, with its wait, in a recording that nothing plays': (unplayed('sfpi::mad();', 'TTI_SFPNOP();'), True, 0, 'not judged: 0 instructions in 0 programs', "compiler's"),
    'a recording that goes on behind a return': ('begin();\nTTI_SFPNOP();', True, 1, 'judge: 1 places not followed behind a return', 'compiler'),
    'an instruction behind a branch that never goes there': ('asm volatile ("li t1, 1\\nli t2, 2\\nbeq t1, t2, 1f\\nj 2f\\n1: .ttinsn 0x02000000\\n2:" ::: "t1", "t2");', True, 0,
                                                              'behind a branch that never goes there', 'compiler'),
    'instructions that are never reached': ('asm volatile ("j .\\n.ttinsn 0x02000000\\n.ttinsn 0x02000000");', True, 0, 'not judged: 2 instructions in 1 programs', 'compiler'),
    'unreadable program': (None, True, 1, 'judge: not read', 'compiler'),
    'empty folder': ('', None, 1, 'judge: no program', 'compiler'),
}


def with_lines(text):
    """MERGED(word); is a WORD on MERGED_LINE. The lines behind it keep their true numbers."""
    out = []
    for l in text.split('\n'):
        if l.startswith('MERGED('):
            out += [f'#line {MERGED_LINE}', l.replace('MERGED', 'WORD'), f'#line {len(out) + 4}']
        else:
            out.append(l)
    return '\n'.join(out)


def sleb(value, size):
    """value in exactly `size` bytes."""
    return bytes((value >> 7 * i & 0x7f) | (0x80 if i < size - 1 else 0) for i in range(size))


def merge(elf):
    """Changes MERGED_LINE to 0 in the line table. Returns the number of places: each is a step to the line and one away from it."""
    text = subprocess.run([OBJDUMP, '--dwarf=rawline', elf], capture_output=True, text=True).stdout
    head = subprocess.run([OBJDUMP, '-h', elf], capture_output=True, text=True).stdout
    start = int(re.search(r'\.debug_line\s+\S+\s+\S+\s+\S+\s+(\S+)', head)[1], 16)
    data, n = bytearray(open(elf, 'rb').read()), 0
    for at, by, to in re.findall(r'\[0x([0-9a-f]+)\]\s+Advance Line by (-?\d+) to (\d+)', text):
        at, by, to = start + int(at, 16) + 1, int(by), int(to)
        if MERGED_LINE not in (to, to - by):
            continue
        size = next(i for i in range(9) if not data[at + i] & 0x80) + 1
        new = sleb(by - MERGED_LINE if to == MERGED_LINE else by + MERGED_LINE, size)
        assert data[at:at + size] == sleb(by, size)
        data[at:at + size] = new
        n += 1
    open(elf, 'wb').write(data)
    return n


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--keep')
    a = ap.parse_args()
    evidence.start('s1.test_judge', target='none')
    wrong = []
    with tempfile.TemporaryDirectory() as t:
        for i, (name, (body, debug, code, has, lacks)) in enumerate(CASES.items()):
            d = f'{a.keep or t}/{i}'
            os.makedirs(d + '/elf')
            elf = d + '/elf/trisc1.elf'
            if body is None:
                open(elf, 'w').write('not an ELF')
            elif body:
                open(d + '/case.cpp', 'w').write(with_lines(HEAD.replace('BODY', body)))
                r = subprocess.run([GXX, '-mcpu=tt-bh-tensix', '-O2', '-nostdlib', *['-g'] * debug, d + '/case.cpp', '-o', elf], capture_output=True, text=True)
                if r.returncode:
                    wrong.append(f'{name}: does not compile: {r.stderr[:300]}')
                    continue
                if name.startswith('line 0') and not merge(elf):
                    wrong.append(f'{name}: no line to change in the line table')
                    continue
            r = subprocess.run([sys.executable, os.path.join(ROOT, 'checks/hazards/kernels.py'), '--judge', '--jobs', '1', '--out', d + '/out', d + '/elf'], capture_output=True, text=True)
            text = r.stdout + r.stderr
            ok = r.returncode == code and has in text and (code == 0 or name in ('unreadable program', 'empty folder', 'a recording that goes on behind a return') or 'compiler' in text) and not (lacks and lacks in text)
            print(f"  {'ok   ' if ok else 'WRONG'} exit {r.returncode}  {name}")
            if not ok:
                wrong.append(f'{name}: exit {r.returncode}, expected {code} with "{has}"' + (f' and without "{lacks}"' if lacks else '') + f'\n{text}')
        # LLVM stores the word of a builtin with a run-time operand too, on the line of the builtin. Without the pass that waits, that pair has to be named, beside a store of
        # the source on the same line. With the pass there is none.
        clang = os.environ.get('LLVM_BUILD', '') + '/bin/clang++'
        both = f'PHYS_WR32(TENSIX_INST_BASE, {WORD["MVMUL"]:#x}u); __builtin_rvtt_sfpstore((volatile unsigned long *)TENSIX_INST_BASE, LOADED, *(volatile unsigned *)0x100, 0, 0, 0, 3);'
        load = '__builtin_rvtt_sfpload((volatile unsigned long *)TENSIX_INST_BASE, *(volatile unsigned *)0x100, 0, 0, 0, 3)'
        for i, (name, option, code) in enumerate((('without its wait', ['-mllvm', '-riscv-tt-insert-waits=false'], 1), ('with its wait', [], 0))):
            d = f'{a.keep or t}/clang-{i}'
            os.makedirs(d + '/elf')
            open(d + '/case.cpp', 'w').write(with_lines(HEAD.replace('BODY', both.replace('LOADED', load))))
            r = subprocess.run([clang, '--target=riscv32-unknown-elf', '-fuse-ld=lld', '-mcpu=tt-bh-tensix', '-O2', '-nostdlib', '-ffreestanding', '-g', *option, d + '/case.cpp', '-o', d + '/elf/trisc1.elf'],
                               capture_output=True, text=True)
            if not r.returncode:
                r = subprocess.run([sys.executable, os.path.join(ROOT, 'checks/hazards/kernels.py'), '--judge', '--jobs', '1', '--out', d + '/out', d + '/elf'], capture_output=True, text=True)
            text = r.stdout + r.stderr
            ok = r.returncode == code and ("HAZ-047 counts as the compiler's" in text) == bool(code) and 'judge' in text
            print(f"  {'ok   ' if ok else 'WRONG'} exit {r.returncode}  LLVM, a stored word of a builtin {name}")
            if not ok:
                wrong.append(f'LLVM {name}: exit {r.returncode}\n{text}')
        # Without a line table llvm-symbolizer writes "case.cpp:0" for a function of its own, as if the compiler had merged the line. Nobody can say whose that is, so it counts.
        d = f'{a.keep or t}/clang-no-lines'
        os.makedirs(d + '/elf')
        open(d + '/case.cpp', 'w').write(HEAD.replace('BODY', 'both();').replace('MERGED(', 'WORD(').replace('extern "C"', f'[[gnu::noinline]] static void both() {{ WORD({WORD["MAD"]:#x}u); WORD({WORD["SHFT2"]:#x}u); }}\nextern "C"'))
        r = subprocess.run([clang, '--target=riscv32-unknown-elf', '-fuse-ld=lld', '-mcpu=tt-bh-tensix', '-O2', '-nostdlib', '-ffreestanding', d + '/case.cpp', '-o', d + '/elf/trisc1.elf'], capture_output=True, text=True)
        if not r.returncode:
            r = subprocess.run([sys.executable, os.path.join(ROOT, 'checks/hazards/kernels.py'), '--judge', '--jobs', '1', '--out', d + '/out', d + '/elf'], capture_output=True, text=True)
        ok = r.returncode == 1 and "HAZ-011 counts as the compiler's" in r.stdout and 'unknown origin' not in r.stdout
        print(f"  {'ok   ' if ok else 'WRONG'} exit {r.returncode}  LLVM, no line table")
        if not ok:
            wrong.append(f'LLVM, no line table: exit {r.returncode}\n{r.stdout}{r.stderr}')
        # A second run in the same folder uses the old results only for the same question. The pair of the compiler has to be found again after
        # each change: of the table, which made a place excused, and of the program. A copy of the checker, so that its own files stay.
        d, copy = f'{a.keep or t}/again', f'{a.keep or t}/copy'
        os.makedirs(d + '/elf')
        for f in 'checks/hazards', 'spec':
            shutil.copytree(os.path.join(ROOT, f), f'{copy}/{f}')
        def build(body):
            open(d + '/case.cpp', 'w').write(with_lines(HEAD.replace('BODY', body)))
            subprocess.run([GXX, '-mcpu=tt-bh-tensix', '-O2', '-nostdlib', '-g', d + '/case.cpp', '-o', d + '/elf/trisc1.elf'], check=True)
            shutil.copy(d + '/elf/trisc1.elf', d + '/elf/trisc2.elf')
            open(d + '/elf/trisc2.elf', 'ab').write(b'another')       # a second program with the same pairs
        def table(old, new):
            text = open(copy + '/spec/hazards.md').read()
            assert old in text
            open(copy + '/spec/hazards.md', 'w').write(text.replace(old, new, 1))
        HEADING, ROW = '|---|---|---|\n| `_llk_packer', '|---|---|---|\n| `mad` | HAZ-011 | a reason |\n| `_llk_packer'
        for name, change, code, reused in (
                ('first run', lambda: build('sfpi::mad();\nsfpi::shft2();'), 1, None), ('nothing has changed', lambda: None, 1, True), ('the table has changed', lambda: table(HEADING, ROW), 0, False),
                ('the table is as before', lambda: table(ROW, HEADING), 1, False), ('the program has changed', lambda: build('sfpi::mad();\nTTI_SFPNOP();\nsfpi::shft2();'), 0, False),
                ('the checker has changed', lambda: open(copy + '/checks/hazards/rules.py', 'a').write('\n'), 0, False)):
            change()
            r = subprocess.run([sys.executable, copy + '/checks/hazards/kernels.py', '--judge', '--jobs', '1', '--out', d + '/out', d + '/elf'], capture_output=True, text=True)
            ok = r.returncode == code and (reused is None or ('are not used' in r.stdout) != reused)
            print(f"  {'ok   ' if ok else 'WRONG'} exit {r.returncode}  the same folder again: {name}")
            if not ok:
                wrong.append(f'the same folder again, {name}: exit {r.returncode}\n{r.stdout}{r.stderr}')
        # Without its source file a hand-written pair cannot be told from the compiler's. It counts, and the line that names the file says why.
        d = f'{a.keep or t}/source'
        os.makedirs(d + '/elf')
        open(d + '/case.cpp', 'w').write(with_lines(HEAD.replace('BODY', 'TTI_SFPMAD();\nTTI_SFPSHFT2();')))
        subprocess.run([GXX, '-mcpu=tt-bh-tensix', '-O2', '-nostdlib', '-g', d + '/case.cpp', '-o', d + '/elf/trisc1.elf'], check=True)
        for name, change, code, has, lacks in (('the source is there', lambda: None, 0, 'judge PASS', 'source files are not there'),
                                               ('the source is gone', lambda: os.remove(d + '/case.cpp'), 1, '1 source files are not there', 'judge PASS')):
            change()
            r = subprocess.run([sys.executable, os.path.join(ROOT, 'checks/hazards/kernels.py'), '--judge', '--jobs', '1', '--out', d + '/out', d + '/elf'], capture_output=True, text=True)
            ok = r.returncode == code and has in r.stdout and lacks not in r.stdout
            print(f"  {'ok   ' if ok else 'WRONG'} exit {r.returncode}  {name}")
            if not ok:
                wrong.append(f'{name}: exit {r.returncode}\n{r.stdout}{r.stderr}')
        # SFPI's headers lie in a folder with any name, as V5's copies do, and can be gone when the program is read. Whose an instruction in them is does not change by that.
        d = f'{a.keep or t}/headers'
        os.makedirs(d + '/elf')
        os.makedirs(d + '/tc-1/include')
        open(d + '/tc-1/include/lib.h', 'w').write(f'namespace sfpi {{\ntemplate <int N> [[gnu::always_inline]] inline void of_header() {{\nasm volatile (".ttinsn %0" :: "i" ({WORD["MAD"]:#x}u));\n}}\n}}\n')
        open(d + '/case.cpp', 'w').write(with_lines('#include "tc-1/include/lib.h"\n' + HEAD.replace('BODY', 'sfpi::of_header<1>(); if (0) TTI_SFPMAD();\nTTI_SFPSHFT2();')))
        subprocess.run([GXX, '-mcpu=tt-bh-tensix', '-O2', '-nostdlib', '-g', d + '/case.cpp', '-o', d + '/elf/trisc1.elf'], check=True)
        for name, change in ('SFPI\'s headers in a folder with another name', lambda: None), ('the folder of the headers is gone', lambda: shutil.rmtree(d + '/tc-1')):
            change()
            r = subprocess.run([sys.executable, os.path.join(ROOT, 'checks/hazards/kernels.py'), '--judge', '--jobs', '1', '--out', f'{d}/out-{len(name)}', d + '/elf'], capture_output=True, text=True)
            ok = r.returncode == 1 and "HAZ-011 counts as the compiler's" in r.stdout and '(compiler), then' in r.stdout and 'source files are not there' not in r.stdout
            print(f"  {'ok   ' if ok else 'WRONG'} exit {r.returncode}  {name}")
            if not ok:
                wrong.append(f'{name}: exit {r.returncode}\n{r.stdout}{r.stderr}')
        # A run that stands still ends, says what it waited for, and is no missing wait.
        def many(path):
            """A program that takes the checker many times as long as --stuck allows."""
            open(d + '/case.s', 'w').write('.globl _start\n_start:\n.rept 30000\nsfpmad L1,L2,L3,L4,0\nsfpnop\n.endr\nret\n')
            subprocess.run([GXX, '-mcpu=tt-bh-tensix', '-nostdlib', d + '/case.s', '-o', path], check=True)
        for name, make in (('stands still while it reads', os.mkfifo), ('stands still while it checks', many)):
            d = f'{a.keep or t}/{name.split()[-1]}'
            os.makedirs(d + '/elf')
            make(d + '/elf/trisc1.elf')
            r = subprocess.run([sys.executable, os.path.join(ROOT, 'checks/hazards/kernels.py'), '--judge', '--stuck', '0.2', '--out', d + '/out', d + '/elf'],
                               capture_output=True, text=True, timeout=60)
            ok = r.returncode == 1 and 'STUCK: nothing finished' in r.stdout and 'trisc1.elf' in r.stdout and 'compiler' not in r.stdout
            print(f"  {'ok   ' if ok else 'WRONG'} exit {r.returncode}  {name}")
            if not ok:
                wrong.append(f'{name}: exit {r.returncode}\n{r.stdout}{r.stderr}')
        # A program that needs more memory than one may have is named, and the others are judged. It is no missing wait. With the memory it is read, also in the same folder,
        # and also if its first share is too small.
        d = f'{a.keep or t}/memory'
        os.makedirs(d + '/elf/large')
        os.makedirs(d + '/elf/small')
        open(d + '/case.s', 'w').write('.globl _start\n_start:\n.rept 20000\nsfpmad L1,L2,L3,L4,0\nsfpnop\n.endr\nret\n')
        subprocess.run([GXX, '-mcpu=tt-bh-tensix', '-nostdlib', '-g', d + '/case.s', '-o', d + '/elf/large/trisc1.elf'], check=True)
        open(d + '/case.cpp', 'w').write(with_lines(HEAD.replace('BODY', 'TTI_SFPMAD();\nTTI_SFPSHFT2();')))
        subprocess.run([GXX, '-mcpu=tt-bh-tensix', '-O2', '-nostdlib', '-g', d + '/case.cpp', '-o', d + '/elf/small/trisc1.elf'], check=True)
        for name, options, code, has in (('needs more memory than one may have', ['--most', '0.02'], 1, 'large/trisc1.elf: needs more than 0.02 GB'),
                                         ('the same folder again, with more memory', ['--mem', '2'], 0, '0 not read'),
                                         ('fits in only when others have finished', ['--mem', '1', '--jobs', '50', '--out', d + '/new'], 0, '0 not read')):
            r = subprocess.run([sys.executable, os.path.join(ROOT, 'checks/hazards/kernels.py'), '--judge', '--jobs', '2', '--out', d + '/out', *options, d + '/elf'], capture_output=True, text=True)
            ok = r.returncode == code and has in r.stdout and 'HAZ-011 hand-written' in r.stdout and 'compiler' not in r.stdout
            print(f"  {'ok   ' if ok else 'WRONG'} exit {r.returncode}  {name}")
            if not ok:
                wrong.append(f'{name}: exit {r.returncode}\n{r.stdout}{r.stderr}')
        # No file is left out without a word. The name says nothing about whether a program pushes Tensix instructions: tt-lab's brisc does.
        d = f'{a.keep or t}/names'
        os.makedirs(d + '/clean')
        def built(name, body, *options):
            os.makedirs(os.path.dirname(f'{d}/{name}'), exist_ok=True)
            open(d + '/case.cpp', 'w').write(with_lines(HEAD.replace('BODY', body)))
            subprocess.run([GXX, '-mcpu=tt-bh-tensix', '-O2', '-nostdlib', '-g', *options, d + '/case.cpp', '-o', f'{d}/{name}'], check=True)
        for name in 'brisc/brisc.elf', 'other/firmware':
            built(name, 'sfpi::mad();\nsfpi::shft2();')
        built('clean/trisc0.elf', 'TTI_SFPNOP();')
        built('object/trisc1.elf', 'TTI_SFPNOP();', '-c')
        for name in 'beside', 'link', 'limit':
            shutil.copytree(d + '/clean', f'{d}/{name}')
        built('beside/part.o', 'TTI_SFPNOP();', '-c')
        open(d + '/beside/build.log', 'w').write('text')
        os.symlink(d + '/brisc', d + '/link/more')
        built('limit/trisc1.elf', 'TTI_SFPNOP();\nTTI_SFPNOP();')
        guilty, passed = "HAZ-011 counts as the compiler's", 'judge PASS'
        for name, where, options, code, has in (
                ('a program of brisc', 'brisc', [], 1, [guilty, 'brisc/brisc.elf']), ('a program with another name', 'other', [], 1, [guilty, 'other/firmware']),
                ('a program named itself', 'brisc/brisc.elf', [], 1, [guilty]), ('a folder that is not there', 'nowhere', [], 1, ['judge: not read', 'nowhere: No such file']),
                ('an object file named as a program', 'object', [], 1, ['judge: not read', 'object/trisc1.elf: no linked RISC-V program']),
                ('other files beside a program', 'beside', [], 0, [passed, '2 files not judged', 'build.log: no ELF file', 'part.o: no linked RISC-V program']),
                ('a link to a folder', 'link', [], 0, [passed, '1 files not judged', 'link/more: ']),
                ('--limit leaves a program out', 'limit', ['--limit', '1'], 0, [passed, '1 files not judged', 'left out by --limit'])):
            r = subprocess.run([sys.executable, os.path.join(ROOT, 'checks/hazards/kernels.py'), '--judge', '--jobs', '1', '--out', f'{d}/out-{name}', *options, f'{d}/{where}'], capture_output=True, text=True)
            ok = r.returncode == code and all(h in r.stdout for h in has)
            print(f"  {'ok   ' if ok else 'WRONG'} exit {r.returncode}  {name}")
            if not ok:
                wrong.append(f'{name}: exit {r.returncode}, expected {code} with {has}\n{r.stdout}{r.stderr}')
    for w in wrong:
        print(w)
    print(f'test_judge: {len(CASES) + 26} cases, {len(wrong)} wrong')
    print('test_judge FAIL' if wrong else 'test_judge PASS')
    evidence.write('s1.test_judge', target='none', ids={'HAZ-011', 'HAZ-047', 'HAZ-059'}, failures=wrong, compilers={'reference': (GXX, None)}, counts={'cases': len(CASES) + 26},
                   notes='Shows whose a missing wait is taken to be, not that the hazard is real.')
    sys.exit(bool(wrong))
