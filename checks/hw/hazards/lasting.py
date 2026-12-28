#!/usr/bin/env python3
"""HAZ-062, HAZ-065 and HAZ-067: pairs that can leave the core wrong until a reset, or stop it. One case at a time.

  lasting.py --case <case> [--card]
     health              no pair. Does the core work? Run it before a case, after it, and after the reset
     062-<gap>           ELWADD, <gap> NOPs, MOVB2A of rows that the ELWADD does not use, 200 times from the replay buffer, one instruction per cycle.
                         <gap> is a number, or `wait` for the STALLWAIT that the row asks for. The row forbids a start 3 cycles later: gap 2
     065a-<gap>, 065b-<gap>   UNPACR_NOP that clears and gives SrcA or SrcB, <gap> NOPs, CLEARDVALID of the same bank, once
     067-<first>-<second>-<gap>   UNPACR to Dst with one output format, the next one with another, <gap> NOPs more between them than the change of the
                         configuration needs. Formats: fp32, bf16, bfp8, bfp4, bfp2
  On the card always inside a script that resets the card behind each case that can last: checks/hw/hazards/lasting.sh

`health` and the cases 062 and 065 count, in 100 rounds before the pair and 100 after it, how often a matrix unit instruction gives a wrong result:
  ELWADD and ELWSUB of 1.0 and 2.0 to 8 rows each, against 3.0, -1.0 and 0.0, with other data in the rows before
  the banks of SrcA and SrcB given 20 times with 0 and another value in turn, and read
The expected values are constants, because a damaged core could not say what is right. 067 compares with the same two unpacks far apart (pair.h) and counts
the tries with a difference in the last rows and in all rows of the first one's area.
A case passes if nothing was wrong, or with --expect-wrong if something was. If it gives no result, or if no lane could show a difference, it fails either way. On the simulator, which does not model the hazards, `health` and the cases with `wait` must pass.
What a pass does not prove: that the wait is unnecessary.
Covers: HAZ-062 HAZ-065 HAZ-067
"""
import argparse, os, re, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../../..')
sys.path[:0] = [HERE, f'{HERE}/..', f'{ROOT}/tools/trace']
import evidence, pairs, results
from pairs import FAR, T_, U, NOP, WAIT, add, a2d, b2d, ld, st, w

FORMAT = {'fp32': 0, 'bf16': 5, 'bfp8': 6, 'bfp4': 7, 'bfp2': 15}
FIRST, SECOND = 144, 176      # rows of Dst for the two unpacks of 067
text = lambda x: '"' + '\\n'.join(x) + '"' if x else '""'
CLR = lambda unp, value, give: w('UNPACR_NOP', Unpacker_Select=unp, Set_Dvalid=give, Stall_Clr_Cntrl=1, Src_ClrVal_Ctrl=value, Unpack_Pop=1)
FREE = lambda which: w('CLEARDVALID', cleardvalid=which)      # 1: SrcA, 2: SrcB
sub = lambda row: w('ELWSUB', addr_mode=FAR, dst=row)


def banks(case, gap):
    """The lines of program(): rounds, the pair, rounds."""
    nops = [NOP] * int(gap) if gap.isdigit() else None
    pair = []
    if case == '062':
        body = [add(T_)] + (nops if nops is not None else [WAIT(6, 4)]) + [w('MOVB2A', srca=16, addr_mode=FAR, instr_mod=2, srcb=0)]
        pair = [f'for (int i = 0; i < 200; i++) {{ asm volatile({text(pairs.BANKS)}); QUIET;',
                f'    if (i == 0) asm volatile({text([w("REPLAY", start_idx=0, len=len(body), load_mode=1)] + body)}); else asm volatile({text([w("REPLAY", start_idx=0, len=len(body))])});',
                f'    QUIET; asm volatile({text(pairs.END)}); QUIET; }}']
    if case in ('065a', '065b'):
        unp, block = (0, 1) if case == '065a' else (1, 2)
        body = [CLR(unp, 0, 1)] + (nops if nops is not None else [WAIT(6, block)]) + [FREE(unp + 1)]
        pair = [f'asm volatile({text(body)}); QUIET;']
    return ['rounds(0);'] + pair + ['rounds(4);']


