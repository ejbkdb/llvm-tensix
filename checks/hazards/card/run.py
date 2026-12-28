#!/usr/bin/env python3
"""The pairs that kept the last 9 of Inkling's 18 refused programs from the card (reports/B7.md): does the card ever do them in the wrong order?

  run.py [--card] [--tries 20000] [--only names]     On the card: checks/hw/card run --name b7-pairs --kind v3 -- checks/hazards/card/run.py --card --tries 200000

| Group | Pair, with the kernel's words | Kernel | A wrong result means |
|---|---|---|---|
| store | RISC-V store to configuration word 70, RMWCIB0 4,4,70. HAZ-100 | head_stream trisc2 | The store lands last and takes bit 2 (Pack_L1_Acc) away. The hazard is real, and the kernel's source needs STALLWAIT C10 |
| behind | RDCFG 12, ADDDMAREG 12,12,36, SETDMAREG 0,32,0,24 or 25. HAZ-083 | moe_grouped trisc0 | RDCFG lands behind an instruction that follows a reader of its register. Then the rule `behind` of gate_compare.py is wrong |
| base | SETDMAREG 0,16,0,25, WRCFG 12,0,65. HAZ-084 | moe_grouped trisc0 | WRCFG takes the old register. The source needs STALLWAIT C0, and the two pairs of HAZ-085 behind it have nothing to rest on |
| last | SETDMAREG 0,16,0,25, WRCFG 12,0,65, RDCFG 12,76. HAZ-085 | moe_grouped trisc0 | SETDMAREG lands behind RDCFG. As for `behind` |
| planted | Pairs that spec/hazards.md calls measured as wrong, and each pair above in the other order | none | Expected. Not seen wrong: this run could not see a fault, and says nothing |
| asked | RDCFG or SETDMAREG without the reader between; the store with Auto TTSync on | none | Only to know. No failure |

In `store` every bit that the word holds, but bit 2, differs between the old word and the stored one, half of the tries have a pause of up to 31 turns behind the store, and three wrong results are
told apart: bit 2 is lost, byte 0 is the old one (RMWCIB0 read it before the store landed and wrote it back after), or the whole old word is back. By RMWCIB.md only the first can be.
Never wrong means "not seen on one chip in so many tries". It lets a measured pair pass at the gate, and it does not make the pair safe. For `store` the ways ROW and BACK are what the documents ask
for. They must never be wrong: if they are, the program or the documents are wrong, and nothing else here counts.
Before each try the register holds another value than the two results that the order decides between. A pair whose configuration word does not hold the bits that tell them apart is CANNOT TELL, a failure.
Each group runs with 0, 1, 2, 4 and 8 NOPs between, `store` with 16 too. For all but `store` the thread holds its queue, so that the instructions follow each other at once, or plays them from the
replay buffer. A pause of changing length before each try keeps the tries from running in step with the other threads. The two other threads sleep or keep the configuration and the scalar unit busy.
The Auto TTSync settings of the pack thread are read from ThreadConfig and printed. That is their state under V3's driver, not in a kernel of tt-metal, but in both nothing but a SETC16 changes it.
What it does not prove: that the pair is right on another chip, or in a kernel whose units are busy in another way. The simulator has no hazards, so a run there only shows that the programs count right.
Covers: HAZ-083 HAZ-084 HAZ-085 HAZ-100
"""
import argparse, collections, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../../..')
HW = f'{ROOT}/checks/hw'
sys.path[:0] = [HW, f'{ROOT}/tools/trace']
import evidence, results

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--card', action='store_true')
ap.add_argument('--tries', type=int, default=20000, help='for each case and each of two builds')
ap.add_argument('--seed', type=int, default=1, help='of the pauses before each try, and in `store` also between the store and the rest')
ap.add_argument('--only', help='beginnings of names, with commas')
a = ap.parse_args()
target, TRIES = ('card', a.tries) if a.card else ('simulator', 20)
UNPACK, PACK = 0, 2
# The simulator lacks most of these words. There others stand for them
WORDS = dict(store=70, base=76, desc=65, dim=86) if a.card else dict(store=0x7d, base=0x4c, desc=0x7d, dim=0x7d)
STORE, BASE, DESC, DIM = (WORDS[k] for k in ('store', 'base', 'desc', 'dim'))
GAPS = 1, 2, 4, 8


