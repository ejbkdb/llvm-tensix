#!/usr/bin/env python3
"""Generates the LLVM files that follow from spec/instructions.yaml and spec/builtins.yaml.

  gen.py            write the files into $LLVM_SRC
  gen.py --check    compare them with what is there. A difference is an error

It writes: the instruction definitions (RISCVInstrInfoXTTensixGen.td), the intrinsics (IntrinsicsRISCVXTTensix.td), one test per
intrinsic (llvm/test/CodeGen/RISCV/tensix/skeleton/generated/) and tests of the assembler (llvm/test/MC/RISCV/xtttensixbh/generated/).
Expected results in the tests follow from the two tables, not from what LLVM does.
It relies on checks/hazards/table.py to read the instruction table, and on RISCVInstrInfoXTTensix.td for the classes it uses.
FORMS and SELECT below are the only knowledge here that the two tables do not have: which operands the compiler's form of an
instruction has, and which form a builtin uses. The program stops if they disagree with a table.
It leaves out clang's builtins and types, and every intrinsic that is lowered by a pass.
"""
import argparse, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, f'{HERE}/../hazards')
from table import condition, load
import yaml

HEAD = '''//===-- {name} {pad}*- tablegen -*-===//
//
// Part of the LLVM Project, under the Apache License v2.0 with LLVM Exceptions.
// See https://llvm.org/LICENSE.txt for license information.
// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
//
//===----------------------------------------------------------------------===//
//
{text}
//===----------------------------------------------------------------------===//

'''


def head(name, text):
    lines = ''.join(f'// {l}'.rstrip() + '\n' for l in text.strip().split('\n'))
    return HEAD.format(name=name, pad='-' * (51 - len(name)), text=lines + '//')


def mask(bits):
    return sum(1 << b for b in set(bits))


# ---------------------------------------------------------------------------------------------------------------- instructions

# The compiler's forms: name -> (base instruction, operands, fields with a fixed value, flags).
# Operands: old = the old value, tied to the result. src = a source that is overwritten, tied to the result. A field of the base
# otherwise. cc = changes the mask, effects = depends on more than operands and mask, void = no result.
FORMS = {
    'SFPLOAD_CG': ('SFPLOAD', 'old imm13 mod0 addr_mod', {}, 'effects'),
    'SFPLOADI_CG': ('SFPLOADI', 'old imm16 mod0', {}, ''),
    'SFPMOV_CG': ('SFPMOV', 'old vc mod1', {}, ''),
    'SFPMOV_CFG_CG': ('SFPMOV', 'old vc=imm', {'mod1': 8}, 'effects'),
    'SFPMULI_CG': ('SFPMULI', 'src imm16 mod1', {}, ''),
    'SFPADDI_CG': ('SFPADDI', 'src imm16 mod1', {}, ''),
    'SFPDIVP2_CG': ('SFPDIVP2', 'old vc imm12 mod1', {}, ''),
    'SFPEXEXP_CG': ('SFPEXEXP', 'old vc mod1', {}, ''),
    'SFPEXEXP_CC_CG': ('SFPEXEXP', 'old vc mod1', {}, 'cc'),
    'SFPEXMAN_CG': ('SFPEXMAN', 'old vc mod1', {}, ''),
    'SFPIADD_V_CG': ('SFPIADD', 'src vc mod1', {'imm12': 0}, ''),
    'SFPIADD_V_CC_CG': ('SFPIADD', 'src vc mod1', {'imm12': 0}, 'cc'),
    'SFPIADD_I_CG': ('SFPIADD', 'old vc imm12 mod1', {}, ''),
    'SFPIADD_I_CC_CG': ('SFPIADD', 'old vc imm12 mod1', {}, 'cc'),
    'SFPSHFT_V_CG': ('SFPSHFT', 'src vc mod1', {'imm12': 0}, ''),
    'SFPSHFT_I_CG': ('SFPSHFT', 'old vc imm12 mod1', {}, ''),
    'SFPABS_CG': ('SFPABS', 'old vc mod1', {}, ''),
    'SFPAND_CG': ('SFPAND', 'old vb vc', {'mod1': 1}, ''),
    'SFPOR_CG': ('SFPOR', 'old vb vc', {'mod1': 1}, ''),
    'SFPXOR_CG': ('SFPXOR', 'src vc', {}, ''),
    'SFPNOT_CG': ('SFPNOT', 'old vc', {}, ''),
    'SFPLZ_CG': ('SFPLZ', 'old vc mod1', {}, ''),
    'SFPLZ_CC_CG': ('SFPLZ', 'old vc mod1', {}, 'cc'),
    'SFPSETEXP_V_CG': ('SFPSETEXP', 'src vc mod1', {'imm12': 0}, ''),
    'SFPSETEXP_I_CG': ('SFPSETEXP', 'old vc imm12 mod1', {}, ''),
    'SFPSETMAN_V_CG': ('SFPSETMAN', 'src vc mod1', {'imm12': 0}, ''),
    'SFPSETMAN_I_CG': ('SFPSETMAN', 'old vc imm12 mod1', {}, ''),
    'SFPSETSGN_V_CG': ('SFPSETSGN', 'src vc mod1', {'imm12': 0}, ''),
    'SFPSETSGN_I_CG': ('SFPSETSGN', 'old vc imm12 mod1', {}, ''),
    'SFPMAD_CG': ('SFPMAD', 'old va vb vc mod1', {}, ''),
    'SFPADD_CG': ('SFPADD', 'old vb vc mod1', {}, ''),
    'SFPMUL_CG': ('SFPMUL', 'old va vb mod1', {}, ''),
    'SFPMUL24_CG': ('SFPMUL24', 'old va vb mod1', {}, ''),
    'SFPSTOCHRND_CG': ('SFPSTOCHRND', 'old vb vc mod1 rounding', {'imm5': 0}, 'effects'),
    'SFPSTOCHRND_I_CG': ('SFPSTOCHRND', 'old vc imm5 mod1 rounding', {'vb': 9}, 'effects'),
    'SFPCAST_CG': ('SFPCAST', 'old vc mod1', {}, 'effects'),
    'SFPARECIP_CG': ('SFPARECIP', 'old vc mod1', {}, ''),
    'SFPCONFIG_V_CG': ('SFPCONFIG', 'l0 mod1 vd', {'imm16': 0}, 'void cc effects'),
    'SFPCONFIG_I_CG': ('SFPCONFIG', 'imm16 mod1 vd', {}, 'void cc effects'),
    'SFPSWAP_CG': ('SFPSWAP', 'swap mod1', {}, ''),
    'SFPTRANSP_CG': ('SFPTRANSP', 'SFPRG8', {}, ''),
    'SFPSHFT2_G4_CG': ('SFPSHFT2', 'SFPRG4 mod1', {'vd': 0, 'vc': 0, 'imm12': 0}, ''),
    'SFPSHFT2_CG': ('SFPSHFT2', 'old vc mod1', {'imm12': 0}, ''),
    'SFPLUT_CG': ('SFPLUT', 'old l0 l1 l2 l3 mod0', {}, ''),
    'SFPLUTFP32_3R_CG': ('SFPLUTFP32', 'old l0 l1 l2 l3 mod1', {}, 'l7'),
    'SFPLUTFP32_6R_CG': ('SFPLUTFP32', 'old l0 l1 l2 l3 l4 l5 l6 mod1', {}, ''),
    'SFPGT_CG': ('SFPGT', 'src vc mod1', {'imm4': 0}, ''),
    'SFPGT_CC_CG': ('SFPGT', 'src vc mod1', {'imm4': 0}, 'cc'),
    'SFPLE_CG': ('SFPLE', 'src vc mod1', {'imm4': 0}, ''),
    'SFPLE_CC_CG': ('SFPLE', 'src vc mod1', {'imm4': 0}, 'cc'),
}
# Forms and instructions whose immediate may be known only at run time.
RUNTIME = ['SFPLOAD_CG', 'SFPLOADI_CG', 'SFPSTORE', 'SFPMULI_CG', 'SFPADDI_CG', 'SFPDIVP2_CG', 'SFPIADD_I_CG', 'SFPIADD_I_CC_CG',
           'SFPSHFT_I_CG', 'SFPSETEXP_I_CG', 'SFPSETSGN_I_CG', 'SFPSTOCHRND_I_CG', 'SFPCONFIG_I_CG', 'REPLAY']