BANKS_CC = '''// {name}. Written by lasting.py.
#include "{here}/v3.h"
#define QUIET TTI_STALLWAIT(ckernel::p_stall::STALL_THREAD, ckernel::p_stall::MATH | ckernel::p_stall::WAIT_SFPU | ckernel::p_stall::UNPACK | ckernel::p_stall::CFGEXU)
#define IMPLIED(off) TTI_SETC16(DISABLE_IMPLIED_SRCA_FMT_Base_ADDR32, off); TTI_SETC16(DISABLE_IMPLIED_SRCB_FMT_Base_ADDR32, off)
#define COUNT(n) (192 + 2 * (n))
#ifdef TT_METAL_TTSIM
#define SRCB_CHANGES 0     // the simulator cannot clear SrcB to one
#define GIVE1 {give1_sim}
#else
#define SRCB_CHANGES 1
#define GIVE1 {give1}
#endif
INLINE void constants() {{ TTI_SFPLOADI(4, 0, 0x3f80); TTI_SFPLOADI(5, 0, 0x4000); TTI_SFPLOADI(6, 0, 0x4110); TTI_SFPLOADI(7, 0, 0x4110); }}   // 1, 2 and 9
// L0 is the result, L1 what it must be. Adds one to counter n in each lane where they differ.
INLINE void compare(int n) {{
    TT_SFPLOAD(2, RAW, ckernel::ADDR_MOD_7, COUNT(n));
    TTI_SFPXOR(0, 1, 0, 0); TTI_SFPSETCC(0, 0, 0, 2); TTI_SFPIADD(1, 2, 2, 5); ALL_ON;
    TT_SFPSTORE(2, RAW, ckernel::ADDR_MOD_7, COUNT(n));
}}
#define CHECK(n, row, bits) TT_SFPLOAD(0, RAW, ckernel::ADDR_MOD_7, row); TTI_SFPLOADI(1, 0, bits); compare(n)
// Counters of a call: n sums and differences, n + 1 rows that must be zero, n + 2 SrcA, n + 3 SrcB
static void rounds(int n) {{
    TTI_SFPLOADI(0, 2, 0);
    for (int k = n; k < n + 4; k++) TT_SFPSTORE(0, RAW, ckernel::ADDR_MOD_7, COUNT(k));
    for (int i = 0; i < 100; i++) {{
        constants();
        asm volatile({banks}); QUIET;
        asm volatile({junk}); QUIET;
        asm volatile({sums}); QUIET;
        asm volatile({end}); QUIET;
        CHECK(n, {t}, 0x4040); CHECK(n, {u}, 0xbf80);     // the even columns: BANKS puts nothing into the odd ones
        for (int r = 4; r < 8; r += 2) {{ CHECK(n + 1, {t} + r, 0); CHECK(n + 1, {u} + r, 0); }}
    }}
    // The last values themselves, to see what a wrong one looks like
    TT_SFPLOAD(0, RAW, ckernel::ADDR_MOD_7, {t}); TT_SFPSTORE(0, RAW, ckernel::ADDR_MOD_7, ROW_OUT(8 + n / 2));
    TT_SFPLOAD(0, RAW, ckernel::ADDR_MOD_7, {u}); TT_SFPSTORE(0, RAW, ckernel::ADDR_MOD_7, ROW_OUT(9 + n / 2));
    for (int i = 0; i < 20; i++) {{
        if (i & 1) {{ asm volatile(GIVE1); }} else {{ asm volatile({give0}); }}
        asm volatile({read}); QUIET;
        // SrcA gets negative infinity and SrcB one: value 2 on unpacker 0 would arm HAZ-070
        TT_SFPLOAD(0, RAW, ckernel::ADDR_MOD_7, {t}); TT_SFPLOAD(3, RAW, ckernel::ADDR_MOD_7, {u});
        same(n + 2, i & 1); TTI_SFPMOV(0, 3, 0, 2); same(n + 3, i & SRCB_CHANGES);
    }}
}}
void program() {{
    IMPLIED(1);
    {body}
    QUIET; IMPLIED(0);
    for (int k = 0; k < 8; k++) {{ TT_SFPLOAD(0, RAW, ckernel::ADDR_MOD_7, COUNT(k)); TT_SFPSTORE(0, RAW, ckernel::ADDR_MOD_7, ROW_OUT(k)); }}
    SETTLE;
}}
'''
SAME = '''// Adds one to counter n in each lane where (L0 is not zero) is not `other`.
INLINE void same(int n, int other) {
    TT_SFPLOAD(2, RAW, ckernel::ADDR_MOD_7, COUNT(n));
    if (other) { TTI_SFPSETCC(0, 0, 0, 6); } else { TTI_SFPSETCC(0, 0, 0, 2); }
    TTI_SFPIADD(1, 2, 2, 5); ALL_ON;
    TT_SFPSTORE(2, RAW, ckernel::ADDR_MOD_7, COUNT(n));
}
'''