def pair(words, registers, before, first, second, gap, check, length):
    """A pair for ../../hw/same_lines/same_lines.h: `gap` NOPs between and none between, out of the held queue and out of the replay buffer, four kinds of helpers."""
    return f'''#define CONFIG_WORDS {words}
#define GENERAL_REGISTERS {registers}
#include "{HW}/same_lines/same_lines.h"
// Which value it is only counts where the word holds bits that tell. The register before a try, what the configuration holds, and the step of matmul: no two sums or halves are alike
INLINE unsigned old(int i) {{ return 0x40050009u + 0x00100010u * (i & 63); }}
#define kept(i) ((0x20011234u + 0x00020000u * ((i) & 127)) & BITS({BASE}))
constexpr unsigned STEP = 0x00030003;
INLINE void judge_register(Seen &s, unsigned want, unsigned late) {{ if (want == late) {{ add(cannot_tell); }} else {{ judge(s, ckernel::regfile[12], want, late); }} }}
struct P {{
    static constexpr bool LETS_GO = false;
    [[gnu::noinline]] static void before(int i) {{      // 16 copies of this and of check do not fit. Neither stands between the two halves
         {before} }}
    template <int GAP> static constexpr int length() {{ return {length} + GAP * {gap}; }}
    template <int GAP, bool HELD> INLINE void issue() {{ {first} if constexpr (GAP) {{ gap<{gap}>(); }} {second} }}
    [[gnu::noinline]] static void check(Seen &s, int i) {{ {check} }}
}};
CASES(P)
'''


READ, ADD, STALL = f'TTI_RDCFG(12, {BASE});', 'TTI_ADDDMAREG(0, 12, 12, 36);', 'TTI_STALLWAIT(ckernel::p_stall::STALL_CFG, ckernel::p_stall::THCON);'
SET = {half: f'TTI_SETDMAREG(0, 32, 0, {half});' for half in (24, 25)}
FACE, TO_DESC, TO_DIM = 'TTI_SETDMAREG(0, 16, 0, 25);', f'TTI_WRCFG(12, 0, {DESC}); TTI_NOP;', f'TTI_WRCFG(12, 0, {DIM}); TTI_NOP;'
FULL = f'word_set<{BASE}>(kept(i)); gpr(12, old(i)); gpr(36, STEP);'
PAIRS = {}      # name: (group, row, thread, text, NOPs between, code, the two words of the pair for gate_compare.py)
for half in SET:
    want = {24: '((kept(i) + STEP) & 0xffff0000) | 32', 25: '((kept(i) + STEP) & 0xffff) | 32u << 16'}[half]
    for g in GAPS:
        PAIRS[f'behind_{half}_{g}'] = 'behind', 'HAZ-083', UNPACK, f'RDCFG 12, ADDDMAREG 12, SETDMAREG half {half}', g, pair(BASE, '12, 36', FULL, READ + ADD, SET[half], g, f'judge_register(s, {want}, kept(i));', 3), ()
PAIRS['behind_all'] = ('behind', 'HAZ-083', UNPACK, "matmul's step whole, then tilize's first three", 1, pair(f'{BASE}, {DIM}', '12, 36', FULL + f' word_set<{DIM}>(0x3c3c3c3c);',
    f'{READ} {ADD} {STALL} TTI_WRCFG(12, 0, {BASE}); TTI_NOP;', f'{SET[24]} {SET[25]} {TO_DIM}', 1, 'judge_register(s, 0x00200020, kept(i));', 9), ())
