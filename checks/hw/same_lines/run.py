#!/usr/bin/env python3
"""The pairs of HAZ-083 and HAZ-084 that Inkling's kernels have in GCC's build and in LLVM's, from the same two source lines: does the card ever show the old value?

  run.py [--card] [--tries 20000]     On the card: checks/hw/card run --name same-lines --kind v3 -- checks/hw/same_lines/run.py --card --tries 1000000

Each pair has the real operands, and stands once with nothing between and once with as many Tensix instructions between as in the closest place of any program (NOPs here, which
wait for nothing). The two SETDMAREG functions of llk_pack_common.h and the
address step of llk_unpack_AB_matmul.h run as a whole too, with their own instructions between. That step has RDCFG and then WRCFG of one register, which is wrong with nothing between. The thread issues the pair that has it in the kernels: unpack for HAZ-083, pack for HAZ-084.
same_lines.h says how.
A pause of changing length before each try keeps the tries from running in step with the helpers. --seed chooses the lengths. Records before 28 December 2026, 19:00 UTC, are without it.
Two planted pairs are known to be wrong with nothing between, in the same run: MULDMAREG before WRCFG, and RDCFG before WRCFG,
each on both threads.
A pair whose configuration word does not hold the bits that the pair changes cannot be seen in it. That is said apart from "wrong" and is a failure as well.
What a pass proves: the planted pairs were seen wrong, and the kernels' pairs were never wrong in the tries that it names. What it does not prove: that they cannot be, that the
next chip is the same, or anything about another pair of these rows.
It also asks the card which bits each of these configuration words holds, and prints beside them the bits that cfg_defines.h names. gate_compare.py uses both.
Covers: HAZ-083 HAZ-084
"""
import argparse, collections, functools, os, re, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../../..')
sys.path[:0] = [f'{HERE}/..', f'{ROOT}/tools/trace']
import evidence, results

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--card', action='store_true')
ap.add_argument('--tries', type=int, default=20000)
ap.add_argument('--seed', type=int, default=1, help='of the pauses before each try')
ap.add_argument('--engine', action='store_true', help="the pairs of the user's engine instead, on the unpack thread. For the card: the simulator cannot show these words")
ap.add_argument('--only', help='names of programs, with commas')
a = ap.parse_args()
target = 'card' if a.card else 'simulator'
TRIES = a.tries if a.card else 20


def pair(words, registers, before, first, second, gap, check, length, lets_go='false'):
    return f'''#define CONFIG_WORDS {words}
#define GENERAL_REGISTERS {registers}
#include "{HERE}/same_lines.h"
struct P {{
    static constexpr bool LETS_GO = {lets_go};
    [[gnu::noinline]] static void before(int i) {{      // 16 copies of this and of check do not fit. Neither stands between the two halves
         {before} }}
    template <int GAP> static constexpr int length() {{ return {length}; }}
    template <int GAP, bool HELD> INLINE void issue() {{ {first} {gap} {second} }}
    [[gnu::noinline]] static void check(Seen &s, int i) {{ {check} }}
}};
CASES(P)
'''


def rdcfg(word, step, tail='TTI_ADDDMAREG(0, 12, 12, {step});'):
    """RDCFG 12, word and then ADDDMAREG 12, 12, step: llk_unpack_AB_matmul.h:79 and its neighbours."""
    word = f'W({word:#x})'
    return pair(word, f'12, {step}', f'word_set<{word}>(0x10000 + (i & 0xffff)); gpr(12, 0x40000000 + i); gpr({step}, 3);', f'TTI_RDCFG(12, {word});', tail.format(step=step),
                '', f'judge(s, ckernel::regfile[12], 0x10003 + (i & 0xffff), 0x40000003 + i);', '2')


def setdmareg(value, half, word, between):
    """SETDMAREG of one half of a register and then WRCFG: llk_pack_common.h:248-268, 283-293. The other half keeps what it had."""
    r, low = half // 2, half % 2 == 0
    want = f'(old(i) & 0xffff0000) | {value}' if low else f'(old(i) & 0xffff) | {value}u << 16'
    word = f'W({word:#x})'
    return pair(word, r, f'gpr({r}, old(i)); word_set<{word}>(0x3c3c3c3c);', f'TTI_SETDMAREG({value >> 14}, {value & 0x3fff}, 0, {half});', f'TTI_WRCFG({r}, 0, {word}); TTI_NOP;',
                f'if constexpr (GAP) {{ gap<{between}>(); }}', f'judge_word<{word}>(s, {want}, old(i));', f'3 + GAP * {between}').replace(
        'struct P {', '// Never the value that the pair writes: both halves are odd multiples of 0x101 below 0x4000\nINLINE unsigned old(int i) { unsigned h = 0x101 * (2 * (i & 15) + 1); return h << 16 | h; }\nstruct P {')


