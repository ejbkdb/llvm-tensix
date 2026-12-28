#!/usr/bin/env python3
"""Does the firmware put into gp what S1's checker assumes for a kernel: the address of the kernel's __global_pointer$?

  test_gp.py [<firmware folder>] <folder of kernels>...      no card. The firmware is /ref/models/ttdev/firmware/<processor>/<processor>.elf by default

A kernel never sets gp. program.py takes its value from the kernel's symbol, and this test looks at the other side: it works out the value from the firmware's own
instructions, `lui gp` and `addi gp, gp`, and compares it with the symbol in every kernel for the same processor. A folder is searched for <processor>.elf, as V5 --keep
writes them. A processor without firmware or without a kernel is named, and is a failure if it is one of the five of a Tensix core. Kernels without the symbol are
counted: for them program.py assumes nothing.
What a pass proves: for these programs the assumption holds. What it does not prove: anything about firmware of another release. tt-lab has no
firmware of this kind.
"""
import collections, glob, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, f'{HERE}/../../tools/trace']
import evidence
from program import M32, Elf, sets, step, UNKNOWN, const

# processor of a kernel file: firmware that runs before it
FIRMWARE = {'brisc': 'brisc', 'ncrisc': 'ncrisc', 'trisc0': 'trisc0', 'trisc1': 'trisc1', 'trisc2': 'trisc2', 'erisc': 'active_erisc', 'idle_erisc': 'idle_erisc',
            'subordinate_idle_erisc': 'subordinate_idle_erisc'}
NEEDED = ('brisc', 'ncrisc', 'trisc0', 'trisc1', 'trisc2')


def gp_of(path):
    """(what the firmware's instructions put into gp, or a text that says why it is not known, a remark). It may restore gp from a word of the stack in which it
    has saved it: the Ethernet firmware does so in enter_reset."""
    elf = Elf(path)
    code = elf.code
    saved = {(w >> 25) << 5 | w >> 7 & 31 for w in code.values() if w & 0x7f == 0x23 and w >> 12 & 7 == 2 and w >> 15 & 31 == 2 and w >> 20 & 31 == 3}       # sw gp, n(sp)
    writes, back = [], []
    for a in sorted(code):
        if sets(code[a]) == 3:
            w = code[a]
            (back if w & 0x7f == 3 and w >> 12 & 7 == 2 and w >> 15 & 31 == 2 and w >> 20 in saved else writes).append(a)      # lw gp, n(sp)
    if not writes:
        return 'never sets gp', ''
    if writes != list(range(writes[0], writes[0] + 4 * len(writes), 4)):
        return 'sets gp in several places: ' + ', '.join(map(hex, writes[:6])), ''
    r = [const(0)] + [UNKNOWN] * 31
    for a in writes:
        r[3] = step(code[a], a, r)[1]
    if r[3][0] != M32:
        return 'sets gp to a value that is not in the code', ''
    if r[3][1] != elf.gp:
        return f'puts {r[3][1]:#x} into gp, and its own __global_pointer$ is ' + ('missing' if elf.gp is None else hex(elf.gp)), ''
    return r[3][1], 'restored from the stack at ' + ', '.join(map(hex, back)) if back else ''


args = sys.argv[1:]
top = args.pop(0) if args and os.path.exists(f'{args[0]}/brisc/brisc.elf') else '/ref/models/ttdev/firmware'
if not args:
    sys.exit(__doc__)
evidence.start('hazards_gp', target='none')
fail, counts = [], collections.Counter()
kernels = collections.defaultdict(collections.Counter)
for d in args:
    for f in glob.glob(f'{d}/**/*.elf', recursive=True):
        proc = os.path.basename(f)[:-4]
        if proc in FIRMWARE:
            e = Elf(f)
            kernels[proc]['writes gp' if any(sets(w) == 3 for w in e.code.values()) else 'no symbol' if e.gp is None else e.gp] += 1
for proc, firmware in FIRMWARE.items():
    path = f'{top}/{firmware}/{firmware}.elf'
    value, remark = gp_of(path) if os.path.exists(path) else ('no firmware to read', '')
    show = lambda v: hex(v) if isinstance(v, int) else v
    print(f'{proc:24}firmware: {show(value):14}  kernels: ' + (', '.join(f'{n} with {show(v)}' for v, n in kernels[proc].items()) or 'none') + (f'    ({remark})' if remark else ''))
    counts['processors'] += 1
    counts['kernels'] += sum(kernels[proc].values())
    if not isinstance(value, int):
        if proc in NEEDED or value != 'no firmware to read':
            fail.append(f'{proc}: {value}')
        continue
    counts['firmware_values_read'] += 1
    if not kernels[proc] and proc in NEEDED:
        fail.append(f'{proc}: no kernel to compare with')
    counts['kernels_with_the_firmwares_value'] += kernels[proc][value]
    counts['kernels_without_the_symbol'] += kernels[proc]['no symbol']          # for these program.py assumes nothing
    fail += [f'{proc}: {n} kernels with {show(v)}, the firmware puts {show(value)} into gp' for v, n in kernels[proc].items() if v not in (value, 'no symbol')]
for x in fail:
    print('FAIL', x)
print(f'gp {"FAIL" if fail else "PASS"}: {dict(counts)}')
evidence.write('hazards_gp', target='none', counts=dict(counts), failures=fail)
sys.exit(bool(fail))