# These take any value at run time: it goes into a register. What then uses the register [[V]].
# Spec: PAS-immvar_expand_2
WHOLE = {'sfpiadd_i': '; CHECK: SFPIADD_V_CG {{.*}}, {{(killed )?}}[[V]], MODE,\n',
         'sfpwriteconfig_i': '; CHECK: [[F:%[0-9]+]]:sfprl0 = SFPMOV_ALL {{(killed )?}}[[V]]\n; CHECK-NEXT: SFPCONFIG_V_CG {{(killed )?}}[[F]], 0, 0,\n'}
STATE = {'lane_mask': 'LANEMASK', 'mask_stack': 'MASKSTACK', 'lane_config': 'SFPCFG', 'macro_config': 'SFPCFG', 'prng': 'SFPCFG'}
# These run other instructions, any of them.
ANY = {'REPLAY', 'MOP', 'SFPLOADMACRO'}
# Constant registers that a program can set.
CREG = ['L11', 'L12', 'L13', 'L14']
# The disassembler shows these with their sign, all other fields that take signed values without it (measured, SFPI 7.94.0).
SHOWN_SIGNED = {('SFPLOADI', 'imm16')}


def words(f):
    return f.get('bits') or list(range(f['lsb'], f['lsb'] + f['width']))


def width(f):
    return len(words(f))


def imm_name(insn):
    """An immediate that some modes do not have gets a name that the assembler's check knows."""
    return next((n for n, f in insn.fields.items() if 'accepts_when' in f), None)


def operand_type(insn, n):
    f = insn.fields[n]
    if f['kind'] == 'lreg':
        # The assembler takes more registers here than the compiler may choose.
        if 'compiler_accepts' in f:
            return {((0, 15), (0, 11)): 'TTStoreSource'}[tuple(f['accepts']), tuple(f['compiler_accepts'])]
        return {(0, 7): 'SFPR', (0, 11): 'SFPRD', (0, 15): 'SFPRC'}[tuple(f['accepts'])]
    if 'accepts_only' in f and width(f) == 4:
        return f'TTMode<{mask(f["accepts_only"]):#06x}>'
    lo, hi = f.get('accepts', (0, (1 << width(f)) - 1))
    if f.get('unchecked'):
        # The assembler cuts any value to the width.
        lo, hi = -(1 << 31), (1 << 32) - 1
    if (lo, hi) == (0, (1 << width(f)) - 1):
        return f'TTUImm<{width(f)}>'
    return f'TTImm<{width(f)}, {lo}, {hi}' + (', 1>' if (insn.name, n) in SHOWN_SIGNED else '>')


def assign(n, f, value=None):
    """The `let Word` lines for one field."""
    bits = words(f)
    if 'lsb' in f:
        top = f['lsb'] + f['width'] - 1
        rng = f'{top}-{f["lsb"]}' if f['width'] > 1 else f'{top}'
        return [f'  let Word{{{rng}}} = {n if value is None else value};']
    return [f'  let Word{{{b}}} = {n}{{{i}}};' for i, b in enumerate(bits)]


def const_regs(insn):
    """The constant registers that the instruction can write."""
    return CREG if any('lreg_const' in w for w in insn.d.get('writes', [])) else []


def state_regs(insn, what):
    return {STATE[r['state']] for r in insn.d.get(what, []) if r.get('state') in STATE}


def implicit(insn):
    """Implicit uses and defs of an instruction as the assembler has it: all modes together."""
    if insn.name in ANY:
        return ['LANEMASK', 'MASKSTACK', 'SFPCFG'], ['LANEMASK', 'MASKSTACK', 'SFPCFG', *CREG]
    m = insn.d.get('mask') or {}
    uses, defs = state_regs(insn, 'reads'), state_regs(insn, 'writes')
    if m.get('changes', 'never') != 'never':
        # A change of the mask depends on the old one, if only for the lanes that stay off.
        uses.add('LANEMASK'), defs.add('LANEMASK')
    if 'obeys' in m.get('use', ''):
        uses.add('LANEMASK')
    order = ['LANEMASK', 'MASKSTACK', 'SFPCFG']
    return [r for r in order if r in uses], [r for r in order if r in defs] + const_regs(insn)


def reg_list(uses, defs):
    return (f'  let Uses = [{", ".join(uses)}];\n' if uses else '') + (f'  let Defs = [{", ".join(defs)}];\n' if defs else '')


def asm_instruction(insn):
    """The definition for the assembler."""
    outs, ins = [], []
    writes = {r['lreg'] for r in insn.d.get('writes', []) if isinstance(r.get('lreg'), str)}
    reads = {r['lreg'] for r in insn.d.get('reads', []) if isinstance(r.get('lreg'), str)}
    for n in insn.operands:
        # What is also read, in some mode, must be an input. As this form has no old value, it is an input only.
        (outs if n in writes and n not in reads else ins).append(f'{operand_type(insn, n)}:${n}')
    if outs and insn.operands[0] not in outs[0]:
        ins = outs + ins
        outs = []
    text = ', '.join(f'${n}' for n in insn.operands)
    s = f'// Spec: {insn.id}\n'
    s += f'def {insn.name} : TTInst<{insn.opcode:#04x}, (outs{" " if outs else ""}{", ".join(outs)}),\n'
    s += f'    (ins{" " if ins else ""}{", ".join(ins)}),\n    "{insn.mnemonic}", "{text}"> {{\n'
    s += ''.join(f'  bits<{width(insn.fields[n])}> {n};\n' for n in insn.operands)
    shared = {n: [m for m in insn.operands if m != n and set(words(insn.fields[m])) & set(words(insn.fields[n]))] for n in insn.operands}
    for n, f in insn.fields.items():
        if f['kind'] == 'fixed':
            s += '\n'.join(assign(n, f, f['value'])) + '\n'
        elif f.get('mnemonic', True):
            if any(shared.get(n, [])) and n in ('Payload_SigSelSize', 'vd'):
                # Its shared bits are in the field that contains them.
                free = [(i, b) for i, b in enumerate(words(f)) if not any(b in words(insn.fields[m]) for m in shared[n])]
                s += ''.join(f'  let Word{{{b}}} = {n}{{{i}}};\n' for i, b in free)
            else:
                s += '\n'.join(assign(n, f)) + '\n'
    if (imm := imm_name(insn)):
        c = condition(insn.fields[imm]['accepts_when'])
        s += f'  let ImmModes = {mask(m for m in range(16) if c({"mod1": m})):#06x};\n'
    s += reg_list(*implicit(insn))
    if any(shared.values()):
        s += f'  let DecoderMethod = "decodeTT{insn.name}";\n'
    if insn.name == 'SETDMAREG':
        s += '  let PostEncoderMethod = "encodeTTSETDMAREG";\n'
    return s + '}\n'


