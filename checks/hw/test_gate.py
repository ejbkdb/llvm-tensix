#!/usr/bin/env python3
"""Does the gate refuse what the integrator's rule refuses, and only that? Links small programs through gate.sh, the way a check does.

  test_gate.py [--cc <clang++>]        a minute, no card. Without --cc GCC builds both sides

Each case has the body of GCC's program and of LLVM's. The first is linked behind a gate that records, the second behind one that compares with it, and the link must
succeed or fail. The macros are named as the library's, which makes an instruction hand-written; a function in namespace sfpi makes one the compiler's (test_judge.py).
What a pass proves: each condition of the rule in gate_compare.py decides alone, with the words, source lines and debug information of real programs.
What it does not prove: that the checker finds every missing wait.
"""
import argparse, glob, json, os, re, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, f'{HERE}/../hazards')
sys.path.insert(0, HERE)
import compiler, gate_compare
from test_judge import GXX, T, slots

W = {k: T[i].encode(f) for k, i, f in (('MAD', 'SFPMAD', dict(vd=1, va=2, vb=3, vc=4)), ('MAD2', 'SFPMAD', dict(vd=1, va=2, vb=3, vc=5)), ('SHFT2', 'SFPSHFT2', dict(vd=5, vc=1, mod1=3)),
                                         ('NOP', 'SFPNOP', {}), ('GET', 'SEMGET', dict(sem_sel=2)), ('GET4', 'SEMGET', dict(sem_sel=4)), ('ZERO', 'ZEROACC', {}), ('SET', 'SETDMAREG', {}), ('WR', 'WRCFG', dict(CfgReg=180)), ('PLAY', 'REPLAY', dict(len=1)), ('MOP', 'MOP', dict(mop_type=1)), ('STALL', 'STALLWAIT', dict(stall_res=2, wait_res=1 << 4)))}
HEAD = '#define WORD(x) asm volatile (".ttinsn %0" :: "i" (x))\n#define PUSH(x) (*(volatile unsigned *)0xFFE40000 = (x))\nvolatile unsigned any;\n' + ''.join(
    f'#define {n} {x}\n' for n, x in [(f'TTI_SFPMAD({""})', f'WORD({W["MAD"]:#x}u)'), ('TTI_SFPMAD_5()', f'WORD({W["MAD2"]:#x}u)'), ('TTI_SFPSHFT2()', f'WORD({W["SHFT2"]:#x}u)'),
                                      ('TTI_SFPNOP()', f'WORD({W["NOP"]:#x}u)'), ('TTI_SEMGET()', f'WORD({W["GET"]:#x}u)'), ('TTI_SEMGET_4()', f'WORD({W["GET4"]:#x}u)'),
                                      ('TTI_ZEROACC()', f'WORD({W["ZERO"]:#x}u)'), ('TT_SEMGET(x)', f'PUSH({W["GET"]:#x}u ^ ((x) & 0xfc))'),
                                      ('TTI_SETDMAREG(v, half)', f'WORD({W["SET"]:#x}u | (v) << 8 | (half))'), ('TTI_WRCFG(reg)', f'WORD({W["WR"]:#x}u | (reg) << {T["WRCFG"].fields["GprAddress"]["lsb"]})'),
                                      ('TT_ZEROACC(x)', f'PUSH({W["ZERO"]:#x}u + (x))'), ('TT_SFPSWAP(x)', 'PUSH(0x92000000u + (x))'),
                                      ('GAP(n)', 'asm volatile (".rept " #n "\\nnop\\n.endr")'),
                                      ('TWO_WAYS(x)', 'asm volatile ("beqz %0, 1f\\nnop\\nnop\\nj 2f\\n1: " x "\\nnop\\n2:" :: "r" (any) : "ra")')]) + f'''
namespace sfpi {{
[[gnu::always_inline]] inline void mad() {{ WORD({W["MAD"]:#x}u); }}
[[gnu::always_inline]] inline void shft2() {{ WORD({W["SHFT2"]:#x}u); }}
[[gnu::always_inline]] inline void push_mad(unsigned x) {{ PUSH({W["MAD"]:#x}u + x); }}
}}
#define INLINE [[gnu::always_inline]] inline
#define VALUE VALUE_HERE
#define TT_OP_ZEROACC(x) ({W["ZERO"]:#x}u + (x))
#define TT_OP_SFPMAD(x) ({W["MAD"]:#x}u + (x))
INLINE void push(unsigned x) {{ PUSH(x); }}
INLINE void zero_of(unsigned i) {{
push(TT_OP_ZEROACC(VALUE + i));
}}
INLINE void zero() {{ zero_of(0); }}
INLINE void zero_without_a_name() {{
push({W["ZERO"]:#x}u + VALUE);
}}
INLINE void mad() {{
push(TT_OP_SFPMAD(VALUE));
}}
INLINE void pushes_two() {{
push(TT_OP_ZEROACC(VALUE)); push(TT_OP_SFPMAD(VALUE));
}}
INLINE void get() {{
TTI_SEMGET();
}}
INLINE void set() {{
TTI_SETDMAREG(VALUE, 8);
}}
INLINE void set_to(unsigned x) {{
TTI_SETDMAREG(x, 8);
}}
INLINE void set_half() {{
TTI_SETDMAREG(0, 8 + VALUE);
}}
INLINE void set_register() {{
TTI_SETDMAREG(0, 8 + 2 * VALUE);
}}
INLINE void set_twice() {{
TTI_SETDMAREG(VALUE, 8); TTI_SETDMAREG(VALUE + 1, 8);
}}
INLINE void use() {{
TTI_WRCFG(4);
}}
INLINE void use_register() {{
TTI_WRCFG(4 + VALUE);
}}
#undef TTI_WRCFG
#define TTI_WRCFG(w) WORD(w)
#define TTI_SFPCONFIG(w) WORD(w)
#define TTI_SFPLOADMACRO(w) WORD(w)
#define TTI_STALLWAIT(w) WORD(w)
INLINE void measured_set() {{
TTI_SETDMAREG(VALUE, 0x38);
}}
INLINE void measured_use() {{
TTI_WRCFG(0xb01c0018u);
}}
namespace sfpi {{ INLINE void measured_set() {{ WORD(0x45000038u); }} }}
INLINE void measured_config() {{
TTI_SFPCONFIG(0x91033081u);
}}
INLINE void measured_macro() {{
TTI_SFPLOADMACRO(0x9300e000u);
}}
#define TTI_RDCFG(w) WORD(w)
#define TTI_ADDDMAREG(w) WORD(w)
INLINE void wait_scalar() {{
TTI_STALLWAIT(0xa2400001u);
}}
INLINE void out_set() {{
TTI_SETDMAREG(0, 0x39);
}}
INLINE void out_set_1() {{
TTI_SETDMAREG(1, 0x39);
}}
INLINE void out_set_low() {{
TTI_SETDMAREG(1, 0x38);
}}
INLINE void out_use() {{
TTI_WRCFG(0xb01c0019u);
}}
INLINE void out_use_18() {{
TTI_WRCFG(0xb01c0018u);
}}
INLINE void out_use_128() {{
TTI_WRCFG(0xb01c8019u);
}}
INLINE void out_use_1a() {{
TTI_WRCFG(0xb01c001au);
}}
INLINE void step_read() {{
TTI_RDCFG(0xb10c004cu);
}}
INLINE void step_add() {{
TTI_ADDDMAREG(0x5800c324u);
}}
INLINE void step_add_13() {{
TTI_ADDDMAREG(0x5800d364u);
}}
INLINE void step_stall() {{
TTI_STALLWAIT(0xa2400001u);
}}
INLINE void step_stall_for_math() {{
TTI_STALLWAIT(0xa2400010u);
}}
INLINE void step_write() {{
TTI_WRCFG(0xb00c004cu);
}}
INLINE void measured_stall() {{
TTI_STALLWAIT(0xa2800010u);
}}
extern "C" [[gnu::noinline, gnu::used]] void other() {{ asm volatile ("nop"); }}
INLINE void nop() {{
TTI_SFPNOP();
}}
INLINE void own_vector() {{
if (VALUE) {{ sfpi::shft2(); }} else {{ sfpi::mad(); }}
}}
INLINE void nop_without_a_name() {{
WORD({W["NOP"]:#x}u);
}}
extern "C" void _start() {{
BODY
  for (;;);
}}
'''
NOPS = 'TTI_SFPNOP();\n'
STEP = 'step_read(); step_add(); step_stall(); step_write();'
STEP_FAR = STEP.replace('step_write', 'GAP(3); step_write')
RECORD = T['REPLAY'].encode(dict(len=2, load_mode=1))
ANOTHER = 'could be SFPLOADMACRO at 0x10'
VARIANTS = lambda P, A, L: [
    ('no macro in it', A(), None),
    ('another variant has one', A() | {('b.cpp/1', p): [P(True)] for p in ('trisc0', 'trisc1', 'trisc2')}, None),
    ('its math program has one', A(trisc1=P(True)), 'trisc1 uses SFPLOADMACRO'),
    ('the pack program itself has one', A(trisc2=P(True)), 'trisc2 uses SFPLOADMACRO'),
    ('the starter has one', A() | {('v4a', 'brisc'): [P(True)]}, 'brisc uses SFPLOADMACRO'),
    ('the math program is missing', A(trisc1=None), 'trisc1 not here'),
    ('the starter is missing', A(starter=None), 'starter not here'),
    ('a word that could be one, no line', A(trisc1=P(maybe=[16])), ANOTHER),
    ('the line names another instruction', L('TT_ZEROACC(p_zeroacc::CLR_16, i);'), None),
    ('the line names SFPLOADMACRO', L('TT_SFPLOADMACRO(0, 0, 3, i);'), ANOTHER),
    ('the line names two instructions', L('c ? TT_ZEROACC(i) : TT_SFPLOADMACRO(i);'), ANOTHER),
    ('two lines, one names SFPLOADMACRO', L('TT_ZEROACC(i);', 'TT_SFPLOADMACRO(i);'), ANOTHER),
    ('the line names something that is no instruction', L('TT_ANYTHING(i);'), ANOTHER),
    ('the line names SFPSWAP, whose opcode is one below: a large operand carries into it', L('instrn_buffer[0] = TT_OP_SFPSWAP(i, 0, 1, 0);'), ANOTHER)]