def write(case, path):
    kind, *rest = case.split('-')
    if kind == '067':
        first, second, gap = rest
        extra = [NOP] * int(gap) if gap.isdigit() else [WAIT(3, 1)]
        to = lambda n: [w('WRCFG', GprAddress=54 + 3 * n + k, wr128b=0, CfgReg=c) for k, c in enumerate((72, 64, 84))] + [NOP, NOP]
        area = [r + h for r in range(FIRST, FIRST + 16, 4) for h in (0, 2)]
        other = [r + h for r in range(SECOND, SECOND + 16, 4) for h in (0, 2)]
        # All formats but fp32 write 16-bit values, and row n of Dst's 16-bit view is another place than row n of its 32-bit view. So the vector
        # unit stores and loads each area in the view that its unpack writes: mode 2 is 16 bits, 4 is 32 bits.
        put, get = [lambda reg, row, f, op=op: w(op, vd=reg, mod0=4 if f == 'fp32' else 2, addr_mod=FAR, imm13=row) for op in ('SFPSTORE', 'SFPLOAD')]
        both = [pairs.UN()] + to(1) + extra + [pairs.UN()]
        texts = {'BEFORE': to(0) + [put(6, r, first) for r in area] + [put(6, r, second) for r in other] + [WAIT(3, 4, 11)], 'FIRST': [pairs.UN()], 'SECOND': to(1) + [pairs.UN()],
                 'AFTER': [WAIT(8, 1, 4), get(5, area[0], first)] + [x for r in area[1:] for x in (get(6, r, first), w('SFPXOR', vd=5, vc=6))] + [get(4, area[-1], first)],
                 'LOAD_REPLAY': [w('REPLAY', start_idx=0, len=len(both), load_mode=1)] + both, 'RUN_REPLAY': [w('REPLAY', start_idx=0, len=len(both))]}
        with open(path, 'w') as f:
            f.write(f'// {case}. Written by lasting.py.\n#define FIRST_FORMAT {FORMAT[first]}\n#define SECOND_FORMAT {FORMAT[second]}\n'
                    f'#define FIRST_ROW {FIRST}\n#define SECOND_ROW {SECOND}\n#define RESULTS 4, 5\n#define SETUP(i) set_up(i)\n' +
                    ''.join(f'#define {k} {text(v)}\n' for k, v in texts.items()) + f'#include "{HERE}/formats.h"\n')
        return
    body = banks(kind, rest[0] if rest else '')
    t = BANKS_CC.format(name=case, here=HERE, banks=text(pairs.BANKS), junk=text([st(6, r + k) for r in (T_, U) for k in range(0, 8, 2)]), t=T_, u=U,
                        sums=text([add(T_), sub(U)] * 4), end=text(pairs.END), give0=text([CLR(0, 0, 1), CLR(1, 0, 1)]), give1=text([CLR(0, 1, 1), CLR(1, 2, 1)]), give1_sim=text([CLR(0, 1, 1), CLR(1, 0, 1)]),
                        read=text([a2d(T_), b2d(U), WAIT(6, 4), pairs.TAKE]), body='\n    '.join(body))
    with open(path, 'w') as f:
        f.write(t.replace('// Counters of a call', SAME + '// Counters of a call'))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--card', action='store_true')
    ap.add_argument('--case', required=True)
    ap.add_argument('--expect-wrong', action='store_true', help='pass if the case went wrong: for cases without the wait')
    a = ap.parse_args()
    target = 'card' if a.card else 'simulator'
    evidence.start('hazards_lasting', target=target)
    W = tempfile.mkdtemp(prefix='hazards-', dir=os.environ['OUT'])
    write(a.case, f'{W}/p.cc')
    got, missing = results.run(W, target, W)
    fail, blind, counts = [], [], {}
    for s in ('ref', 'test'):
        if ('p', s) not in got:
            blind.append(f'no result: {missing["p", s][:400]}')
            continue
        o = got['p', s][0][32:]
        if a.case.startswith('067'):
            r = {k: int(o[i].sum()) for i, k in enumerate(('wrong', 'like_without_the_first', 'can_show'))}
            wrong = {k: v for k, v in r.items() if k == 'wrong' and v}
            if not r['can_show']:
                blind.append(f'run {1 + (s == "test")}: no lane can show a difference')
        else:
            r = {f'{when}_{what}': int(o[4 * j + i].sum()) for j, when in enumerate(('before', 'after'))
                 for i, what in enumerate(('sums', 'zeros', 'srca', 'srcb'))}
            wrong = {k: v for k, v in r.items() if v}
            # Something that must be there, or all the zeros above could come from a program that did nothing
            r['last_values_right'] = int(sum((o[8 + i] == w).sum() for i, w in enumerate((0x40400000, 0xbf800000) * 2)))
            if not r['last_values_right']:
                blind.append(f'run {1 + (s == "test")}: not one right sum or difference was seen')
        print(f'  run {1 + (s == "test")}: {r}')
        if wrong and not a.case.startswith('067'):
            print('  the last sum and difference in each lane, before and after: ' + ' | '.join(' '.join(sorted({f'{x:08x}' for x in o[8 + i]})) for i in range(4)))
        counts.update({f'{k}_{s}': v for k, v in r.items()})
        if wrong:
            fail.append(f'run {1 + (s == "test")}: {wrong}')
    for x in blind:
        print('FAIL', x)
    for x in fail:
        print('FAIL' if not a.expect_wrong else 'as the row says:', x)
    ok = bool(fail) == a.expect_wrong and not blind
    print(f'Lasting hazards {"PASS" if ok else "FAIL"}: {a.case}, {"shows nothing" if blind else "wrong" if fail else "nothing wrong"}, {target}')
    evidence.write('hazards_lasting', target=target, seed=1, counts=counts, failures=[] if ok else blind + fail or ['nothing went wrong'], ids=[f'HAZ-{a.case[:3]}'] if a.case != 'health' else [],
                   notes=f'case {a.case}' + (', expected to go wrong: ' + ' | '.join(fail) if a.expect_wrong else ''),
                   compilers={'reference': ('/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-g++', [x[2] for x in got.values()])})
    shutil.rmtree(W)
    sys.exit(not ok)