def function(first, second, words, wanted):
    """A whole function of llk_pack_common.h. RMWCIB1 of the row count is what cfg_reg_rmw_tensix<PACK_COUNTERS_SEC0_pack_reads_per_xy_plane_RMW> issues, pushed by a store."""
    check, words = ' '.join(f'judge_word<W({w})>(s, {v}, {o});' for w, v, o in wanted), ', '.join(f'W({w})' for w in words.split(', '))
    n = first.count('TTI_') + second.count('TTI_') + 1
    return pair(f'PACK_COUNTERS_SEC0_pack_reads_per_xy_plane_ADDR32, {words}', '28, 29, 30', f'gpr(28, 0x21212121); gpr(29, 0x23232323); gpr(30, 0x25252525); ' + ' '.join(f'word_set<{w}>(0x3c3c3c3c);' for w in words.split(', ')),
                first, second, 'if constexpr (HELD) { pause<7>(); let_go(); } static volatile unsigned rows = 16; ckernel::cfg_reg_rmw_tensix<PACK_COUNTERS_SEC0_pack_reads_per_xy_plane_RMW>(rows);', check, str(n), 'true')


STALL = 'TTI_STALLWAIT(ckernel::p_stall::STALL_CFG, ckernel::p_stall::PACK);'
STALL_THCON, ADD = 'TTI_STALLWAIT(ckernel::p_stall::STALL_CFG, ckernel::p_stall::THCON);', 'TTI_ADDDMAREG(0, 12, 12, {step}); '
MATMUL = (0x4c, 36), (0x4d, 36), (0x7c, 18), (0x7d, 18)


def matmul(word, step, between, added=0):
    """RDCFG 12, word, something, and WRCFG back to the same word: llk_unpack_AB_matmul.h:79-82 and 109-112. The register holds another number before, so an early WRCFG shows."""
    return pair(f'W({word:#x})', f'12, {step}', f'word_set<W({word:#x})>(0x10000 + (i & 0xffff)); gpr(12, 0x40000000 + i); gpr({step}, 3);', f'TTI_RDCFG(12, W({word:#x})); ' + between.format(step=step),
                f'TTI_WRCFG(12, 0, W({word:#x})); TTI_NOP;', '', f'judge_word<W({word:#x})>(s, {0x10000 + added:#x} + (i & 0xffff), 0x40000000 + i);', str(3 + between.count('TTI_')))