# These cases had to be refused until the integrator decided on 2026-12-28 that a pair of the source, which GCC's program has from the same lines, passes whatever the distance or the operand is
SOURCES = "the source's, GCC's program has it from the same lines"
# name: GCC's body, LLVM's body, may it be linked, a text that must be in the refusal, the processor if it is not trisc1
CASES = {
    # the source's own pairs (decided by the integrator on 2026-12-28): GCC's program has the pair from the same source lines, so it passes whatever the distance. A wait that LLVM loses, a pair in
    # which the compiler chose an instruction, and a pair from other lines do not
    'the source\'s: closer than in GCC\'s': ('0: set(); GAP(9); use();', '0: set(); use();', True, "closer than in GCC's: 0 instructions between, 9 there"),
    'the source\'s: LLVM lost the wait': ('0: set(); wait_scalar(); use();', '0: set(); use();', False, 'certain, 1 times, 0 times'),
    'the source\'s: LLVM lost the wait of a possible pair': (f'0: zero(); WORD({W["STALL"]:#x}u); get();', '0: zero(); get();', False, 'no pair of this row'),
    'the source\'s: the compiler chose one half': ('sfpi::mad();\nTTI_SFPSHFT2();', 'sfpi::mad();\nTTI_SFPSHFT2();\n' + NOPS * 2 + 'sfpi::mad();\nTTI_SFPSHFT2();', False, 'certain, 2 times, 1 times'),
    'no finding': ('TTI_SFPMAD();' + NOPS * 2, 'TTI_SFPMAD();' + NOPS * 2, True, ''),
    # certain: HAZ-011, SFPMAD and at once SFPSHFT2
    'certain, the same': ('TTI_SFPMAD();\nTTI_SFPSHFT2();', 'TTI_SFPMAD();\nTTI_SFPSHFT2();', True, ''),
    'certain, not in GCC\'s': ('TTI_SFPMAD();\nTTI_SFPNOP();\nTTI_SFPSHFT2();', 'TTI_SFPMAD();\nTTI_SFPSHFT2();', False, 'certain, 1 times, 0 times'),
    'certain, more often': ('TTI_SFPMAD();\nTTI_SFPSHFT2();', ('TTI_SFPMAD();\nTTI_SFPSHFT2();\n' + NOPS * 2) * 2, False, 'certain, 2 times, 1 times'),
    # Seen in a planted case for matmul on 28 December: 36 bytes and more lie between, the way through is shorter, and the rule took the bytes for 8 instructions
    'certain, far in bytes and close on the way': ('set(); GAP(20); use();', 'set(); if (any) { GAP(9); } else { GAP(1); } use();', True, SOURCES),
    'certain, 8 instructions between': ('set(); GAP(20); use();', 'set(); GAP(8); use();', True, ''),
    'certain, 7 instructions between': ('set(); GAP(20); use();', 'set(); GAP(7); use();', True, SOURCES),
    'certain, far in bytes with a call between': ('set(); GAP(20); use();', 'set(); asm volatile ("jal ra, 1f\\nj 2f\\n1: ret\\n2:" ::: "ra"); GAP(9); use();', True, SOURCES),
    'certain, one of the two pushed by a store': ('TTI_SFPMAD();\nTTI_SFPSHFT2();', f'PUSH({W["MAD"]:#x}u);\nTTI_SFPSHFT2();', True, ''),
    'certain, pushed by a store and more often': ('TTI_SFPMAD();\nTTI_SFPSHFT2();', f'TTI_SFPMAD();\nTTI_SFPSHFT2();\n{NOPS * 2}PUSH({W["MAD"]:#x}u);\nTTI_SFPSHFT2();', False, 'certain, 2 times, 1 times'),
    # certain, from the same two lines: HAZ-084, SETDMAREG and at once WRCFG of that register. `0: ` and `1: ` say what VALUE is, so only the constant differs
    'same lines, another constant': ('0: set(); use();', '1: set(); use();', True, "certain, from the same lines as in GCC's program: k trisc1 | HAZ-084"),
    'same lines, an unrolled loop': ('set_to(0); use();', 'set_to(0); use(); set_to(1); use(); set_to(2); use();', True, 'does not show that these pairs are safe'),
    'same lines, 1: the compiler\'s': ('sfpi::mad(); sfpi::shft2();', 'sfpi::mad(); sfpi::shft2(); ' + 'nop(); nop(); sfpi::mad(); sfpi::shft2();', False, 'a half that is not hand-written'),
    'same lines, 1: the line names no instruction': (f'0: push({W["SET"]:#x}u + VALUE * 256 + 8); use();', f'1: push({W["SET"]:#x}u + VALUE * 256 + 8); use();', True, SOURCES),
    'same lines, 1: the line has two of them': ('0: set_twice(); use();', '1: set_twice(); use();', True, SOURCES),
    'same lines, 2: GCC\'s pair is from another line': ('0: set_to(0); use();', '1: set(); use();', False, 'no certain pair from these lines'),
    'same lines, 2: GCC\'s has the lines and no pair': ('0: use(); set();', '1: set(); use();', False, 'no certain pair from these lines'),
    'same lines, 3: another half of the register': ('0: set_half(); use();', '1: set_half(); use();', True, SOURCES),
    'same lines, 3: another register for both': ('0: set_register(); use_register();', '1: set_register(); use_register();', True, SOURCES),
    'same lines, 4: as many between': ('0: set(); GAP(3); use();', '1: set(); GAP(3); use();', True, "3 instructions between, 3 in GCC's"),
    'same lines, 4: one more': ('0: set(); GAP(3); use();', '1: set(); GAP(4); use();', True, "4 instructions between, 3 in GCC's"),
    'same lines, 4: one fewer': ('0: set(); GAP(3); use();', '1: set(); GAP(2); use();', True, SOURCES),
    'same lines, 4: one of three has fewer': ('set_to(0); GAP(3); use();', 'set_to(0); GAP(3); use(); set_to(1); GAP(2); use(); set_to(2); GAP(3); use();', True, SOURCES),
    'same lines, 4: the shortest way counts': ('0: set(); GAP(9); use();', '1: set(); GAP(1); if (any) { GAP(12); } use();', True, SOURCES),
    'same lines, 4: the way goes round a loop': ('0: while (any) { use(); GAP(3); set(); }', '1: while (any) { use(); GAP(3); set(); }', True, SOURCES),
    'same lines, 4: a REPLAY between': (f'0: set(); WORD({W["PLAY"]:#x}u); use();', f'1: set(); WORD({W["PLAY"]:#x}u); use();', True, SOURCES),
    # TWO_WAYS: three instructions on one way, and on the other what is named. In assembly, so that both ways go forward whatever the compiler does
    'same lines, 4: a REPLAY on one of two ways': (f'0: set(); TWO_WAYS(".ttinsn {W["PLAY"]:#x}"); use();', f'1: set(); TWO_WAYS(".ttinsn {W["PLAY"]:#x}"); use();', True, SOURCES),
    'same lines, 4: a MOP on one of two ways': (f'0: set(); TWO_WAYS(".ttinsn {W["MOP"]:#x}"); use();', f'1: set(); TWO_WAYS(".ttinsn {W["MOP"]:#x}"); use();', True, SOURCES),
    'same lines, 4: a call on one of two ways': (f'0: set(); TWO_WAYS("jal ra, other"); use();', f'1: set(); TWO_WAYS("jal ra, other"); use();', True, SOURCES),
    'same lines, 4: a REPLAY pushed by a store on one of two ways': (f'0: set(); if (any) {{ GAP(3); }} else {{ PUSH({W["PLAY"]:#x}u); }} use();', f'1: set(); if (any) {{ GAP(3); }} else {{ PUSH({W["PLAY"]:#x}u); }} use();', True, SOURCES),
    'same lines, 4: a REPLAY on one of two ways, in GCC\'s only': (f'0: set(); if (any) {{ GAP(3); }} else {{ WORD({W["PLAY"]:#x}u); }} use();', '1: set(); GAP(9); use();', True, SOURCES),
    # measured on the card: exactly this pair, in the evidence files that gate_compare.py names. Fewer instructions between than in GCC's, so nothing else allows it
    'measured: the pair': ('measured_set(); GAP(3); measured_use();', 'measured_set(); measured_use();', True, 'measured, not seen on one chip: k trisc1 | HAZ-084'),
    'measured: another constant in one operand': ('2: measured_set(); GAP(3); measured_use();', '2: measured_set(); measured_use();', True, SOURCES),
    'measured: one half without a source line that names it': ('sfpi::measured_set(); GAP(3); measured_use();', 'sfpi::measured_set(); nop(); nop(); measured_use(); sfpi::measured_set(); measured_use();', True, SOURCES),
    'measured: GCC\'s program lacks the pair': ('nop();', 'measured_set(); measured_use();', False, 'certain, 1 times, 0 times'),
    'measured, HAZ-021: with the STALLWAIT': ('measured_config(); measured_stall(); GAP(3); measured_macro();', 'measured_config(); measured_stall(); measured_macro();', True, 'measured, not seen on one chip: k trisc1 | HAZ-021'),
    'measured, HAZ-021: without it': ('measured_config(); GAP(3); measured_macro();', 'measured_config(); measured_macro();', True, SOURCES),
    'measured, HAZ-021: on one of two ways': ('measured_config(); GAP(9); measured_macro();', 'measured_config(); if (any) { measured_stall(); } else { GAP(2); } measured_macro();', True, SOURCES),
    'measured, the step of matmul': (STEP_FAR, STEP, True, 'measured, not seen on one chip: k trisc1 | HAZ-083'),
    'measured, the step of matmul: no ADDDMAREG': (STEP_FAR, STEP.replace('step_add(); ', ''), True, SOURCES),
    'measured, the step of matmul: no STALLWAIT': (STEP_FAR, STEP.replace('step_stall(); ', ''), False, 'certain'),
    'measured, the step of matmul: a STALLWAIT that waits for another unit': (STEP_FAR, STEP.replace('step_stall', 'step_stall_for_math'), False, 'certain'),
    'measured, the step of matmul: ADDDMAREG of another register': (STEP_FAR, STEP.replace('step_add', 'step_add_13'), True, SOURCES),
    'measured, the step of matmul: the other order': (STEP_FAR, 'step_read(); step_stall(); step_add(); step_write();', False, 'certain'),
    'measured, the step of matmul: one of two ways without them': (STEP.replace('step_write', 'GAP(9); step_write'), 'unsigned x = any; step_read(); if (x) { step_add(); step_stall(); } else { GAP(1); } step_write();', True, SOURCES),
    'outside the word: the upper half, a word of 16 bits': ('out_set(); GAP(3); out_use();', 'out_set(); out_use();', True, 'the word does not hold what the pair changes: k trisc1 | HAZ-084'),
    'outside the word: some of its bits are in the word': ('out_set_1(); GAP(3); out_use_18();', 'out_set_1(); out_use_18();', True, SOURCES),
    'outside the word: the lower half': ('out_set_low(); GAP(3); out_use();', 'out_set_low(); out_use();', True, SOURCES),
    'outside the word: both halves, and the lower one keeps its verdict': ('out_set_low(); out_set(); GAP(3); out_use();', 'out_set_low(); out_set(); out_use();', False, 'an earlier writer of the same register'),
    'outside the word: the lower half has its own wait': ('out_set_low(); wait_scalar(); out_set(); GAP(3); out_use();', 'out_set_low(); wait_scalar(); out_set(); out_use();', True, 'the word does not hold what the pair changes: k trisc1 | HAZ-084'),
    'outside the word: WRCFG of 128 bits': ('out_set(); GAP(3); out_use_128();', 'out_set(); out_use_128();', True, SOURCES),
    'outside the word: a word that the card was not asked about': ('out_set(); GAP(3); out_use_1a();', 'out_set(); out_use_1a();', True, SOURCES),
    # The first list of pairs from Inkling's kernels lacked those that LLVM only records for a REPLAY, since the search left recorded code out (28 December)
    'a pair that is only recorded': ('nop();', f'WORD({RECORD:#x}u); set(); use();', False, 'HAZ-084'),
    'same lines, 4: two ways without any of these': ('0: set(); if (any) { GAP(3); } else { GAP(5); } use();', '1: set(); if (any) { GAP(3); } else { GAP(5); } use();', True, "certain, from the same lines"),
    'same lines, 4: a REPLAY on a way that ends': (f'0: set(); if (any) {{ WORD({W["PLAY"]:#x}u); while (1); }} GAP(3); use();', f'1: set(); if (any) {{ WORD({W["PLAY"]:#x}u); while (1); }} GAP(3); use();', True, "certain, from the same lines"),
    'code that the checker never came to': ('TTI_SEMGET();', 'TTI_SEMGET();\nif (any) { asm volatile ("jr %0" :: "r" (any)); TTI_SEMGET(); }', True, 'never came to'),
    # possible: HAZ-059, ZEROACC or SFPMAD and then SEMGET without a STALLWAIT
    'possible, the same': ('TTI_ZEROACC();\nTTI_SEMGET();', 'TTI_ZEROACC();\nTTI_SEMGET();', True, ''),
    'possible, more often, hand-written': ('TTI_ZEROACC();\nTTI_SEMGET();', 'TTI_ZEROACC();\nTTI_SEMGET();\n' * 2, True, ''),
    'possible, the operand unknown in GCC\'s': ('TTI_ZEROACC();\nTT_SEMGET(any);', 'TTI_ZEROACC();\nTTI_SEMGET();', True, ''),
    'possible, the operand unknown in LLVM\'s': ('TTI_ZEROACC();\nTTI_SEMGET();', 'TTI_ZEROACC();\nTT_SEMGET(any);', True, ''),
    'possible, GCC\'s has the word elsewhere': ('TTI_SEMGET_4();\nTTI_ZEROACC();\nTTI_SEMGET();\nif (any) asm volatile ("" :: "r" (0));', 'TTI_ZEROACC();\nTTI_SEMGET_4();', True, ''),
    'possible, the operands differ': ('TTI_ZEROACC();\nTTI_SEMGET();', 'TTI_ZEROACC();\nTTI_SEMGET_4();', False, 'the operands differ'),
    'possible, no pair of these opcodes': ('TTI_SFPMAD();\nTTI_SEMGET();', 'TTI_ZEROACC();\nTTI_SEMGET();', False, 'no pair of this row and these opcodes'),
    'possible, no pair of this row': ('TTI_SEMGET();', 'TTI_ZEROACC();\nTTI_SEMGET();', False, 'no pair of this row and these opcodes'),
    'possible, the compiler\'s, the same in GCC\'s': ('sfpi::mad();\nTTI_SEMGET();', 'sfpi::mad();\nTTI_SEMGET();', True, ''),
    'possible, the compiler\'s, not in GCC\'s': ('TTI_SEMGET();', 'sfpi::mad();\nTTI_SEMGET();', False, 'no pair of this row and these opcodes'),
    'possible, the compiler\'s, more often': ('sfpi::mad();\nTTI_SEMGET();', 'sfpi::mad();\nTTI_SEMGET();\n' * 2, False, 'not hand-written'),
    'possible, the compiler\'s, another register': ('TTI_SFPMAD();\nTTI_SEMGET();\nTTI_SFPMAD_5();', f'WORD({W["MAD2"]:#x}u); /* sfpi */\nTTI_SEMGET();', False, 'not hand-written'),
    'possible, the origin unknown, more often': ('TTI_SFPMAD();\nTTI_SEMGET();', f'WORD({W["MAD"]:#x}u);\nTTI_SEMGET();\n' * 2, False, 'not hand-written'),
    # written by the source: the word is known in LLVM's program only. `any: ` and `4: ` say what VALUE is in the line that both programs share
    'written, GCC\'s word is unknown': ('any: zero(); get();', '0: zero(); get();', True, 'written by the source'),
    'written, a line with two instructions': ('any: pushes_two(); get();', '0: pushes_two(); get();', False, 'no pair of this row and these opcodes'),
    'written, several words from one line': ('any: zero(); get();', '0: zero_of(0); get(); zero_of(1); get(); zero_of(2); get();', True, 'written by the source'),
    'more copies of a line with two instructions in the unpack program': ('any: pushes_two();', '0: pushes_two();', True, 'written by the source', 'trisc0'),
    'written, the other order in GCC\'s': ('any: get(); zero();', '0: zero(); get();', False, 'no pair of this row and these opcodes'),
    'written, a wait between in GCC\'s': (f'any: zero(); WORD({W["STALL"]:#x}u); get();', '0: zero(); get();', False, 'no pair of this row and these opcodes'),
    'written, GCC\'s word is known and another': ('4: zero(); get();', '0: zero(); get();', True, SOURCES),
    'written, another line in GCC\'s': (f'any: push({W["ZERO"]:#x}u + VALUE); get();', '0: zero(); get();', False, 'no pair of this row and these opcodes'),
    'written, the line names no instruction': ('any: zero_without_a_name(); get();', '0: zero_without_a_name(); get();', False, 'no pair of this row and these opcodes'),
    'written, one half is the compiler\'s': ('any: sfpi::push_mad(VALUE); get();', '0: sfpi::push_mad(VALUE); get();', False, 'no pair of this row and these opcodes'),
    'written, but certain': ('any: mad(); TTI_SFPSHFT2();', '0: mad(); TTI_SFPSHFT2();', False, 'certain, 1 times, 0 times'),
    'more copies of a named line in the unpack program': ('nop();', 'nop(); nop();', True, 'written by the source', 'trisc0'),
    'more copies of a line without a name there': ('nop_without_a_name();', 'nop_without_a_name(); nop_without_a_name();', False, 'another thread\'s vector instruction', 'trisc0'),
    'a vector instruction in the unpack program': ('TTI_SEMGET();', 'TTI_SEMGET();\nTTI_SFPNOP();', False, 'another thread\'s vector instruction', 'trisc0'),
    'the same in GCC\'s unpack program': ('TTI_SFPNOP();', 'TTI_SFPNOP();', True, '', 'trisc0'),
    'the same in the pack program': ('TTI_SEMGET();', 'TTI_SEMGET();\nTTI_SFPNOP();', False, 'another thread\'s vector instruction', 'trisc2'),
    'the same in a data movement program': ('TTI_SEMGET();', 'TTI_SEMGET();\nTTI_SFPNOP();', False, 'another thread\'s vector instruction', 'brisc'),
    'the same in the math program': ('TTI_SEMGET();', 'TTI_SEMGET();\nTTI_SFPNOP();', True, ''),
    'the compiler\'s, on a way that is shown': (slots(4, 'sfpi::mad();', 'TTI_SFPNOP();'), slots(4, 'sfpi::mad();', 'sfpi::shft2();'), False, 'certain, 1 times, 0 times'),
    'the compiler\'s, on a way that nobody has shown': (slots(12, 'sfpi::mad();', 'TTI_SFPNOP();'), slots(12, 'sfpi::mad();', 'sfpi::shft2();'), True, 'contents taken one by one: k trisc1 | HAZ-011'),
    'the same beside a pair that is shown': (slots(12, 'sfpi::mad();', 'TTI_SFPNOP();'), slots(12, 'sfpi::mad();', 'sfpi::shft2();') + '\n' + NOPS * 2 + 'sfpi::mad();\nsfpi::shft2();', False, 'certain, 1 times, 0 times'),
    'no program of GCC': (None, 'TTI_ZEROACC();\nTTI_SEMGET();', False, 'no program of GCC'),
}

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--cc', default=GXX)
a = ap.parse_args()
bad = 0
if a.cc != GXX:      # From clang's code the checker can show this way, and it is one: two bits of `any` decide on its own. So the pair is certain there, and the compiler's
    g, l, *_ = CASES['the compiler\'s, on a way that nobody has shown']
    CASES['the compiler\'s, on a way that nobody has shown'] = g, l, False, 'certain, 1 times, 0 times'