for g in GAPS:
    for name, value, to, word in ('base_65', 16, TO_DESC, DESC), ('base_86', 32, TO_DIM, DIM):
        PAIRS[f'{name}_{g}'] = 'base', 'HAZ-084', UNPACK, f'SETDMAREG {value} upper half, WRCFG 12 to word {word}', g, pair(word, 12, f'gpr(12, old(i)); word_set<{word}>(0x3c3c3c3c);', f'TTI_SETDMAREG(0, {value}, 0, 25);', to, g,
            f'judge_word<{word}>(s, (old(i) & 0xffff) | {value}u << 16, old(i));', 3), (0x45000000 | value << 8 | 25, 0xb00c0000 | word)
    late = 'judge_register(s, kept(i), (kept(i) & 0xffff) | 16u << 16);'
    PAIRS[f'last_{g}'] = 'last', 'HAZ-085', UNPACK, 'SETDMAREG upper half, WRCFG 12, RDCFG 12', g, pair(f'{BASE}, {DESC}', '12', FULL.split(' gpr(36')[0], f'{FACE} TTI_WRCFG(12, 0, {DESC});', READ, g, late, 3), ()
    PAIRS[f'asked_085_{g}'] = 'asked', 'HAZ-085', UNPACK, 'SETDMAREG upper half, RDCFG 12, no reader', g, pair(BASE, '12', FULL.split(' gpr(36')[0], FACE, READ, g, late, 2), ()
    PAIRS[f'asked_083_{g}'] = 'asked', 'HAZ-083', UNPACK, 'RDCFG 12, SETDMAREG half 24, no reader', g, pair(BASE, '12', FULL.split(' gpr(36')[0], READ, SET[24], g, 'judge_register(s, (kept(i) & 0xffff0000) | 32, kept(i));', 2), ()
MUL = 'gpr(12, old(i)); gpr(13, 3 + (i & 0xff));'
PAIRS['planted_083'] = 'planted', 'HAZ-083', UNPACK, 'RDCFG 12, WRCFG 12', 8, pair(f'{BASE}, {DIM}', '12', FULL.split(' gpr(36')[0] + f' word_set<{DIM}>(0x3c3c3c3c);', READ, TO_DIM, 8, f'judge_word<{DIM}>(s, kept(i), old(i));', 3), ()
PAIRS['planted_084'] = 'planted', 'HAZ-084', UNPACK, 'MULDMAREG 12, WRCFG 12', 8, pair(f'{DIM}, {BASE}', '12, 13', MUL, 'TTI_MULDMAREG(0, 12, 13, 13);', TO_DIM, 8, f'judge_word<{DIM}>(s, (3 + (i & 0xff)) * (3 + (i & 0xff)), old(i));', 3), ()
PAIRS['planted_085'] = 'planted', 'HAZ-085', UNPACK, 'MULDMAREG 14, MULDMAREG 12, RDCFG 12', 8, pair(BASE, '12, 13, 14', FULL.split(' gpr(12')[0] + MUL, 'TTI_MULDMAREG(0, 14, 13, 13); TTI_MULDMAREG(0, 12, 13, 13);', READ, 8,
                                                                                                                                        'judge_register(s, kept(i), (3 + (i & 0xff)) * (3 + (i & 0xff)));', 3), ()
# The other order on purpose: the late value each time, on the simulator too. They show that the three checks above count what they should
for name, row, words, before, first, second, check in (
        ('083', 'HAZ-083', BASE, FULL, f'{ADD} {SET[24]}', READ, 'judge_register(s, ((kept(i) + STEP) & 0xffff0000) | 32, kept(i));'),
        ('084', 'HAZ-084', DESC, f'gpr(12, old(i)); word_set<{DESC}>(0x3c3c3c3c);', TO_DESC, FACE, f'judge_word<{DESC}>(s, (old(i) & 0xffff) | 16u << 16, old(i));'),
        ('085', 'HAZ-085', BASE, FULL, READ, FACE, 'judge_register(s, kept(i), (kept(i) & 0xffff) | 16u << 16);')):
    PAIRS[f'planted_order_{name}'] = 'planted', row, UNPACK, f'the other order: {" ".join(x.replace("TTI_", "").split("(")[0] for x in (first + second).split(";") if x.strip())}', 8, pair(
        words, '12, 36', before, first + (' TTI_NOP; TTI_NOP;' if name == '085' else ''), second, 8, check, first.count(';') + second.count(';') + 2 * (name == '085')), ()
