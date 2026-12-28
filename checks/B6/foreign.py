#!/usr/bin/env python3
"""No program has an SFPNOP of the compiler if the compiler chose no vector instruction in it.

  foreign.py [--list] [--stuck SECONDS] FOLDER      a folder of kernels as checks/v5/run.py --keep leaves them

SFPNOP is an instruction of the vector unit, which the three threads of a Tensix core share. A schedule of SFPLOADMACRO can count such
instructions, whoever issues them (HAZ-025, SFPLOADMACRO.md:157). An SFPNOP that the compiler adds to the unpack thread then moves the
schedule of the math thread, and the result is wrong on the card. So a wait may stand only where a pair with a chosen instruction needs it
(ADR-015). A program without a chosen vector instruction has no such pair.
Prints a table by processor: programs, those with an SFPNOP, those with one and no other vector instruction, those with one from the
compiler, and the number of these SFPNOPs. --list prints the programs of trisc0 and trisc2 that have both an SFPNOP and other vector
instructions, with who wrote each kind.
Exit code 1: a program has an SFPNOP of the compiler and no vector instruction of the compiler; or no program was found.
What it relies on: debug information. An instruction is hand-written if its source line names it in a TTI_, TT_ or TT_OP_ macro, as
checks/hazards/kernels.py decides. An SFPNOP of the compiler has the source line of its neighbour, which names another instruction.
What a pass proves: this rule, for these programs. Not that each SFPNOP is needed: fuzz.py asks that.
What it does not see: a vector instruction that is pushed by a store. A program whose only chosen instructions are such stores would fail.
"""
import argparse, collections, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [f'{ROOT}/checks/hazards', f'{ROOT}/tools/trace']
import evidence, kernels, pool
from program import BY_OPCODE
from table import unrot

# Not SFPI's: that one stops with an internal error in some firmware, see checks/cc/riscv-tt-elf-objdump.
OBJDUMP = f"{os.environ['LLVM_BUILD']}/bin/llvm-objdump"


def one(path):
    """Counts of vector instructions by (whether it is SFPNOP, who wrote it)."""
    text = subprocess.run([OBJDUMP, '-d', '--mcpu=tt-bh-tensix', path], capture_output=True, text=True, check=True).stdout
    lines = re.findall(r'^ *([0-9a-f]+): ([0-9a-f]+) *\t(\S+)', text, re.M)
    if not lines:
        raise RuntimeError(f'{path}: no instructions')
    found = {}
    for a, word, name in lines:
        if name == '<unknown>':
            # The programmer may write any word. One with fields that the assembler does not know, such as an SFPADD that names L0 in place of
            # the constant 1, still has its opcode.
            word = int(word, 16)
            insn = BY_OPCODE.get(unrot(word) >> 24) if len(f'{word:x}') > 4 and word & 3 != 3 else None
            if not insn:
                raise RuntimeError(f'{path}: nobody can read {word:#x} at {a}')
            name = insn.name.lower()
        if name.startswith('sfp'):
            found[int(a, 16)] = name
    # Where there is no SFPNOP nothing can fail, and the origin of the others does not matter.
    where = kernels.locate(path, found) if 'sfpnop' in found.values() else {}
    count = collections.Counter()
    for a, name in found.items():
        count[name == 'sfpnop', 'hand' if kernels.origin(name, where.get(a, [])) == 'hand-written' else 'compiler'] += 1
    return count


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folder')
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--stuck', type=float, default=pool.STUCK)
    a = ap.parse_args()
    evidence.start('b6.foreign', target='none')
    files = sorted(f'{d}/{f}' for d, _, fs in os.walk(a.folder) for f in fs if re.fullmatch(r'trisc\d\w*\.elf', f))
    table, wrong = collections.defaultdict(collections.Counter), []
    for i, n in pool.each(one, files, int(os.environ.get('CPUS', 8)), a.stuck):
        row, nops, mine = table[re.search(r'trisc\d', os.path.basename(files[i]))[0]], n[True, 'hand'] + n[True, 'compiler'], n[True, 'compiler']
        others = n[False, 'hand'] + n[False, 'compiler']
        row.update({'programs': 1, 'with SFPNOP': int(nops > 0), 'of them without another vector instruction': int(nops > 0 and not others),
                    'with SFPNOP of the compiler': int(mine > 0), 'SFPNOPs of the compiler': mine, 'SFPNOPs by hand': nops - mine})
        if a.list and nops and others and 'trisc1' not in files[i]:
            print(f"    {files[i]}: SFPNOP: {nops - mine} by hand, {mine} of the compiler; others: {n[False, 'hand']} by hand, {n[False, 'compiler']} of the compiler")
        if mine and not n[False, 'compiler']:
            wrong.append(f"{files[i]}: {mine} SFPNOP of the compiler, and it chose no vector instruction ({n[False, 'hand']} are by hand)")
    if not files:
        wrong.append('no programs')
    for w in sorted(wrong)[:10]:
        print('   ', w)
    if len(wrong) > 10:
        print(f'    ... and {len(wrong) - 10} more')
    for name, row in sorted(table.items()):
        print(f'foreign: {name}: ' + ', '.join(f'{v} {k}' for k, v in row.items()))
    print(f'foreign {"FAIL" if wrong else "PASS"}: {len(files)} programs, {len(wrong)} wrong')
    evidence.write('b6.foreign', target='none', ids=['ADR-015', 'HAZ-025'], failures=wrong, counts={f'{t}, {k}': v for t, row in table.items() for k, v in row.items()},
                   notes='Counts SFPNOPs in finished programs by who wrote them.')
    sys.exit(bool(wrong))