def cg_instruction(name, tab):
    base, ops, const, flags = FORMS[name]
    insn, flags = tab[base], flags.split()
    outs, ins, names, text, ties = [], [], [], {}, []
    for o in ops.split():
        if o in ('old', 'src'):
            outs, ties = ['SFPR:$vd'], [f'$vd = ${o}']
            ins.append(f'SFPR:${o}')
            names.append('vd')
        elif o == 'swap':
            outs, ties = ['SFPR:$vd', 'SFPR:$vc'], ['$vd = $a', '$vc = $b']
            ins += ['SFPR:$a', 'SFPR:$b']
            names += ['vd', 'vc']
        elif o.startswith('SFPRG'):
            outs, ties = [f'{o}:$g'], ['$g = $src']
            ins.append(f'{o}:$src')
        elif re.fullmatch('l[0-6]', o):
            ins.append(f'SFPR{o.upper()}:${o}')
        elif o == 'vc=imm':
            ins.append('TTUImm<4>:$vc')
            names.append('vc')
            text['vc'] = 'L$vc'
        else:
            ins.append(f'{operand_type(insn, o)}:${o}')
            names.append(o)
    for n in insn.operands:
        if n not in names and n not in const:
            sys.exit(f'gen: {name} gives no value for {n}')
        if n in const:
            text[n] = f'L{const[n]}' if insn.fields[n]['kind'] == 'lreg' else str(const[n])
    asm = ', '.join(text.get(n, f'${n}') for n in insn.operands)
    uses, defs = ['LANEMASK'], []
    if 'cc' in flags:
        defs += ['LANEMASK']
        # SFPGT and SFPLE can also combine their result with the top of the stack.
        if 'mask_stack' in str(insn.d.get('writes')):
            uses, defs = uses + ['MASKSTACK'], defs + ['MASKSTACK']
    # What effects depend on is the configuration, whether the table says so or not (SFPLOAD: its format).
    if 'effects' in flags:
        uses.append('SFPCFG')
        if state_regs(insn, 'writes') & {'SFPCFG'}:
            defs.append('SFPCFG')
    defs += const_regs(insn)
    if 'l7' in flags:
        uses.append('L7')
    s = f'def {name} : TTInstCG<{insn.opcode:#04x}, (outs{" " if outs else ""}{", ".join(outs)}),\n'
    s += f'    (ins {", ".join(ins)}),\n    "{insn.mnemonic}", "{asm}"> {{\n'
    s += ''.join(f'  bits<{width(insn.fields[n])}> {n};\n' for n in dict.fromkeys(names))
    for n, f in insn.fields.items():
        if f['kind'] == 'fixed':
            s += '\n'.join(assign(n, f, f['value'])) + '\n'
        elif n in const:
            s += '\n'.join(assign(n, f, const[n])) + '\n'
        elif n in names:
            s += '\n'.join(assign(n, f)) + '\n'
    if ties:
        s += f'  let Constraints = "{", ".join(ties)}";\n'
    s += reg_list(uses, defs)
    if 'cc' in flags or 'effects' in flags:
        s += '  let hasSideEffects = 1;\n'
    s += '}\n'
    return s + f'def : TTBaseInstr<{name}, {base}>;\n'


def runtime_imm(insn):
    return next(n for n in insn.operands if n.startswith('imm') or n == 'len')


def runtime_bits(name, insn, bs):
    """How many bits of a number known at run time go into the word. The builtin says it, and it can be fewer than the field has: GCC cuts the
    exponent to 8 bits and the sign to 1, in a field of 12."""
    bits = {a['bits'] for n, b in bs.items() if n in SELECT and SELECT[n][0] in (name, name.replace('_CC_CG', '_CG'))
            for a in b.args if a['name'] == 'i' and a.get('constant') is False}
    if len(bits) > 1:
        sys.exit(f'gen: builtins cut the immediate of {name} to different widths: {bits}')
    return bits.pop() if bits else width(insn.fields[runtime_imm(insn)])


def runtime_pseudo(name, tab, bs):
    base, ops, const, flags = FORMS.get(name, (name, None, {}, ''))
    insn = tab[base]
    imm = runtime_imm(insn)
    ops = ops.split() if ops else insn.operands
    outs, ins, tie = [], [], ''
    for o in ops:
        if o in ('old', 'src'):
            outs, tie = ['SFPR:$vd'], f'$vd = ${o}'
            ins.append(f'SFPR:${o}')
        elif o != imm:
            ins.append(f'{operand_type(insn, o)}:${o}')
    f = insn.fields[imm]
    bits = runtime_bits(name, insn, bs)
    pseudo = 'Pseudo' + name.replace('_CG', '') + '_RT'
    uses, defs = implicit(insn) if name == 'REPLAY' else (['LANEMASK'], ['LANEMASK'] if 'cc' in flags else [])
    if 'effects' in flags or name == 'SFPSTORE':
        uses, defs = uses + ['SFPCFG'], defs + (['SFPCFG'] if state_regs(insn, 'writes') & {'SFPCFG'} else [])
        defs = defs + const_regs(insn)
    # The tied operand comes first, so that its place does not depend on the instruction.
    first = 1 if tie else 0
    ins = ins[:first] + ['GPR:$ptr', 'GPR:$field'] + ins[first:]
    s = f'def {pseudo} : TTPseudoRT<(outs {", ".join(outs + ["GPR:$tmp"])}),\n    (ins {", ".join(ins)})> {{\n'
    s += f'  let Constraints = "{", ".join(filter(None, ["@earlyclobber $tmp", tie]))}";\n' + reg_list(uses, defs) + '}\n'
    return s + f'def : TTRuntime<{pseudo}, {name}, {f["lsb"]}, {bits}>;\n'


def accesses(insn):
    """One row per way in which an instruction uses vector registers. Conditions become a set of modes."""
    rows = []
    mode = next((n for n in ('mod1', 'mod0') if n in insn.fields), None)
    for kind, key in (('TTRead', 'reads'), ('TTWrite', 'writes'), ('TTSees', 'stall_sees'), ('TTReadsLate', 'sees_late_result')):
        for r in insn.d.get(key) or []:
            if 'lreg' not in r:
                continue
            modes = 0xffff
            if 'when' in r:
                c = condition(r['when'])
                # Other fields than the mode may appear: true for any value counts as true. mod1_mirror is always 0 here.
                others = [n for n in insn.fields if re.search(rf'\b{n}\b', r['when']) and n not in (mode, 'mod1_mirror')]
                modes = mask(m for m in range(16)
                             if any(c({mode: m, 'mod1_mirror': 0, **{o: v for o in others}}) for v in (range(16) if others else [0])))
            regs, field = 0, ''
            if isinstance(r['lreg'], str):
                field = r['lreg']
                if insn.fields.get(field, {}).get('kind') == 'fixed' or field not in insn.operands:
                    # A constant register, or a field the assembler leaves 0, which is L0.
                    if insn.fields.get(field, {}).get('kind') == 'fixed':
                        continue
                    field, regs = '', 1
            else:
                regs = mask(r['lreg'] if isinstance(r['lreg'], list) else [r['lreg']])
            if modes:
                rows.append((kind, field, regs, modes))
    return rows


def instructions(tab, bs):
    s = head('RISCVInstrInfoXTTensixGen.td', '''
Generated by gen.py from the table of the Tensix instructions. Do not edit.
See RISCVInstrInfoXTTensix.td.''')
    s += '// Instructions of the assembler.\n\n'
    for insn in tab.values():
        s += asm_instruction(insn) + '\n'
    s += '// Instructions of the compiler.\n\n'
    for n in FORMS:
        s += cg_instruction(n, tab) + '\n'
    s += '// Immediates known at run time.\n\n'
    for n in RUNTIME:
        s += runtime_pseudo(n, tab, bs) + '\n'
    s += '// Facts for the hazard pass.\n\n'
    unit = {'load': 'Load', 'store': 'Store', 'simple': 'Simple', 'mad': 'Mad', 'round': 'Round', None: 'None'}
    for insn in tab.values():
        u = insn.d.get('sub_unit')
        b = insn.d['block_bits']
        b = mask(range(9)) if b == 'all' else mask(b)
        s += f'def : TTInstrInfo<{insn.name}, TT{"Any" if isinstance(u, list) else unit[u]}, {int(bool(insn.d.get("late_write")))}, {b:#05x}>;\n'
    s += '\n'
    for insn in tab.values():
        for k, f, r, m in accesses(insn):
            s += f'def : TTAccess<{insn.name}, {k}, "{f}", {r:#04x}, {m:#06x}>;\n'
    return s


# ----------------------------------------------------------------------------------------------------------------- intrinsics