CLANG = [] if a.cc == GXX else ['--target=riscv32-unknown-elf', '-fuse-ld=lld']       # as checks/cc/setup calls it


def link(gate, body, folder, more=(), out='trisc1'):
    os.makedirs(folder)
    with open(f'{folder}/case.cpp', 'w') as f:
        value, _, rest = body.partition(': ') if re.match(r'(any|\d): ', body) else ('0', '', body)
        f.write(HEAD.replace('BODY', rest).replace('VALUE_HERE', value))
    return subprocess.run([f'{gate}/clang++', *more, '-mcpu=tt-bh-tensix', '-O2', '-g', '-nostdlib', '-ffreestanding', f'{folder}/case.cpp', '-o', f'{folder}/{out}.elf'], capture_output=True, text=True)


with tempfile.TemporaryDirectory() as t:
    for i, (name, (gcc, llvm, may, text, *proc)) in enumerate(CASES.items()):
        proc = proc[0] if proc else 'trisc1'
        d = f'{t}/{i}'
        subprocess.run([f'{HERE}/gate.sh', f'{d}/gcc', GXX, 'record'], check=True)
        r = link(f'{d}/gcc', gcc or 'TTI_SFPNOP();', f'{d}/ref/kernels/{"k" if gcc else "other"}/1/{proc}')
        if r.returncode:
            sys.exit(f'{name}: GCC\'s side does not link: {r.stderr[:400]}')
        subprocess.run([f'{HERE}/gate.sh', f'{d}/llvm', a.cc, f'{d}/gcc'], check=True)
        r = link(f'{d}/llvm', llvm, f'{d}/test/kernels/k/2/{proc}', CLANG)
        there = os.path.exists(f'{d}/test/kernels/k/2/{proc}/trisc1.elf')
        if not os.path.exists(f'{d}/llvm/log'):
            sys.exit(f'{name}: LLVM\'s side does not link: {r.stderr[:600]}')
        with open(f'{d}/llvm/log') as f:
            judged = 'error' not in f.read()
        ok = judged and (r.returncode == 0) == there == may and text in r.stderr
        bad += not ok
        print(f'{"ok  " if ok else "FAIL"} {name}: {"linked" if there else "refused"}' + ('' if ok else f'\n     {r.stderr[:500]}'))
    # A checker that gives no verdict must not let anything through
    subprocess.run([f'{HERE}/gate.sh', f'{t}/x', '/bin/true', 'refuse'], check=True)
    with open(f'{t}/trisc1.elf', 'w') as f:
        f.write('not an ELF')
    r = subprocess.run([f'{t}/x/clang++', '-o', f'{t}/trisc1.elf'], capture_output=True, text=True)
    ok = r.returncode and not os.path.exists(f'{t}/trisc1.elf')
    bad += not ok
    print('ok   no verdict: refused' if ok else f'FAIL no verdict: {r.stderr[:300]}')
    # Without GCC's program every certain pair is refused, also one that GCC's program has too
    r = link(f'{t}/x2', 'set(); use();', f'{t}/x2_', CLANG) if not subprocess.run([f'{HERE}/gate.sh', f'{t}/x2', a.cc, 'refuse']).returncode else None
    ok = r and r.returncode and not os.path.exists(f'{t}/x2_/trisc1.elf')
    bad += not ok
    print('ok   mode refuse: a certain pair is refused' if ok else f'FAIL mode refuse: {r and r.stderr[:300]}')
    # The same file again is not read by the checker a second time, and is refused again
    first = [open(f'{t}/x2/found/{x}').read() for x in sorted(os.listdir(f'{t}/x2/found')) if x.endswith('.json')]
    for x in os.listdir(f'{t}/x2/found'):
        if x.endswith('.json'):
            os.remove(f'{t}/x2/found/{x}')      # only the checker writes it
    shutil.rmtree(f'{t}/x2_')       # the same path again, since the debug information names it
    r = link(f'{t}/x2', 'set(); use();', f'{t}/x2_', CLANG)
    lines = open(f'{t}/x2/log').read().splitlines()
    ok = first and r.returncode and not os.path.exists(f'{t}/x2_/trisc1.elf') and len(lines) == 2 and lines[0] == lines[1] and not [x for x in os.listdir(f'{t}/x2/found') if x.endswith('.json')]
    bad += not ok
    print('ok   the same file again: refused, and not judged twice' if ok else f'FAIL the same file again: {r.stderr[:300]} {lines}')
    # A compiler marked as making wrong code builds nothing, also if the mark comes after the gate
    os.makedirs(f'{t}/marked/bin')
    os.symlink('/bin/true', f'{t}/marked/bin/clang++')
    subprocess.run([f'{HERE}/gate.sh', f'{t}/y', f'{t}/marked/bin/clang++', 'record'], check=True)
    before = subprocess.run([f'{t}/y/clang++', '--version']).returncode
    with open(f'{t}/marked/DO-NOT-USE', 'w') as f:
        f.write('planted')
    r = subprocess.run([f'{t}/y/clang++', '--version'], capture_output=True, text=True)
    named = [compiler.forbidden(x) is not None for x in (f'--cc {t}/marked/bin/clang++', f"bash -c 'x --cc={t}/marked/bin/clang++; y'", f'--cc {t}/y/clang++', f'--cc {t}/x/clang++')]
    ok = before == 0 and r.returncode and 'planted' in r.stderr and named == [True, True, True, False]
    bad += not ok
    print('ok   DO-NOT-USE: refused' if ok else f'FAIL DO-NOT-USE: {before} {r.returncode} {named} {r.stderr[:300]}')
    # Objects, for V2 and V3: any finding refuses, a possible one too, and an ELF file is none of this mode's business
    got = {}
    for how in ('objects', 'objects:HAZ-059'):
        subprocess.run([f'{HERE}/gate.sh', f'{t}/{how}', a.cc, how], check=True)
    for what, body, how in (('clean', 'TTI_SFPMAD();\n' + NOPS + 'TTI_SFPSHFT2();', 'objects'), ('certain', 'TTI_SFPMAD();\nTTI_SFPSHFT2();', 'objects'), ('possible', 'TTI_ZEROACC();\nTTI_SEMGET();', 'objects'),
                            ('left out', 'TTI_ZEROACC();\nTTI_SEMGET();', 'objects:HAZ-059'), ('another row', 'TTI_SFPMAD();\nTTI_SFPSHFT2();\nTTI_SEMGET();', 'objects:HAZ-059')):
        with open(f'{t}/{what}.cpp', 'w') as f:
            f.write(HEAD.replace('BODY', body).replace('VALUE_HERE', '0'))
        r = subprocess.run([f'{t}/{how}/clang++', *CLANG[:1], '-mcpu=tt-bh-tensix', '-O2', '-ffreestanding', '-c', f'{t}/{what}.cpp', '-o', f'{t}/{what}.o'], capture_output=True, text=True)
        got[what] = r.returncode == 0 and os.path.exists(f'{t}/{what}.o'), 'missing wait' in r.stderr
    ok = got == {'clean': (True, False), 'certain': (False, True), 'possible': (False, True), 'left out': (True, False), 'another row': (False, True)}
    bad += not ok
    print('ok   objects: any finding is refused, but not of a row that is left out' if ok else f'FAIL objects: {got}')
    # Which program of GCC a program is compared with, by its path
    want = {'/t/kernels/k/77/trisc1/trisc1.1_2.elf': ('k', 'trisc1'), '/t/_out/brisc_mm.elf': ('brisc_mm', 'brisc'), '/t/sources/a_test.cpp/0123456789abcdef99/elf/math.elf': ('a_test.cpp/0123456789abcdef', 'trisc1'),
            '/t/sources/a_test.cpp/0123456789abcdef99/elf/unpack.elf': ('a_test.cpp/0123456789abcdef', 'trisc0'), '/t/sources/fused_tests/a.cpp/0123456789abcdef99/elf/pack.elf': ('fused_tests/a.cpp/0123456789abcdef', 'trisc2'), '/t/shared/elf/brisc.elf': ('v4a', 'brisc'), '/tmp/v5-a1/k/inkling/reader/123/ncrisc/ncrisc.elf': ('reader', 'ncrisc'), '/tmp/v5-a1/k/inkling/c/123/trisc2/trisck.o': ('c', 'trisc2'), '/t/shared/elf/other.elf': None}
    odd = {p: gate_compare.name(p) for p, w in want.items() if gate_compare.name(p) != w}
    bad += bool(odd)
    print('ok   names: tt-metal, the user\'s engine, V4a' if not odd else f'FAIL names: {odd}')
    # A whole engine, judged with --all-there-is: another thread's vector instructions are allowed if nothing can be an SFPLOADMACRO, and equal images need no verdict
    LOAD = f'WORD({T["SFPLOADMACRO"].encode(dict(vd=1, mod0=4, addr_mod=7)):#x}u);'
    quiet, extra, near = 'TTI_SEMGET();', 'TTI_SEMGET();\nTTI_SFPNOP();', 'TTI_SFPMAD();\nTTI_SFPSHFT2();'
    for n, (name, gcc, llvm, math, bins, flag, may, text) in enumerate((
            ('no SFPLOADMACRO', quiet, extra, quiet, None, True, True, 'none of the 2 programs'),
            ('the same, one program at a time', quiet, extra, quiet, None, False, False, 'refused 1'),
            ('the math program uses SFPLOADMACRO', quiet, extra, LOAD, None, True, False, 'trisc1 uses SFPLOADMACRO'),
            ('the data movement program pushes one', quiet, extra + f'\nPUSH({T["SFPLOADMACRO"].encode({}):#x}u);', quiet, None, True, False, 'brisc uses SFPLOADMACRO'),
            ('it pushes a word that could be one', quiet, extra + '\nPUSH(any);', quiet, None, True, False, 'could be SFPLOADMACRO'),
            ('it pushes an unknown operand', quiet, extra + '\nTT_SEMGET(any);', quiet, None, True, True, 'none of the 2 programs'),
            ('a certain finding, other images', quiet, near, quiet, (b'1', b'2'), True, False, 'refused 1'),
            ('a certain finding, the same image', quiet, near, quiet, (b'1', b'1'), True, True, 'the same bytes'))):
        for side, cc, more, body, image in (('gcc', GXX, [], gcc, 0), ('llvm', a.cc, CLANG, llvm, 1)):
            d = f'{t}/engine{n}/{side}'
            subprocess.run([f'{HERE}/gate.sh', f'{d}/gate', cc, 'record'], check=True)
            for proc, text_ in (('brisc', body), ('trisc1', math)):
                r = link(f'{d}/gate', text_, f'{d}/{proc}/_out', more, f'{proc}_x')
                if r.returncode or not os.path.exists(f'{d}/{proc}/_out/{proc}_x.elf'):
                    sys.exit(f'{name}: {side} does not link: {r.stderr[:400]}')
            if bins:
                with open(f'{d}/brisc/_out/brisc_x.bin', 'wb') as f:
                    f.write(bins[image])
        r = subprocess.run([f'{HERE}/gate_compare.py', *['--all-there-is'] * flag, f'{t}/engine{n}/llvm/gate', f'{t}/engine{n}/gcc/gate'], capture_output=True, text=True)
        ok = (r.returncode == 0) == may and text in r.stdout and not r.stderr
        bad += not ok
        print(f'{"ok  " if ok else "FAIL"} engine, {name}: {"allowed" if r.returncode == 0 else "refused"}' + ('' if ok else f'\n     {r.stdout[-700:]} {r.stderr[-400:]}'))
    # Vector instructions of a kernel's own pack program: they pass if none of its three programs can have an SFPLOADMACRO, and GCC's program has some from the same source lines
    own = '0: own_vector(); nop(); nop();'
    for n, (name, gcc, llvm, math, may, text) in enumerate((
            ('from the same line, nothing beside it', own, own.replace('0: ', '1: '), quiet, True, 'own vector instructions, and no SFPLOADMACRO beside them'),
            ('an SFPLOADMACRO beside it', own, own.replace('0: ', '1: '), LOAD, False, 'refused 1'),
            ('a word that could be one beside it', own, own.replace('0: ', '1: '), 'PUSH(any);', False, 'refused 1'),
            ('its source line names another instruction', own, own.replace('0: ', '1: '), 'TT_ZEROACC(any);', True, 'own vector instructions, and no SFPLOADMACRO beside them'),
            ('its line names SFPSWAP, one opcode below', own, own.replace('0: ', '1: '), 'TT_SFPSWAP(any);', False, 'refused 1'),
            ('the math program is not there', own, own.replace('0: ', '1: '), None, False, 'refused 1'),
            ('from another line', own, own + '\nsfpi::shft2();', quiet, False, 'refused 1'))):
        for side, cc, more, body in (('gcc', GXX, [], gcc), ('llvm', a.cc, CLANG, llvm)):
            d = f'{t}/kernel{n}/{side}'
            subprocess.run([f'{HERE}/gate.sh', f'{d}/gate', cc, 'record'], check=True)
            for proc, text_ in (('trisc0', quiet), ('trisc1', math), ('trisc2', body)):
                if text_ is not None and link(f'{d}/gate', text_, f'{d}/kernels/k/1/{proc}', more, proc).returncode:
                    sys.exit(f'{name}: {side} does not link')
        r = subprocess.run([f'{HERE}/gate_compare.py', f'{t}/kernel{n}/llvm/gate', f'{t}/kernel{n}/gcc/gate'], capture_output=True, text=True)
        ok = (r.returncode == 0) == may and text in r.stdout and not r.stderr
        bad += not ok
        print(f'{"ok  " if ok else "FAIL"} own vector instructions, {name}: {"allowed" if r.returncode == 0 else "refused"}' + ('' if ok else f'\n     {r.stdout[-900:]} {r.stderr[-400:]}'))
    # SFPI's headers lie in a folder with any name, and not in the same one for both compilers. The line that asked for the instruction is the one outside them, also when the folder is gone
    def headers(side, cc, more, above):      # above: how many lines the header has above it, and how many more such instructions the program has
        d = f'{t}/headers/{side}'
        os.makedirs(f'{d}/tc-1/include')
        with open(f'{d}/tc-1/include/lib.h', 'w') as f:
            f.write('\n' * above + f'namespace sfpi {{\ntemplate <int N> [[gnu::always_inline]] inline void of_header() {{\nasm volatile (".ttinsn %0" :: "i" ({W["MAD"]:#x}u));\n}}\n}}\n')
        subprocess.run([f'{HERE}/gate.sh', f'{d}/gate', cc, 'record'], check=True)
        for proc, text_ in (('trisc0', quiet), ('trisc1', quiet), ('trisc2', f'{above}: if (VALUE) sfpi::of_header<1>(); nop(); nop(); sfpi::of_header<1>();\nnop(); nop();')):
            if link(f'{d}/gate', text_, f'{d}/kernels/k/1/{proc}', [*more, '-include', f'{d}/tc-1/include/lib.h'], proc).returncode:
                sys.exit(f'headers: {side} does not link')
        elf = f'{d}/kernels/k/1/trisc2/trisc2.elf'
        shutil.rmtree(f'{d}/tc-1')
        subprocess.run([f'{HERE}/gate_read.py', elf, f'{d}/gone'], check=True, capture_output=True, env=dict(os.environ, LLVM_SYMBOLIZER=f'{os.path.dirname(os.path.realpath(cc))}/llvm-symbolizer'))
        with open(f'{d}/gate/log') as f:
            digest = next(l.split('\t')[2] for l in f if l.rstrip('\n').endswith(elf))
        there, gone = (json.load(open(x))['asked_by'] for x in (f'{d}/gate/found/{digest}.json', f'{d}/gone.json'))
        return there, gone
    asked = headers('gcc', GXX, [], 0), headers('llvm', a.cc, CLANG, 1)
    r = subprocess.run([f'{HERE}/gate_compare.py', f'{t}/headers/llvm/gate', f'{t}/headers/gcc/gate'], capture_output=True, text=True)
    ok = r.returncode == 0 and 'own vector instructions, and no SFPLOADMACRO beside them' in r.stdout
    bad += not ok
    print('ok   own vector instructions, from a header of SFPI in another folder: allowed' if ok else f'FAIL own vector instructions, from a header of SFPI in another folder: {r.stdout[-900:]} {r.stderr[-400:]}')
    ok = all(there == gone and any('of_header' in x for x in there.values()) for there, gone in asked)
    bad += not ok
    print('ok   who asked for a vector instruction, with the headers and without them' if ok else f'FAIL who asked for a vector instruction: {asked}')
    # A failed run, a run on the simulator and a missing file measure nothing
    said = {}
    for n, (result, target) in enumerate((('pass', 'card'), ('fail', 'card'), ('pass', 'simulator'))):
        with open(f'{t}/run{n}.json', 'w') as f:
            json.dump(dict(check='same_lines', result=result, target=target, notes='never wrong: HAZ-084 0x1 0x2, HAZ-021 0x3 0x4 if SETC16 and 0x5 stand between'), f)
        said[result, target] = gate_compare.measured_pairs((f'{t}/run{n}.json',))
    # The bits of a word count only from a passed run on the card, and only if cfg_defines.h names the same
    bits = {}
    for n, (result, target, header) in enumerate((('pass', 'card', '0xffff'), ('pass', 'card', '0x1ffff'), ('fail', 'card', '0xffff'), ('pass', 'simulator', '0xffff'))):
        with open(f'{t}/bits{n}.json', 'w') as f:
            json.dump(dict(check='same_lines', result=result, target=target, notes=f'Bits on the card: word 0x19 holds 0xffff, cfg_defines.h names {header}'), f)
        bits[n] = gate_compare.bits_on_card((f'{t}/bits{n}.json',))
    ok = bits == {0: {0x19: 0xffff}, 1: {}, 2: {}, 3: {}} and gate_compare.bits_on_card((f'{t}/bits0.json', f'{t}/bits1.json')) == {} and gate_compare.bits_on_card().get(0x19) == 0xffff
    bad += not ok
    print('ok   the bits of the words' if ok else f'FAIL the bits of the words: {bits} {gate_compare.bits_on_card()}')
    # A variant of V4a runs alone, and a word counts as the instruction that its source line names: B6's cases, and one for an operand that carries into the opcode
    P = lambda macro=False, maybe=(), **lines: dict(macro=macro, maybe_macro=list(maybe), unknown={k[1:]: v for k, v in lines.items()}, found=[], vector=[])
    A = lambda **more: {('a.cpp/1', p): [more.get(p) or P()] for p in ('trisc0', 'trisc1', 'trisc2') if more.get(p, 1)} | ({} if 'starter' in more else {('v4a', 'brisc'): [P()]})
    L = lambda *lines: A(trisc1=P(maybe=[16], _16=['x.h:1 ' + x for x in lines]))
    for name, programs, want in VARIANTS(P, A, L):
        got = gate_compare.variants(programs)['a.cpp/1']
        ok = got == [] if want is None else any(want in x for x in got)
        bad += not ok
        print(f'{"ok  " if ok else "FAIL"} variant, {name}: {"allowed" if not got else "refused"}' + ('' if ok else f' {got}'))
    ok = said == {('pass', 'card'): {('HAZ-084', 1, 2): None, ('HAZ-021', 3, 4): 5}, ('fail', 'card'): {}, ('pass', 'simulator'): {}} and not gate_compare.measured_pairs((f'{t}/none.json',)) and len(gate_compare.measured_pairs()) == 13
    bad += not ok
    print('ok   the list of measured pairs' if ok else f'FAIL the list of measured pairs: {said} {gate_compare.measured_pairs()}')
    # The count of V4a's variants. A refused program must not hide that another one of the same variant does not link (28 December: four variants of topk_xl)
    good, wait, no_link = 'TTI_SFPNOP();', 'TTI_SFPMAD();\nTTI_SFPSHFT2();', 'extern void nowhere(); nowhere();'
    variants = {'1': (good, good), '2': (wait, good), '3': (wait, no_link), '4': (good, no_link), '5': None}      # the unpack and the math program. The fifth is never tried by LLVM
    subprocess.run([f'{HERE}/gate.sh', f'{t}/v4a/gcc', GXX, 'record'], check=True)
    parts, linked = ('unpack', 'math'), {}
    for v in variants:
        for part in parts:
            linked[v, part, 'gcc'] = link(f'{t}/v4a/gcc', good, f'{t}/v4a/ref{part}/sources/a_test.cpp/{v * 64}/elf', out=part).returncode == 0
    subprocess.run([f'{HERE}/gate.sh', f'{t}/v4a/llvm', a.cc, f'{t}/v4a/gcc'], check=True)
    for v, bodies in variants.items():
        for i, part in enumerate(parts if bodies else ()):
            linked[v, part, 'llvm'] = link(f'{t}/v4a/llvm', bodies[i], f'{t}/v4a/test{part}/sources/a_test.cpp/{v * 64}/elf', CLANG, part).returncode == 0
    with open(f'{t}/v4a/llvm/failed') as f:
        failed = f.read().splitlines()
    ok = [k for k, v in linked.items() if not v] == [('2', 'unpack', 'llvm'), ('3', 'unpack', 'llvm'), ('3', 'math', 'llvm'), ('4', 'math', 'llvm')] and len(failed) == 2 and all(
        f'/{v * 64}/elf/math.elf\t' in x and 'nowhere' in x for v, x in zip('34', failed))
    bad += not ok
    print('ok   a program that does not link is written down, also beside a refused one' if ok else f'FAIL failed builds: {linked} {failed}')

    def count(which, old=False):
        d = f'{t}/v4a/count{which}{old}'
        for side in ('gcc', 'llvm'):
            os.makedirs(f'{d}/{side}')
            with open(f'{d}/{side}/a.jsonl', 'w') as f, open(f'{d}/job', 'w') as log:
                for v in which:
                    said = '' if v == '1' or side == 'gcc' else f'\u2a2f test_a.py::t{v} Error type: FileNotFoundError / /x/sources/a_test.cpp/{v * 64}/elf has no unpack.elf: the variant did not compile, so it is not run'
                    f.write(json.dumps(dict(id=f'test_a.py::t{v}', outcome='failed' if said else 'passed', reason=said)) + '\n')
                    log.write(said + '\n')
            shutil.copytree(f'{t}/v4a/{side}', f'{d}/{side}-gate', symlinks=True)
            with open(f'{t}/v4a/{side}/log') as f, open(f'{d}/{side}-gate/log', 'w') as log:
                log.writelines(x for x in f if any(f'/{v * 64}/' in x for v in which))
        if '3' not in which:
            open(f'{d}/llvm-gate/failed', 'w').close()
        if old:
            os.remove(f'{d}/llvm-gate/failed')
            shutil.copy(f'{d}/job', f'{d}/llvm/test_a.log')
            with open(f'{d}/llvm/test_a.log', 'a') as f:
                f.write('gate: error: refused, planted\n')
        return subprocess.run([f'{HERE}/v4a_ran.py', '--cc', a.cc, '--log', f'{d}/job', f'{d}/llvm', f'{d}/gcc', f'{d}/llvm-gate', f'{d}/gcc-gate'], capture_output=True, text=True, env=dict(os.environ, EVIDENCE='off'))

    for name, r, code, numbers, tests in (
            ('all five kinds', count('12345'), 1, '5 variants: 1 ran with LLVM. 1 refused by the gate. 2 do not build, the gate refused 1 of them too. 1 not reached', "'does not build': 2"),
            ('the same from a gate that wrote no list', count('12345', True), 1, '5 variants: 1 ran with LLVM. 1 refused by the gate. 2 do not build, the gate refused 1 of them too. 1 not reached', "'does not build': 2"),
            ('one ran and one refused: fails, and says why', count('12'), 1, '2 variants: 1 ran with LLVM. 1 refused by the gate. 0 do not build, the gate refused 0 of them too. 0 not reached', 'FAIL refused by the gate | a_test.cpp | HAZ-011 | sfpmad -> sfpshft2 | '),
            ('one ran and nothing refused: passes', count('1'), 0, '1 variants: 1 ran with LLVM. 0 refused by the gate. 0 do not build, the gate refused 0 of them too. 0 not reached', "'passed': 1")):
        ok = r.returncode == code and numbers in r.stdout and tests in r.stdout
        bad += not ok
        print(f'ok   the count, {name}' if ok else f'FAIL the count, {name}: {r.returncode} {r.stdout[:900]} {r.stderr[-600:]}')
    # The numbers by processor, from a check that builds one program of each kind in V5's folders
    kinds = {'brisc': good, 'ncrisc': wait, 'trisc1': no_link, 'trisc2': good}
    subprocess.run([f'{HERE}/gate.sh', f'{t}/procs-gcc', GXX, 'record'], check=True)
    for proc in kinds:
        link(f'{t}/procs-gcc', good, f'{t}/ref/v5-a/k/m/ker/1/{proc}', out=proc)
    for proc, body in kinds.items():
        os.makedirs(f'{t}/v5-b/k/m/ker/2/{proc}')
        with open(f'{t}/v5-b/k/m/ker/2/{proc}/case.cpp', 'w') as f:
            f.write(HEAD.replace('BODY', body).replace('VALUE_HERE', '0'))
    with open(f'{t}/check.sh', 'w') as f:
        f.write(f'for p in {" ".join(kinds)}; do cd {t}/v5-b/k/m/ker/2/$p && "$2" {" ".join(CLANG)} -mcpu=tt-bh-tensix -O2 -g -nostdlib -ffreestanding case.cpp -o $p.elf; done; exit 0\n')
    r = subprocess.run([f'{HERE}/gated.py', '--cc', a.cc, '--gcc', f'{t}/procs-gcc', '--gate', f'{t}/procs', '--target', 'none', '--', 'bash', f'{t}/check.sh'], capture_output=True, text=True, env=dict(os.environ, EVIDENCE='off'))
    want = ('brisc: 1 build, 0 do not build, 0 refused by the gate, 1 allowed', 'ncrisc: 1 build, 0 do not build, 1 refused by the gate, 0 allowed. Refused, by row (a program can count in several): HAZ-0',
            'trisc1: 0 build, 1 do not build, 0 refused by the gate, 0 allowed', 'trisc2: 1 build, 0 do not build, 0 refused by the gate, 1 allowed')
    ok = all(f'\n{x}' in f'\n{r.stdout}' for x in want)
    bad += not ok
    print('ok   the numbers by processor' if ok else f'FAIL the numbers by processor: {r.stdout[-1500:]} {r.stderr[-900:]}')
    # A compiler for some processors only
    os.makedirs(f'{t}/some/bin')
    os.symlink('/bin/true', f'{t}/some/bin/clang++')
    with open(f'{t}/some/ONLY-FOR', 'w') as f:
        f.write('brisc ncrisc\nplanted for trisc1\n')
    subprocess.run([f'{HERE}/gate.sh', f'{t}/z', f'{t}/some/bin/clang++', 'record'], check=True)
    let = {}
    for proc, path in (('brisc', 'kernels/k/1/brisc'), ('ncrisc', 'kernels/k/1/ncrisc'), ('trisc1', 'kernels/k/1/trisc1'), ('risc', 'kernels/k/1/risc'), ('engine brisc', '_out'), ('nowhere', 'x')):
        os.makedirs(f'{t}/{path}', exist_ok=True)
        elf = f'{t}/{path}/brisc_mm.elf'
        shutil.copy(glob.glob(f'{t}/0/gcc/found/*.elf')[0], elf)
        let[proc] = subprocess.run([f'{t}/z/clang++', '-o', elf], capture_output=True).returncode == 0 and os.path.exists(elf)
    direct = compiler.forbidden(f'check --cc {t}/some/bin/clang++') is not None
    ok = let == {'brisc': True, 'ncrisc': True, 'trisc1': False, 'risc': False, 'engine brisc': True, 'nowhere': False} and direct
    bad += not ok
    print('ok   ONLY-FOR: the named processors only, and not without the gate' if ok else f'FAIL ONLY-FOR: {let} {direct}')
n = len(CASES) + 7 + 8 + 5 + 1 + 7 + 2 + 1 + 1 + len(VARIANTS(lambda *a, **k: {}, lambda **k: {}, lambda *a: {}))
print(f'Gate rule {"FAIL" if bad else "PASS"}: {n - bad} of {n} cases')
sys.exit(bool(bad))