WAYS = 'nothing', "the source's STALLWAIT(CFG, PACK)", 'STALLWAIT C10', 'read back', "the kernel's way", 'nothing, Auto TTSync on', 'RMWCIB0 first', 'a stale byte 0 on purpose'
for way, text in enumerate(WAYS):
    for form in (0, 1):
        for burst in (0, 1):
            group = {5: 'asked', 6: 'planted', 7: 'planted'}.get(way, 'store')
            PAIRS[f'{group}_100_{way}{form}{burst}'] = group, 'HAZ-100', PACK, f'store, {text}, RMWCIB0{" by a store" * form}{", behind 8 stores" * burst}', None, (
                f'#define STORE_WORD {STORE}\n#define STORE_WAY {way}\n#define STORE_FORM {form}\n#define STORE_BURST {burst}\n#define STORE_TRIES {TRIES}\n#include "{HERE}/config_store.h"\n'), ()
if a.only:
    PAIRS = {n: x for n, x in PAIRS.items() if n.startswith(tuple(a.only.split(',')))}

# The math thread helps, and then puts the words that the issuing thread wrote into the result vectors
HAND_OVER = f'''#include "{HW}/contention/help.h"
#include "{HW}/hazards/v3.h"
#define RESULT(c) (0x30100 + 4 * (c))
void program() {{
    await_start(1);
    help(1);
    for (int c = 0; c < 21; c++) {{ ckernel::invalidate_data_cache(); dst_reg[32 + c].mode<DataLayout::I32>() = vInt(int(ckernel::load_blocking(reinterpret_cast<volatile std::uint32_t *>(RESULT(c))))); }}
}}
'''
TILE, WAIT = '                L1_ADDRESS(V3_IN + t * TILE_BYTES), RAW, RAW);\n        }\n', '        _llk_packer_wait_for_math_done_();\n'      # where V3's driver lets the two other threads in
evidence.start('b7_pairs', target=target)
W = tempfile.mkdtemp(prefix='b7-pairs-', dir=os.environ['OUT'])
got, fail = {}, []
for n, (group, row, thread, text, g, code, w) in PAIRS.items():
    d = f'{W}/{n}'
    os.makedirs(f'{d}/programs')
    with open(f'{d}/pair.h', 'w') as f:
        same = f'static_assert(TT_OP_SETDMAREG(0, {w[0] >> 8 & 0xffff}, 0, 25) == {w[0]:#x} && TT_OP_WRCFG(12, 0, {w[1] & 0x7fff}) == {w[1]:#x});\n' if w else ''
        f.write(f'#define ISSUER {thread}\n#define SAME_LINES_TRIES {TRIES}\n#define PAUSE_SEED {a.seed}u\n#define HELP_HERE() (await_start(COMPILE_FOR_TRISC), help(COMPILE_FOR_TRISC))\n#include "{HW}/contention/help.h"\n'
                f'#if COMPILE_FOR_TRISC == ISSUER\n{code}{same}#endif\n')
    with open(f'{d}/programs/{n}.cc', 'w') as f:
        f.write(HAND_OVER)
    v3 = results.mirror(f'{d}/mirror', {'#include "layout.h"\n': f'#include "layout.h"\n#include "{d}/pair.h"\n', TILE: TILE + '        HELP_HERE();\n', WAIT: '        HELP_HERE();\n' + WAIT})
    r, missing = results.run(f'{d}/programs', target, d, v3=v3)
    got.update({(n, side): x for (_, side), x in r.items()})
    fail += [f'{n}, {side}: {why[:400]}' for (_, side), why in missing.items()]