# How a builtin of one instruction is selected: name -> (instruction, value of each of its operands).
# field=arg     an argument of the builtin.        old= and src= are the tied operands of FORMS
# field=#n      a constant                         field=arg+n  adds n to the argument
# The builtin with _lv, where there is one, gives the intrinsic its old value. The others marked `old` get one all the same, because
# the instruction keeps the lanes that are off.
SELECT = {
    'sfpassign_lv': ('SFPMOV_CG', 'old=old vc=a mod1=#0'),
    'sfpmov': ('SFPMOV_CG', 'old=old vc=a mod1=mode'),
    'sfpload': ('SFPLOAD_CG', 'old=old imm13=i mod0=mode addr_mod=addr_mode'),
    'sfpstore': ('SFPSTORE', 'vd=a imm13=i mod0=mode addr_mod=addr_mode'),
    'sfploadi': ('SFPLOADI_CG', 'old=old imm16=i mod0=mode'),
    'sfpexexp': ('SFPEXEXP_CG', 'old=old vc=a mod1=mode'),
    'sfpexman': ('SFPEXMAN_CG', 'old=old vc=a mod1=mode'),
    'sfpabs': ('SFPABS_CG', 'old=old vc=a mod1=mode'),
    'sfplz': ('SFPLZ_CG', 'old=old vc=a mod1=mode'),
    'sfpand': ('SFPAND_CG', 'old=old vb=a vc=b'),
    'sfpor': ('SFPOR_CG', 'old=old vb=a vc=b'),
    'sfpxor': ('SFPXOR_CG', 'src=a vc=b'),
    'sfpnot': ('SFPNOT_CG', 'old=old vc=a'),
    'sfpshft_v': ('SFPSHFT_V_CG', 'src=a vc=b mod1=mode'),
    'sfpshft_i': ('SFPSHFT_I_CG', 'old=old vc=a imm12=i mod1=mode+5'),
    'sfpiadd_v': ('SFPIADD_V_CG', 'src=a vc=b mod1=mode'),
    'sfpiadd_i': ('SFPIADD_I_CG', 'old=old vc=a imm12=i mod1=mode+1'),
    'sfpmul': ('SFPMUL_CG', 'old=old va=a vb=b mod1=mode'),
    'sfpmul24': ('SFPMUL24_CG', 'old=old va=a vb=b mod1=mode'),
    'sfpadd': ('SFPADD_CG', 'old=old vb=a vc=b mod1=mode'),
    'sfpmad': ('SFPMAD_CG', 'old=old va=a vb=b vc=c mod1=mode'),
    'sfpmuli': ('SFPMULI_CG', 'src=a imm16=i mod1=mode'),
    'sfpaddi': ('SFPADDI_CG', 'src=a imm16=i mod1=mode'),
    'sfpsetexp_v': ('SFPSETEXP_V_CG', 'src=b vc=a mod1=mode'),
    'sfpsetexp_i': ('SFPSETEXP_I_CG', 'old=old vc=a imm12=i mod1=mode+1'),
    'sfpsetman_v': ('SFPSETMAN_V_CG', 'src=b vc=a mod1=mode'),
    'sfpsetman_i': ('SFPSETMAN_I_CG', 'old=old vc=a imm12=i mod1=mode+1'),
    'sfpsetsgn_v': ('SFPSETSGN_V_CG', 'src=b vc=a mod1=mode'),
    'sfpsetsgn_i': ('SFPSETSGN_I_CG', 'old=old vc=a imm12=i mod1=mode+1'),
    'sfpdivp2': ('SFPDIVP2_CG', 'old=old vc=a imm12=i mod1=mode'),
    'sfpcast': ('SFPCAST_CG', 'old=old vc=a mod1=mode'),
    'sfpstochrnd': ('SFPSTOCHRND_CG', 'old=old vb=#9 vc=a mod1=mode rounding=round'),
    'sfpstochrnd_descale_v': ('SFPSTOCHRND_CG', 'old=old vb=b vc=a mod1=mode rounding=round'),
    'sfpstochrnd_descale_i': ('SFPSTOCHRND_I_CG', 'old=old vc=a imm5=i mod1=mode+8 rounding=round'),
    'sfpreadconfig': ('SFPMOV_CFG_CG', 'old=old vc=n'),
    'sfpgt': ('SFPGT_CG', 'src=a vc=b mod1=mode+8'),
    'sfple': ('SFPLE_CG', 'src=a vc=b mod1=mode+8'),
    'sfparecip': ('SFPARECIP_CG', 'old=old vc=a mod1=mode'),
    'sfpshft2_subvec_shfl1': ('SFPSHFT2_CG', 'old=old vc=a mod1=mode'),
    'sfpsetcc': ('SFPSETCC', 'vc=a imm12=#0 mod1=mode'),
    'sfpsetcc_i': ('SFPSETCC', 'vc=#9 imm12=i mod1=mode'),
    'sfpencc': ('SFPENCC', 'imm12=i mod1=mode'),
    'sfpcompc': ('SFPCOMPC', ''),
    'sfppushc': ('SFPPUSHC', 'mod1=mode'),
    'sfppopc': ('SFPPOPC', 'mod1=mode'),
    'sfpnop': ('SFPNOP', ''),
    'sfpwriteconfig_v': ('SFPCONFIG_V_CG', 'l0=a mod1=mode vd=n'),
    'sfpwriteconfig_i': ('SFPCONFIG_I_CG', 'imm16=i mod1=mode+1 vd=n'),
    'ttreplay': ('REPLAY', 'start_idx=start len=i execute_while_loading=run load_mode=record'),
    'ttincrwc': ('INCRWC', 'rwc_cr=cr rwc_d=dst rwc_b=srcb rwc_a=srca'),
}
# Selected by hand, because their operands are groups or their number varies: name -> gets an old value.
BY_HAND = {'sfpswap': False, 'sfptransp': False, 'sfplut': True, 'sfplutfp32_3r': True, 'sfplutfp32_6r': True, 'sfpshft2_copy4': False,
           'sfpshft2_subvec_copy4': False, 'sfpshft2_subvec_shfl1_copy4': False, 'sfpreadlreg': False, 'sfpwritelreg': False, 'ttinsn': False}
# Lowered by a pass or by selection of B3 and B4, but part of the interface.
LOWERED = ['sfpxloadi', 'lreg_pressure', 'sfpxlogic', 'sfpxpred', 'sfpxcond', 'sfpxcmp']
# No intrinsic (interfaces.md, section 10).
NONE = ['synth_opcode', 'sfpassign', 'sfpnovalue', 'sfpselect2', 'sfpselect4', 'sfpselect8', 'sfpconcat2']
# Builtins that only SFPI 7.67.0 has and that no other intrinsic covers: prototype in builtins.yaml. a, b, begin = operands.
OLD_SFPI = {
    'sfpxvif': ('unsigned', [], 'mask'),
    'sfpxcondb': ('void', ['condition', 'begin'], 'mask'),
    'sfpxcondi': ('vector', ['condition'], 'mask'),
    'sfpxbool': ('unsigned', ['mode!', 'a', 'b'], 'mask'),
    'sfpxicmpv': ('unsigned', ['b:vector', 'a:vector', 'mode!'], 'mask'),
    'sfpxicmps': ('unsigned', ['ptr:pointer', 'a:vector', 'i', 'mode!'], 'mask'),
    'sfpxfcmpv': ('unsigned', ['a:vector', 'b:vector', 'mode!'], 'mask'),
    'sfpxfcmps': ('unsigned', ['ptr:pointer', 'a:vector', 'i', 'mode!'], 'mask'),
    'sfpxiadd_v': ('vector', ['a:vector', 'b:vector', 'mode!'], 'mask'),
    'sfpxiadd_i': ('vector', ['ptr:pointer', 'old:vector', 'a:vector', 'i', 'mode!'], 'mask'),
    'sfpsetcc_i': ('void', ['i!', 'mode!'], 'mask'),
}
# Results and vector operands are floats (interfaces.md, section 10).
FLOAT = ['sfpmul', 'sfpadd', 'sfpmad', 'sfpmuli', 'sfpaddi']
# Their result depends on configuration, random numbers or a register that anyone can write. If they only read that state, LLVM would join two
# of them across a volatile store: MemorySSA does not see that the store can change inaccessiblemem. So they count as writing it.
CONFIG = ['sfpreadlreg', 'sfpreadconfig', 'sfpstochrnd', 'sfpstochrnd_descale_v', 'sfpstochrnd_descale_i', 'sfpcast']
# The argument is this many bits larger than the immediate. FND-035: the argument is a mantissa of 23 bits, the instruction has its top 12.
SCALE = {'sfpsetman_i': 11}