SETS = (0, 0x38, 0x18, 6), (0, 0x39, 0x18, 2), (1, 0x3c, 0x19, 5), (0xaa, 0x39, 0x18, 5), (0x5555, 0x3a, 0x15, 5), (0x5555, 0x3b, 0x15, 4), (0xffff, 0x38, 0x18, 3), (0, 0x39, 0x19, 3), (0xffff, 0x38, 0x19, 3)
PROGRAMS = {      # name: (row, what stands there, instructions between in the kernels, source)
    **{f'a083_{w:x}': ('HAZ-083', f'RDCFG 12, {w:#x} -> ADDDMAREG 12, 12, {s}', 0, rdcfg(w, s)) for w, s in ((0x4c, 0x24), (0x4d, 0x24), (0x7c, 0x12), (0x7d, 0x12))},
    **{f'b084_{i}': ('HAZ-084', f'SETDMAREG {v:#x}, {h:#x} -> WRCFG {h // 2}, {w:#x}', n, setdmareg(v, h, w, n))
       for i, (v, h, w, n) in enumerate(SETS)},
    **{f'd083_{w:x}': ('HAZ-083', f'RDCFG 12, {w:#x}; ADDDMAREG; STALLWAIT; WRCFG 12, {w:#x}: matmul', 'its own', matmul(w, s, ADD + STALL_THCON, 3)) for w, s in MATMUL},
    'c084_config': ('HAZ-084', '_llk_pack_reduce_mask_config_ as a whole', 'its own', function(
        'TTI_SETDMAREG(0, 0, 0, 0x38); TTI_SETDMAREG(0, 0xaa, 0, 0x39); TTI_SETDMAREG(0, 1, 0, 0x3c); TTI_SETDMAREG(1, 0x1555, 0, 0x3a); TTI_SETDMAREG(1, 0x1555, 0, 0x3b); ' + STALL,
        'TTI_WRCFG(28, 0, W(0x18)); TTI_WRCFG(30, 0, W(0x19)); TTI_WRCFG(29, 0, W(0x15)); TTI_NOP; TTI_NOP;', '0x18, 0x19, 0x15',
        ((0x18, '0x00aa0000u', '0x21212121u'), (0x19, '0x25250001u', '0x25252525u'), (0x15, '0x55555555u', '0x23232323u')))),
    'c084_clear': ('HAZ-084', '_llk_pack_reduce_mask_clear_ as a whole', 'its own', function(
        'TTI_SETDMAREG(3, 0x3fff, 0, 0x38); TTI_SETDMAREG(0, 0, 0, 0x39); ' + STALL, 'TTI_WRCFG(28, 0, W(0x18)); TTI_WRCFG(28, 0, W(0x19)); TTI_NOP; TTI_NOP;', '0x18, 0x19',
        ((0x18, '0xffffu', '0x21212121u'), (0x19, '0xffffu', '0x21212121u')))),
}
# The two instructions of each pair as words, for the rule in ../gate_compare.py that lets a measured pair pass. The compiler checks them against the text
def words(n):
    if n[0] == 'a':
        w, r = int(n[5:], 16), 0x24 if '_4' in n else 0x12
        return (f'TT_OP_RDCFG(12, {w:#x})', 0xb10c0000 | w), (f'TT_OP_ADDDMAREG(0, 12, 12, {r:#x})', 0x5800c300 | r)
    if n[0] in 'be':
        v, h, w, *_ = SETS[int(n[5:])] if n[0] == 'b' else ENGINE[n]
        return (f'TT_OP_SETDMAREG({v >> 14}, {v & 0x3fff}, 0, {h:#x})', 0x45000000 | v << 8 | h), (f'TT_OP_WRCFG({h // 2}, 0, {w:#x})', 0xb0000000 | h // 2 << 16 | w)
    return ()


# What protects RDCFG and then WRCFG in matmul? The pair itself is wrong with nothing between, so these two are asked and not required
# The pairs of tt-lab's engine, the closest ones of trisc0_pf in the build with GCC 7.76.0: set_dma_reg and unpack_cfg (src/trisc_mm.cpp:33-34, 128), trisc_gdn.h:62-63, trisc_moe.h:47-48.
# The unpack thread writes one half of register 0, and WRCFG stands right behind it. value, half, word
ENGINE = {f'e084_{i}': (v, h, w) for i, (v, h, w) in enumerate((
    (64, 1, 0x40), (16, 1, 0x40), (12, 1, 0x41), (0, 1, 0x41), (64, 1, 0x41), (16, 1, 0x41), (128, 1, 0x41), (2, 1, 0x41), (8, 1, 0x41), (0, 1, 0x48), (0, 1, 0x49), (64, 1, 0x56), (16, 1, 0x56),
    (8360, 1, 1), (8328, 1, 1), (8364, 1, 1), (8362, 1, 1), (512, 1, 0x70), (0, 1, 0x78), (16, 0, 0x71), (21, 0, 0x70)))}
ASKED = {'q083_add': ('HAZ-083', 'asked: RDCFG 12, 0x4d; ADDDMAREG; WRCFG 12, 0x4d', 1, matmul(0x4d, 36, ADD, 3)),
         'q083_stall': ('HAZ-083', 'asked: RDCFG 12, 0x4d; STALLWAIT for THCON; WRCFG 12, 0x4d', 1, matmul(0x4d, 36, STALL_THCON))}
PLANTED = {
    'p083': ('HAZ-083', 'planted: RDCFG 12, 0x4c -> WRCFG 12, 0x4d', 0, pair('0x4c, 0x4d', '12', 'word_set<0x4c>(0x10000 + (i & 0xffff)); gpr(12, 0x40000000 + i);', 'TTI_RDCFG(12, 0x4c);', 'TTI_WRCFG(12, 0, 0x4d); TTI_NOP;', '',
                                                                              'judge_word<0x4d>(s, 0x10000 + (i & 0xffff), 0x40000000 + i);', '3')),
    'p084': ('HAZ-084', 'planted: MULDMAREG 12, 13, 13 -> WRCFG 12, 0x4d', 0, pair('0x4d', '12, 13', 'gpr(12, 0x40000000 + i); gpr(13, 3 + (i & 0xff));', 'TTI_MULDMAREG(0, 12, 13, 13);', 'TTI_WRCFG(12, 0, 0x4d); TTI_NOP;', '',
                                                                                'judge_word<0x4d>(s, (3 + (i & 0xff)) * (3 + (i & 0xff)), 0x40000000 + i);', '3')),
}
if a.engine:
    PROGRAMS, ASKED = {n: ('HAZ-084', f'tt-lab: SETDMAREG {v:#x}, {h} -> WRCFG 0, {w:#x}', 0, setdmareg(v, h, w, 1)) for n, (v, h, w) in ENGINE.items()}, {}
if a.only:
    PROGRAMS, PLANTED, ASKED = ({n: x for n, x in d.items() if n in a.only.split(',')} for d in (PROGRAMS, PLANTED, ASKED))
evidence.start('same_lines', target=target)
UNPACK, PACK = 0, 2
ALL = {**PROGRAMS, **ASKED, **PLANTED}
ISSUERS = {UNPACK: 'unpack', PACK: 'pack'}
RUNS = [(n, {'HAZ-083': UNPACK, 'HAZ-084': PACK}[x[0]] if n not in ENGINE else UNPACK) for n, x in {**PROGRAMS, **ASKED}.items()] + [(n, t) for n in PLANTED for t in ISSUERS]
# The math thread helps, and then puts the words that the issuing thread wrote into the result vectors
HAND_OVER = f'''#include "{HERE}/../contention/help.h"
#include "{HERE}/../hazards/v3.h"
#define RESULT(c) (0x30100 + 4 * (c))
void program() {{
    await_start(1);
    help(1);
    for (int c = 0; c < 21; c++) {{ ckernel::invalidate_data_cache(); dst_reg[32 + c].mode<DataLayout::I32>() = vInt(int(ckernel::load_blocking(reinterpret_cast<volatile std::uint32_t *>(RESULT(c))))); }}
}}
'''
TILE = '                L1_ADDRESS(V3_IN + t * TILE_BYTES), RAW, RAW);\n        }\n'
WAIT = '        _llk_packer_wait_for_math_done_();\n'
W = tempfile.mkdtemp(prefix='same-lines-', dir=os.environ['OUT'])
got, fail = {}, []
for n, thread in RUNS:
    d = f'{W}/{n}.{thread}'
    os.makedirs(f'{d}/programs')
    with open(f'{d}/pair.h', 'w') as f:
        f.write(f'#define ISSUER {thread}\n#define SAME_LINES_TRIES {TRIES}\n#define PAUSE_SEED {a.seed}u\n#define HELP_HERE() (await_start(COMPILE_FOR_TRISC), help(COMPILE_FOR_TRISC))\n#include "{HERE}/../contention/help.h"\n#if COMPILE_FOR_TRISC == ISSUER\n{ALL[n][3]}' + ''.join(f'static_assert({t} == {x:#x});\n' for t, x in words(n)) + '#endif\n')
    with open(f'{d}/programs/{n}.cc', 'w') as f:
        f.write(HAND_OVER)
    v3 = results.mirror(f'{d}/mirror', {
        '#include "layout.h"\n': f'#include "layout.h"\n#include "{d}/pair.h"\n', TILE: TILE + '        HELP_HERE();\n',
        WAIT: '        HELP_HERE();\n' + WAIT})
    g, missing = results.run(f'{d}/programs', target, d, v3=v3)
    got.update({(n, thread, side): x for (_, side), x in g.items()})
    fail += [f'{n} on {ISSUERS[thread]}, {side}: {why[:400]}' for (_, side), why in missing.items()]
HEADER = '/opt/venv/lib/python3.10/site-packages/ttnn/tt_metal/hw/inc/internal/tt-1xx/blackhole/cfg_defines.h'
def by_header(word):
    """The bits of a configuration word that cfg_defines.h gives a name."""
    with open(HEADER) as f:
        text = f.read()
    names = re.findall(rf'#define (\w+)_ADDR32 +{word}\b', text)
    masks = [re.search(rf'#define {n}_MASK +(0x[0-9a-fA-F]+)', text) for n in names]
    return functools.reduce(int.__or__, (int(m[1], 16) for m in masks if m), 0)      # a name without a mask is the start of a group of words, like THCON_CFGREG_BASE
def words_of(program):
    """The words that a program compares, in the order in which it stores their bits. Empty for the two whole functions, which also change a word that they do not compare."""
    first = program.split('\n')[0]
    return [] if 'PACK_COUNTERS' in first else [int(x, 16) for x in re.findall(r'0x[0-9a-f]+', first)]
HELPERS = 'MULDMAREG', 'RDCFG', 'WRCFG and stores to Config', 'all in turn'
counts = collections.Counter(pairs=len(PROGRAMS), pairs_never_wrong=0, cases=0, cases_wrong=0, planted_pairs=len(PLANTED) * len(ISSUERS), planted_pairs_seen_wrong=0, asked=len(ASKED), asked_wrong=0, pairs_that_cannot_be_seen=0, tries_for_each_case=0)
clean, holds = [], {}
for n, thread in RUNS:
    row, text, between, _ = ALL[n]
    sides = [got[n, thread, s][0] for s in ('ref', 'test') if (n, thread, s) in got]
    wrong = []
    for c in range(16) if sides else ():
        x = [int(s[32 + c][0]) for s in sides]
        old, other = sum(v & 0xffff for v in x), sum(v >> 16 for v in x)
        counts['cases'] += n in PROGRAMS
        if old + other:
            wrong.append(f'{"replayed" if c // 8 else "held queue"}, {"as close as in the kernels" if c // 4 % 2 else "nothing"} between, others {HELPERS[c % 4]}: {old} old, {other} neither')
    blind = sides and max(int(s[52][0]) for s in sides)
    bits = ', '.join(f'{int(s[48 + k][0]):#x}' for s in sides[:1] for k in range(len(words_of(ALL[n][3]))))
    for s in sides if a.card else ():      # the simulator uses other words
        for k, w in enumerate(words_of(ALL[n][3])):
            holds.setdefault(w, set()).add(int(s[48 + k][0]))
    if sides:
        counts['tries_for_each_case'] = len(sides) * TRIES
        counts['pairs_never_wrong'] += n in PROGRAMS and not wrong and not blind
        counts['pairs_that_cannot_be_seen'] += n in PROGRAMS and bool(blind)
        counts['cases_wrong'] += len(wrong) * (n in PROGRAMS)
        counts['asked_wrong'] += n in ASKED and bool(wrong)
        counts['planted_pairs_seen_wrong'] += n in PLANTED and bool(wrong)
        print(f'{row}  {ISSUERS[thread]:6} {text:62} between in the kernels: {between!s:8} {"WRONG in " + str(len(wrong)) + " of 16 cases" if wrong else f"CANNOT TELL: the words hold only the bits {bits}" if blind else f"never wrong in 16 cases of {len(sides) * TRIES} tries"}')
        if n in PROGRAMS and len(sides) == 2 and not wrong and not blind and words(n):
            clean.append(f'{row} {words(n)[0][1]:#x} {words(n)[1][1]:#x}')
        for x in wrong:
            print('          ', x)
        if n in PROGRAMS and wrong:
            fail.append(f'{row} {text}: {wrong[0]}')
        if blind:
            fail.append(f'{row} {text}: the right and the old value are the same in the bits that the words hold ({bits}), so this program says nothing about the pair')
        if a.card and n in PLANTED and not wrong:
            fail.append(f'{text} on {ISSUERS[thread]}: not seen wrong, so this run could not see a fault')
for w, seen in sorted(holds.items()):
    if len(seen) > 1:
        fail.append(f'configuration word {w:#x} held different bits in this run: {", ".join(map(hex, sorted(seen)))}')
bits = [f'word {w:#x} holds {min(seen):#x}, cfg_defines.h names {by_header(w):#x}' for w, seen in sorted(holds.items()) if len(seen) == 1]
print('\n'.join(bits))
for f in fail:
    print('FAIL', f)
print(f'Same lines {"FAIL" if fail else "PASS"}: {dict(counts)}, {target}')
evidence.write('same_lines', target=target, counts=dict(counts), failures=fail, ids=['HAZ-083', 'HAZ-084'], seed=a.seed,
               notes='never wrong: ' + ', '.join(clean) + '. Bits on the card: ' + '; '.join(bits) + '. Limits: one chip, so many tries, a pause of 0 to 127 turns before each; the units busy only as help.h does it',
               compilers={'reference': ('/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++', [x[2] for x in got.values()])})
shutil.rmtree(W)
sys.exit(bool(fail))