HELPERS = 'MULDMAREG', 'RDCFG', 'WRCFG and stores to Config', 'all in turn'
counts, clean, auto = collections.Counter(pairs=len(PAIRS), tries_for_each_case=2 * TRIES), {}, set()
holds = set()
for n, (group, row, thread, text, g, code, w) in PAIRS.items():
    sides = [[int(v[0]) for v in got[n, s][0][32:53]] for s in ('ref', 'test') if (n, s) in got]
    if len(sides) < 2:
        continue
    wrong, shown = [], 0
    blind = 0 if g is None else sum(s[20] for s in sides)
    for c in range(18 if g is None else 16):
        x = [s[c] for s in sides]
        old, other = sum(v & 0xffff for v in x), sum(v >> 16 & 0xffff for v in x)      # as signed numbers they can be negative
        counts['cases'] += 1
        shown += old + other
        if old + other:
            where = f'{(0, 1, 2, 4, 8, 16)[c // 3]} NOPs, others {("asleep", *HELPERS[2:])[c % 3]}' if g is None else f'{"replayed" if c // 8 else "held queue"}, {g if c // 4 % 2 else 0} NOPs, others {HELPERS[c % 4]}'
            wrong.append(f'{where}: {old} the late value, {other} neither')
    if g is None:
        auto |= {(s[19] & 0xffff, s[19] >> 16) for s in sides}
        blind = any(not s[18] & 4 or not s[18] & 0xfb for s in sides)      # bit 2, and another bit of its byte
        stale, whole = (sum(s[20] >> k & 0xffff for s in sides) for k in (0, 16))
        counts['stale_byte' if group != 'planted' else 'stale_byte_planted'] += stale
        counts['store_lost'] += whole
        holds |= {s[18] & 0xffffffff for s in sides}
    say = 'CANNOT TELL' if blind else f'wrong in {len(wrong)} cases' if wrong else f'never wrong, {2 * TRIES} tries for each case'
    print(f'{group:8}{row}  {text:78}{"" if g is None else f"0 and {g} NOPs":14}{say}')
    print(''.join(f'            {x}\n' for x in wrong[:20]), end='')
    if g is None and stale + whole:
        print(f'            of these: {stale} with the old byte 0 and the rest of the new word, {whole} with the whole old word')
    if '_100_7' in n and any(s[20] & 0xffff != min(0xffff, sum(v >> 16 & 0xffff for v in s[:18])) or not s[20] & 0xffff for s in sides):      # the counters stop at 65,535
        fail.append(f'{n}: the old byte 0 was put there on purpose, and counted {stale} times of {shown}')
    if '_100_7' not in n and g is None and stale + whole:
        fail.append(f'{n}: RMWCIB0 is not one step. The old byte 0 came back {stale} times, the whole old word {whole} times')
    counts[f'{group}_never_wrong' if not wrong else f'{group}_wrong'] += 1
    if blind:
        fail.append(f'{n}: the words do not hold the bits that tell the right value from the late one')
    if group == 'planted' and not wrong and (a.card or 'order' in n or row == 'HAZ-100'):
        fail.append(f'{n}: planted and not seen wrong, so this run could not see a fault')
    if wrong and group not in ('planted', 'asked'):
        fail.append(f'{n}, {row}, {text}: {wrong[0]}')
    if w and a.card:
        clean.setdefault((row, *w), []).append(not wrong and not blind)
for before, on in sorted(auto):
    print(f'Auto TTSync settings of the pack thread: {before:#x} as the program found them, {on:#x} after all were switched on')
    if a.card and (before or on != 0x1f):
        fail.append(f'Auto TTSync: {before:#x} before, {on:#x} switched on. Expected 0 and 0x1f, or the readings with nothing between say nothing about a kernel')
# As the notes of same_lines: gate_compare.py takes the pairs from there
never = ', '.join(f'{r} {x:#x} {y:#x}' for (r, x, y), ok in clean.items() if all(ok))
for x in fail:
    print('FAIL', x)
print(f'B7 pairs {"FAIL" if fail else "PASS"}: {dict(counts)}, {target}')
evidence.write('b7_pairs', target=target, counts=dict(counts), failures=fail, ids=sorted({x[1] for x in PAIRS.values()}), seed=a.seed, notes=f'never wrong: {never}. Auto TTSync: ' + ', '.join(f'{x:#x} {y:#x}' for x, y in sorted(auto)) + f'. Word {STORE} holds ' + ', '.join(map(hex, sorted(holds)))
               + '. Limits: one chip, so many tries, random pauses before each; the units busy only as help.h does it; the way of head_stream is shorter here than in the kernel',
               compilers={'reference': ('/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++', [x[2] for x in got.values()])})
shutil.rmtree(W)
sys.exit(bool(fail))