class Builtin:
    """An intrinsic: the arguments that remain of a builtin and what is known about them."""

    def __init__(self, name, d, lv):
        self.name, self.d = name, d
        src = (lv or d)
        self.args = [dict(o) for o in src['operands'] if o['name'] not in ('sum', 'id')] if 'operands' in src else []
        self.returns = src['returns']
        self.sets_mask = d.get('sets_mask')
        self.effects = d.get('side_effects', False)
        if BY_HAND.get(name) and self.arg('old') is None:
            self.args.insert(0, {'name': 'old', 'type': 'vector'})

    def arg(self, n):
        return next((i for i, a in enumerate(self.args) if a['name'] == n), None)

    def modes(self):
        a = next((a for a in self.args if a['name'] == 'mode'), None)
        return (a.get('modes') or a.get('low_bits') or []) if a else []


def builtins():
    """Pairs with and without _lv become one intrinsic with the old value."""
    all_ = {b['id'][4:]: b for b in yaml.safe_load(open(f'{HERE}/../../spec/builtins.yaml'))['builtins']}
    new = {n: b for n, b in all_.items() if not b.get('sfpi')}
    out = {}
    for n, b in new.items():
        if n.endswith('_lv') and n[:-3] in new and n[:-3] not in NONE:
            continue
        if n in NONE:
            continue
        out[n] = Builtin(n, b, new.get(n + '_lv'))
    known = set(SELECT) | set(BY_HAND) | set(LOWERED) | set(OLD_SFPI)
    if (missing := set(out) - known) or (extra := known - set(out) - set(OLD_SFPI)):
        sys.exit(f'gen: builtins and SELECT disagree: {missing or extra}')
    for n, (ret, args, _) in OLD_SFPI.items():
        if n not in all_:
            sys.exit(f'gen: {n} is not in builtins.yaml')
        ops = []
        for a in args:
            m = re.fullmatch(r'(\w+)(!?)(?::(\w+))?', a)
            ops.append({'name': m[1], 'type': m[3] or 'unsigned', 'constant': bool(m[2])})
        out[n] = Builtin(n, {'operands': ops, 'returns': ret, 'sets_mask': 'always', 'side_effects': True}, None)
    out['sfpsetcc_i'].args[1]['modes'] = [1, 8]
    out['sfpsetcc_i'].args[0].update(bits=12, range=[0, 4095], outside='error')
    return out


def variants(b):
    """(suffix, changes the mask, modes). An intrinsic whose mode decides about the mask is two. The one that may change it takes every
    mode, so that it is right for a mode that nobody knows yet."""
    if isinstance(b.sets_mask, list) and b.name in SELECT and b.name != 'sfppushc':
        cc = b.sets_mask
        return [('', False, [m for m in b.modes() if m not in cc]), ('_cc', True, b.modes())]
    return [('', bool(b.sets_mask), b.modes())]


def ir_type(b, t):
    v = 'v32f32' if b.name in FLOAT else 'v32i32'
    return {'vector': [v], 'vector2': [v] * 2, 'vector4': [v] * 4, 'vector8': [v] * 8, 'unsigned': ['i32'], 'int': ['i32'],
            'pointer': ['ptr'], 'void': []}[t]


def effect(b, cc):
    # Configuration register 15 has a bit for each row that turns its lanes off (INS-SFPCONFIG).
    if b.name in ('ttinsn', 'ttreplay', 'sfpwriteconfig_v', 'sfpwriteconfig_i'):
        return 'TTAnything'
    if cc or b.name in LOWERED[2:] or b.sets_mask == 'always':
        return 'TTMask'
    # 'mask' as a side effect means only in the modes that set the mask.
    return 'TTState' if b.effects is True or b.name in CONFIG else 'TTValue'


def intrinsics(bs):
    s = head('IntrinsicsRISCVXTTensix.td', """
Intrinsics for the Tensix coprocessor of Tenstorrent's Blackhole.
Generated by gen.py from the table of the builtins. Do not edit.

The lane mask is target_mem0. All other state of the coprocessor that a
program can observe is target_mem1. That state can also change through
volatile accesses to registers of the core. LLVM lets those touch
inaccessiblemem, so intrinsics that depend on it write that too.
No intrinsic touches memory of the program. One that only computes a value
still counts as writing inaccessible memory. Whether a multiply and an add
become one instruction, which changes the rounding, depends on the block they
are in and on the number of uses. So the optimiser must not join, sink or hoist
them. IntrNoMerge keeps two equal ones on the two sides of a branch apart.

The old value is what the lanes that are off keep. poison means that nobody
needs them.

A mode has to be constant, but it is no ImmArg: it often is a parameter of a
function that is inlined later. Selection reports one that is still unknown.
If the mode decides whether an instruction changes the lane mask, there are
two intrinsics. The one with the suffix cc takes every mode, the other one only
those that leave the mask alone.""")
    s += """defvar TTLaneMask = TargetMem0;
defvar TTCoreState = TargetMem1;

let TargetPrefix = "riscv" in {
class TTValue<list<LLVMType> ret, list<LLVMType> args>
    : DefaultAttrsIntrinsic<ret, args,
        [IntrRead<[TTLaneMask, InaccessibleMem]>,
                     IntrWrite<[InaccessibleMem]>, IntrNoMerge]>;
class TTMask<list<LLVMType> ret, list<LLVMType> args>
    : DefaultAttrsIntrinsic<ret, args,
        [IntrRead<[TTLaneMask]>, IntrWrite<[TTLaneMask]>]>;
class TTState<list<LLVMType> ret, list<LLVMType> args>
    : DefaultAttrsIntrinsic<ret, args,
        [IntrRead<[TTLaneMask, TTCoreState, InaccessibleMem]>,
                     IntrWrite<[TTCoreState, InaccessibleMem]>]>;
class TTAnything<list<LLVMType> ret, list<LLVMType> args>
    : DefaultAttrsIntrinsic<ret, args,
        [IntrRead<[TTLaneMask, TTCoreState, InaccessibleMem]>,
                     IntrWrite<[TTLaneMask, TTCoreState, InaccessibleMem]>]>;

"""
    for b in bs.values():
        for suffix, cc, modes in variants(b):
            ret = ', '.join(f'llvm_{t}_ty' for t in ir_type(b, b.returns))
            args = ', '.join(f'llvm_{t}_ty' for a in b.args for t in ir_type(b, a['type']))
            s += f'// Spec: BLT-{b.name}\n// {", ".join(a["name"] for a in b.args) or "no operands"}\n'
            line = f'def int_riscv_tt_{b.name}{suffix}\n    : {effect(b, cc)}<[{ret}], [{args}]>;\n'
            s += wrap(line)
    return s + '} // TargetPrefix = "riscv"\n'


def wrap(line):
    """Breaks the line of a definition after a comma so that it keeps to 80 columns."""
    out = []
    for l in line.rstrip('\n').split('\n'):
        indent = ' ' * 8
        while len(l) > 80:
            cut = l.rfind(', ', 0, 80)
            out.append(l[:cut + 1])
            l = indent + l[cut + 2:]
        out.append(l)
    return '\n'.join(out) + '\n'


def operands_of(form, tab):
    """Operands of the machine instruction in order, without the tied one."""
    if form in FORMS:
        return [o.split('=')[0] for o in FORMS[form][1].split() if o not in ('old', 'src')]
    return tab[form].operands


def base_of(form):
    return FORMS[form][0] if form in FORMS else form


def selection(bs, tab):
    s = '// How intrinsics are selected.\n\n'
    for n, (form, how) in SELECT.items():
        b = bs[n]
        how = dict(h.split('=') for h in how.split())
        insn = tab[base_of(form)]
        for suffix, cc, modes in variants(b):
            f = form.replace('_CG', '_CC_CG') if suffix else form
            lets, args = [], ''
            for o in operands_of(form, tab):
                v = how.pop(o) if not suffix else dict(h.split('=') for h in SELECT[n][1].split())[o]
                a, _, add = v.partition('+')
                if a.startswith('#'):
                    args += {('vb', '9'): 'z', ('vc', '9'): 'z'}.get((o, a[1:]), a[1:] if a == '#0' else '?')
                    args = args[:-1] + 'n' if args[-1] == '0' else args
                    if a == '#0' and o == 'mod1':
                        args = args[:-1] + 'n'
                    continue
                i = b.arg(a)
                if i is None:
                    sys.exit(f'gen: {n} has no operand {a}')
                spec = b.args[i]
                if o in ('mod0', 'mod1') and a == 'mode':
                    args += 'm'
                    lets += [f'Mode = {i}', f'Modes = {mask(modes):#06x}'] + ([f'ModeOr = {add}'] if add else [])
                    if add and any(m & int(add) for m in modes) and n not in ('sfpgt', 'sfple'):
                        sys.exit(f'gen: {n}: adding {add} to the mode is not an or')
                elif spec['type'].startswith('vector'):
                    args += str(i)
                elif spec.get('constant') is False or o in ('imm12', 'imm5'):
                    args += 'i'
                    lo, hi = spec['range']
                    lets += [f'Imm = {i}', f'ImmLo = {lo << SCALE.get(n, 0)}', f'ImmHi = {hi << SCALE.get(n, 0)}',
                             f'ImmBits = {spec["bits"] if spec["outside"] == "cut" else width(insn.fields[o])}']
                    if spec['outside'] == 'cut':
                        lets.append('ImmCut = 1')
                    if n in SCALE:
                        lets.append(f'ImmScale = {SCALE[n]}')
                    if f in RUNTIME and spec.get('constant') is False:
                        lets.append(f'RTInstr = Pseudo{f.replace("_CG", "")}_RT')
                else:
                    # Another small constant: its number, a capital if it has no sign, and its width.
                    lo, hi = spec['range']
                    if (lo, hi) not in ((0, (1 << spec['bits']) - 1), (-1 << spec['bits'] - 1, (1 << spec['bits'] - 1) - 1)):
                        sys.exit(f'gen: {n}: range of {spec["name"]} is not a width')
                    args += ('abcdefgh' if lo < 0 else 'ABCDEFGH')[i] + str(spec['bits'])
            ptr = b.arg('ptr') if any(l.startswith('RTInstr') for l in lets) else None
            old = b.arg('old')
            src = b.arg(dict(h.split('=') for h in SELECT[n][1].split()).get('src', '-'))
            idx = [15 if x is None else x for x in (ptr, old, src)]
            if suffix:
                lets.append(f'WithoutCC = int_riscv_tt_{n}')
            if n in ('sfpgt', 'sfple') and suffix:
                lets.append(f'NoResult = {base_of(form)}')
            s += (wrap(f'let {", ".join(lets)} in') if lets else '')
            s += f'def : TTIntrinsic<"{n}{suffix}", {f}, {idx[0]}, {idx[1]}, {idx[2]}, "{args}">;\n'
    return s

# ---------------------------------------------------------------------------------------------------------------------- tests

COMMENT = '# '
CODEGEN = 'llvm/test/CodeGen/RISCV/tensix/skeleton/generated'
MC = 'llvm/test/MC/RISCV/xtttensixbh/generated'


def shown(insn, n, v):
    """An operand as the assembler prints it. The input uses the same spelling, so that one line checks both directions."""
    if insn.fields[n]['kind'] == 'lreg':
        return f'L{v}'
    return str(v)


def mc_values(insn, last):
    """Operand values at the low or high end of what the assembler accepts."""
    v = {}
    for n in [m for m in insn.operands if m in ('mod0', 'mod1')] + [m for m in insn.operands if m not in ('mod0', 'mod1')]:
        a = list(insn.accepts(n, v))
        if insn.fields[n].get('unchecked'):
            a = [0, (1 << (16 if v.get('SetSignalsMode', last) else 14)) - 1]
        elif insn.fields[n]['kind'] == 'imm' and (insn.name, n) not in SHOWN_SIGNED:
            a = [x for x in (a[0], a[-1]) if x >= 0] or [0]
        elif (insn.name, n) in SHOWN_SIGNED:
            a = [x for x in (a[0], (1 << width(insn.fields[n]) - 1) - 1)]
        v[n] = a[-1] if last else a[0]
    if insn.name == 'SFPLOADMACRO':
        v['imm10'] = v['imm10'] & ~1 | v['vd'] >> 2
    if insn.name == 'SETDMAREG' and last:
        v['Payload_SigSelSize'] = v['Payload_SigSel'] >> 14
    return v


def mc_valid(tab):
    s = f"""{COMMENT}Every instruction of the Tensix coprocessor at both ends of its operands. The
{COMMENT}encodings follow from the table of the instruction set. Written by gen.py.
{COMMENT}RUN: llvm-mc %s -triple=riscv32 -mattr=+xtttensixbh -show-encoding \\
{COMMENT}RUN:   | FileCheck --match-full-lines --strict-whitespace -check-prefixes=ASM,ENC %s
{COMMENT}RUN: llvm-mc %s -triple=riscv32 -mattr=+xtttensixbh -filetype=obj \\
{COMMENT}RUN:   | llvm-objdump -d --no-show-raw-insn --no-print-imm-hex --mattr=+xtttensixbh - \\
{COMMENT}RUN:   | FileCheck -check-prefix=DIS %s

"""
    for insn in tab.values():
        done = []
        for last in (False, True):
            v = mc_values(insn, last)
            text = insn.mnemonic + (' ' + ', '.join(shown(insn, n, v[n]) for n in insn.operands) if insn.operands else '')
            if text in done:
                continue
            done.append(text)
            w = insn.encode({n: x & ((1 << width(insn.fields[n])) - 1) for n, x in v.items()})
            mem = (w << 2 | w >> 30) & 0xffffffff
            enc = ','.join(f'0x{mem >> 8 * i & 255:02x}' for i in range(4))
            asm = text.replace(' ', '{{[[:space:]]+}}', 1)
            s += f'# ASM: {{{{[[:space:]]+}}}}{asm}{{{{[[:space:]]+}}}}# encoding: [{enc}]\n# DIS: {asm}{{{{$}}}}\n{text}\n'
    return s.replace('-check-prefixes=ASM,ENC', '-check-prefix=ASM').replace(' --match-full-lines --strict-whitespace', '')


def mc_invalid(tab):
    s = f"""{COMMENT}One operand out of range at a time. Written by gen.py.
{COMMENT}RUN: not llvm-mc %s -triple=riscv32 -mattr=+xtttensixbh -filetype=null 2>&1 | FileCheck %s

"""
    for insn in tab.values():
        good = mc_values(insn, False)
        for i, n in enumerate(insn.operands):
            f = insn.fields[n]
            if f.get('unchecked'):
                continue
            hi = max(insn.accepts(n, good))
            # Without the condition on the mode.
            hi = max(hi, f['accepts'][1]) if 'accepts' in f else hi
            ops = [shown(insn, m, good[m]) for m in insn.operands]
            ops[i] = f'L{hi + 1}' if f['kind'] == 'lreg' else str(hi + 1)
            lead = f'{insn.mnemonic} ' + ''.join(o + ', ' for o in ops[:i])
            if f['kind'] == 'lreg' and hi < 15:
                msg = f'register must be L0 to L{hi}'
            elif 'accepts_only' in f and width(f) == 4:
                msg = 'invalid mode for this instruction'
            elif f['kind'] == 'lreg':
                msg = f'register must be L0 to L{hi}'
            else:
                msg = f'immediate must be an integer in the range [{f.get("accepts", [0])[0]}, {hi}]'
            s += f'# CHECK: :[[@LINE+1]]:{len(lead) + 1}: error: {msg}\n{lead}{", ".join(ops[i:])}\n'
    return s

def llvm_name(n):
    return 'llvm.riscv.tt.' + n.replace('_', '.')


def how_of(n):
    return dict(h.split('=') for h in SELECT[n][1].split())


def expected(form, how, regs, consts, insn):
    """The assembly of a form, written from the tables alone. regs and consts give the value of each argument."""
    base, ops, const, _ = FORMS.get(form, (form, None, {}, ''))
    out = []
    for o in insn.operands:
        if o == 'vd' and ops is not None and o not in how:
            out.append('L7')
        elif o in const:
            out.append(f'L{const[o]}' if insn.fields[o]['kind'] == 'lreg' else str(const[o]))
        elif o not in how:
            sys.exit(f'gen: no value for {o} of {form}')
        else:
            a, _, add = how[o].partition('+')
            if a.startswith('#'):
                v = int(a[1:])
            elif a in regs:
                v = regs[a]
            else:
                v = consts[a] + int(add or 0) if o in ('mod0', 'mod1') and not add == '8' else consts[a] | int(add or 0)
            out.append(f'L{v}' if insn.fields[o]['kind'] == 'lreg' else str(v))
    return insn.mnemonic + (' ' + ', '.join(out) if out else '')


def codegen_test(b, tab):
    """One file: every mode of one intrinsic, both ends of its immediate, with and without an old value."""
    n, (form, _) = b.name, SELECT[b.name]
    how, insn = how_of(n), tab[base_of(form)]
    ids = [f'BLT-{n}'] + ([f'BLT-{n}_lv'] if b.arg('old') is not None and not n.endswith('_lv') else [])
    s = f"""; Spec: {', '.join(ids)}, INS-{insn.name}
; Written by gen.py. The expected instructions follow from the tables of the
; builtins and of the instruction set.
; RUN: llc -mtriple=riscv32 -mcpu=tt-bh-tensix -riscv-tt-insert-waits=0 -verify-machineinstrs < %s | FileCheck %s

"""
    decl = set()
    fn = 0
    vec = ' '.join(ir_type(b, 'vector'))
    vt = {'v32i32': '<32 x i32>', 'v32f32': '<32 x float>'}[vec]
    i32 = 'i32'
    for suffix, cc, modes in variants(b):
        f = form.replace('_CG', '_CC_CG') if suffix else form
        name = llvm_name(n + suffix)
        cases = [(m, None) for m in (modes or [None])]
        imm = next((a for a in b.args if a['name'] == 'i'), None)
        if imm:
            lo, hi = (x << SCALE.get(n, 0) for x in imm['range'])
            if n == 'sfploadi':
                # The compiler reads 0 from L9 and does not load it (PAS-immload_shorten_2). This test is about the encoding of every mode.
                lo = 1
            cases = [(m, v) for m in (modes or [None]) for v in (lo, hi)]
        for mode, iv in cases:
            for with_old in ([False, True] if b.arg('old') is not None else [False]):
                src = how.get('src')
                regs, consts, call, body = {}, {'mode': mode, 'i': iv}, [], []
                free = iter(range(7))
                for a in b.args:
                    if a['type'] == 'vector':
                        if a['name'] == 'old' and not with_old:
                            call.append(f'{vt} poison')
                            continue
                        # The tied operand is already where the result has to be.
                        tied = a['name'] == ('old' if with_old or not src else src)
                        r = regs[a['name']] = 7 if tied else next(free)
                        body.append(f'  %{a["name"]} = call {vt} @llvm.riscv.tt.sfpreadlreg({i32} {r})' if vec == 'v32i32' else
                                    f'  %{a["name"]}.i = call <32 x i32> @llvm.riscv.tt.sfpreadlreg({i32} {r})\n'
                                    f'  %{a["name"]} = bitcast <32 x i32> %{a["name"]}.i to {vt}')
                        call.append(f'{vt} %{a["name"]}')
                        if a['name'] == 'old':
                            # An old value counts only in lanes that were on when it was made and are off now (MSK-041).
                            body += ['  call void @llvm.riscv.tt.sfppushc(i32 0)',
                                     f'  call void @llvm.riscv.tt.sfpsetcc(<32 x i32> %old{".i" if vec == "v32f32" else ""}, i32 0)']
                    elif a['type'] == 'pointer':
                        call.append('ptr null')
                    else:
                        if a['name'] not in consts:
                            # Different from its neighbours, so that a wrong order shows.
                            k, hi2 = b.args.index(a), a['range'][1]
                            consts[a['name']] = (k + fn) % 2 if hi2 == 1 else min(k + 1 + fn % 2, hi2)
                        call.append(f'{i32} {consts[a["name"]]}')
                shown_consts = dict(consts)
                if iv is not None:
                    shown_consts['i'] = iv >> SCALE.get(n, 0)
                lines = ['sfppushc 0', 'sfpsetcc L7, 0, 0'] if with_old else []
                if src and with_old:
                    lines.append(f'sfpmov L7, L{regs[src]}, 0')
                lines.append(expected(f, how, regs, shown_consts, insn))
                if n == 'sfparecip' and mode == 1:
                    # Mode 1 tests the register in field VB, which has to be the operand. The mnemonic cannot say VB (BLT-sfparecip, FND-061).
                    lines[-1] = f'.ttinsn 0x9900{regs["a"]}{regs["a"]}71'
                if n == 'sfpassign_lv' and not with_old:
                    # Nobody reads the lanes that are off, so a copy of all lanes is right too (MSK-042).
                    lines[-1] = lines[-1][:-1] + '{{[02]}}'
                ret = vt if b.returns == 'vector' else 'void'
                body.append('  ' + ('%r = ' if ret != 'void' else '') + f'call {ret} @{name}({", ".join(call)})')
                decl.add(f'declare {ret} @{name}({", ".join(c.rsplit(" ", 1)[0] for c in call)})')
                if ret != 'void':
                    v = '%r'
                    if vec == 'v32f32':
                        body.append(f'  %r.i = bitcast {vt} %r to <32 x i32>')
                        v = '%r.i'
                    body.append(f'  call void @llvm.riscv.tt.sfpwritelreg(<32 x i32> {v}, i32 7)')
                # A function has to leave the mask and its stack as they were (MSK-002). Only mode 0 pushes and pops.
                pops = int(with_old or bool(cc))
                if cc and not with_old:
                    body.insert(0, '  call void @llvm.riscv.tt.sfppushc(i32 0)')
                    lines.insert(0, 'sfppushc 0')
                if mode == 0:
                    pops += {'sfppushc': 1, 'sfppopc': -1}.get(n, 0)
                body += ['  call void @llvm.riscv.tt.sfppopc(i32 0)'] * pops
                lines += ['sfppopc 0'] * pops
                checks = ''.join(f'; CHECK{"-NEXT" if i else ""}: {l.replace(" ", "{{[[:space:]]+}}", 1)}{{{{$}}}}\n' for i, l in enumerate(lines))
                s += f'define void @f{fn}() nounwind {{\n; CHECK-LABEL: f{fn}:\n{checks}; CHECK-NEXT: ret\n' + '\n'.join(body) + '\n  ret void\n}\n\n'
                fn += 1
    return s


def runtime_test(bs, tab):
    """Immediates known at run time: the field is made by shifts, and the pseudo gets the pointer and the field."""
    s = """; Spec: PAS-synth_opcode
; Written by gen.py. An immediate that is known only at run time is cut to its
; width and moved to its place in the instruction word. Three instructions take
; any value instead. It is loaded whole, in two halves, and the form with a
; register is used. Spec: PAS-immvar_expand_2
; RUN: llc -mtriple=riscv32 -mcpu=tt-bh-tensix -stop-after=finalize-isel < %s | FileCheck %s

"""
    for n, b in bs.items():
        if n not in SELECT:
            continue
        form = SELECT[n][0]
        for suffix, cc, modes in variants(b):
            f = form.replace('_CG', '_CC_CG') if suffix else form
            if f not in RUNTIME:
                continue
            insn = tab[base_of(f)]
            fld = insn.fields[runtime_imm(insn)]
            bits = runtime_bits(f, insn, bs)
            left, right = 32 - bits, 32 - bits - fld['lsb']
            call = []
            for a in b.args:
                if a['type'] == 'vector':
                    call.append('<32 x float> poison' if n in FLOAT else '<32 x i32> poison')
                elif a['type'] == 'pointer':
                    call.append('ptr %p')
                elif a['name'] == 'i':
                    call.append('i32 %i')
                else:
                    call.append(f'i32 {modes[0] if a["name"] == "mode" else 0}')
            ret = 'void' if b.returns == 'void' else call[1].rsplit(' ', 1)[0]
            use = '' if ret == 'void' else ('  %v = bitcast <32 x float> %r to <32 x i32>\n' if n in FLOAT else '  %v = bitcast <32 x i32> %r to <32 x i32>\n') + '  call void @llvm.riscv.tt.sfpwritelreg(<32 x i32> %v, i32 0)\n'
            pseudo = 'Pseudo' + f.replace('_CG', '') + '_RT'
            s += f'; CHECK-LABEL: name: {n}{suffix}\n; CHECK: [[P:%[0-9]+]]:gpr = COPY $x10\n'
            if n in WHOLE:
                # Spec: PAS-immvar_expand_2. The low half with mode 2 clears the high one, which mode 8 then writes.
                s += """; CHECK-DAG: [[HI:%[0-9]+]]:gpr = SRLI [[I:%[0-9]+]], 16
; CHECK-DAG: [[A:%[0-9]+]]:gpr = SLLI [[I]], 16
; CHECK: [[B:%[0-9]+]]:gpr = SRLI {{(killed )?}}[[A]], 16
; CHECK: [[L:%[0-9]+]]:sfpr, {{.*}} = PseudoSFPLOADI_RT %{{[0-9]+}}, [[P]], {{(killed )?}}[[B]], 2,
; CHECK: [[C:%[0-9]+]]:gpr = SLLI {{(killed )?}}[[HI]], 16
; CHECK: [[D:%[0-9]+]]:gpr = SRLI {{(killed )?}}[[C]], 16
; CHECK: [[V:%[0-9]+]]:sfpr, {{.*}} = PseudoSFPLOADI_RT {{(killed )?}}[[L]], [[P]], {{(killed )?}}[[D]], 8,
"""
                s += WHOLE[n].replace('_CG', suffix.upper() + '_CG').replace('MODE', str(modes[0]))
            else:
                s += f'; CHECK: [[A:%[0-9]+]]:gpr = SLLI %{{{{[0-9]+}}}}, {left}\n'
                s += (f'; CHECK: [[B:%[0-9]+]]:gpr = SRLI {{{{(killed )?}}}}[[A]], {right}\n; CHECK: {pseudo} {{{{.*}}}}[[P]], {{{{(killed )?}}}}[[B]]' if right else
                      f'; CHECK: {pseudo} {{{{.*}}}}[[P]], {{{{(killed )?}}}}[[A]]') + '\n'
            # A comparison has to stand between a push and its pop (MSK-002).
            push, pop = [f'  call void @llvm.riscv.tt.{x}(i32 0)\n' if suffix else '' for x in ('sfppushc', 'sfppopc')]
            s += f'define void @{n}{suffix}(ptr %p, i32 %i) nounwind {{\n{push}  ' + ('%r = ' if ret != 'void' else '')
            s += f'call {ret} @{llvm_name(n + suffix)}({", ".join(call)})\n{use}{pop}  ret void\n}}\n\n'
    return s

def clang_builtins():
    """The first version of B5's list. Written only if the file is missing, because it is B5's from then on."""
    s = head('BuiltinsRISCVXTTensix.td', """
The builtins of the Tensix coprocessor, as SFPI declares them. Those that
only SFPI 7.67.0 has are at the end.

An argument that has to be a constant is not marked as one. It often is a
parameter of a function that is inlined later, so only the backend can tell.""")
    s += """class TensixBuiltin<string prototype> : TargetBuiltin {
  let Spellings = ["__builtin_rvtt_" # NAME];
  let Prototype = prototype;
  let Features = "xtttensixbh";
}

let Attributes = [NoThrow] in {
"""
    ctype = {'vector': '__xtt_vector', 'unsigned': 'unsigned int', 'int': 'int', 'void': 'void',
             'pointer': 'unsigned long int volatile*'}
    for b in yaml.safe_load(open(f'{HERE}/../../spec/builtins.yaml'))['builtins']:
        n = b['id'][4:]
        if 'operands' in b:
            args = [o['type'] for o in b['operands']]
            ret = b['returns']
        elif n in OLD_SFPI or n == 'sfpxiadd_i_lv':
            ret, args = re.fullmatch(r'(\w+) \w+\((.*)\)', b['prototype']).groups()
            args = [a.split()[0] for a in args.split(', ') if a]
        elif b.get('sfpi'):
            continue  # B5: another builtin of today does the same, or has the same name and other operands.
        else:
            args, ret = [], b['returns']
        t = lambda x: ctype.get(x) or '__xtt_' + x.replace('__xtt_', '')
        proto = f'{t(ret)}({", ".join(map(t, args))})'
        line = f'def {n} : TensixBuiltin<"{proto}">;'
        if len(line) > 80:
            line = f'def {n}\n    : TensixBuiltin<"{proto}">;'
        while len(last := line.split('\n')[-1]) > 80:
            cut = line.rfind(', ', 0, len(line) - len(last) + 77) + 2
            line = f'{line[:cut]}"\n                    "{line[cut:]}'
        s += f'// Spec: BLT-{n}\n{line}\n'
    return s + '} // Attributes = [NoThrow]\n'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--llvm', default=os.environ.get('LLVM_SRC'))
    args = ap.parse_args()
    tab = load()
    bs = builtins()
    files = {'llvm/lib/Target/RISCV/RISCVInstrInfoXTTensixGen.td': instructions(tab, bs) + '\n' + selection(bs, tab),
             'llvm/include/llvm/IR/IntrinsicsRISCVXTTensix.td': intrinsics(bs),
             f'{MC}/valid.s': mc_valid(tab), f'{MC}/invalid.s': mc_invalid(tab)}
    for n in SELECT:
        files[f'{CODEGEN}/{n.replace("_", "-")}.ll'] = codegen_test(bs[n], tab)
    files[f'{CODEGEN}/run-time.ll'] = runtime_test(bs, tab)
    once = 'clang/include/clang/Basic/BuiltinsRISCVXTTensix.td'
    if not args.check and not os.path.exists(f'{args.llvm}/{once}'):
        files[once] = clang_builtins()
    bad = 0
    for path, text in files.items():
        full = f'{args.llvm}/{path}'
        if args.check:
            same = os.path.exists(full) and open(full).read() == text
            bad += not same
            if not same:
                print(f'gen: {path} differs from what the tables give')
        else:
            os.makedirs(os.path.dirname(full), exist_ok=True)
            open(full, 'w').write(text)
    print(f'gen: {len(files)} files, {bad} different' if args.check else f'gen: {len(files)} files written')
    sys.exit(bool(bad))


if __name__ == '__main__':
    main()
