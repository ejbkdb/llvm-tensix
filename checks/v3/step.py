#!/usr/bin/env python3
"""Runs the built programs of one V3 job on one Tensix core, one step at a time. Started by run.py with the test Python.

  step.py <job.json>

job: {"elfs": folder of brisc.elf, unpack.elf and pack.elf, "groups": [{"math": elf, "programs": [[name, input file, output
file, number], ...]}], "limit": seconds a program may take or null, "sim": path or null, "progress": file or null}
Prints "run <name>" before a program and "ok <name>" after it. If the simulator stops, the last "run" names the culprit.
"""
import json, os, re, sys, time

job = json.load(open(sys.argv[1]))
A = dict(re.findall(r'#define (V3_\w+) (0x[0-9a-f]+)', open(f'{os.path.dirname(os.path.abspath(__file__))}/driver/layout.h').read()))
A = {k: int(v, 16) for k, v in A.items()}
from ttexalens import tt_exalens_init
from ttexalens.coordinate import OnChipCoordinate
from ttexalens.tt_exalens_lib import load_elf, read_from_device, write_to_device, write_words_to_device
ctx = tt_exalens_init.init_ttexalens(**({'simulation_directory': job['sim']} if job['sim'] else {}))
CORE = '0,0'
regs = OnChipCoordinate.create(CORE, device=ctx.devices[0]).noc_block.get_register_store()
ALL = 1 << 11 | 7 << 12 | 1 << 18  # BRISC, the three TRISCs and NCRISC


def reset(hold):
    v = regs.read_register('RISCV_DEBUG_REG_SOFT_RESET_0')
    regs.write_register('RISCV_DEBUG_REG_SOFT_RESET_0', v | ALL if hold else v & ~(1 << 11))


def word(a):
    return int.from_bytes(read_from_device(CORE, a, num_bytes=4), 'little')


def say(*x):
    print(*x, flush=True)


for g in job['groups']:
    reset(True)
    for risc, elf in (('brisc', f'{job["elfs"]}/brisc.elf'), ('trisc0', f'{job["elfs"]}/unpack.elf'), ('trisc1', g['math']),
                      ('trisc2', f'{job["elfs"]}/pack.elf')):
        load_elf(elf_file=elf, location=CORE, risc_name=risc, verify_write=not job['sim'])
    for a in ('V3_GO', 'V3_NOW', 'V3_DONE'):
        write_words_to_device(CORE, A[a], [0])
    reset(False)
    for n, (name, src, dst, i) in enumerate(g['programs'], 1):
        say('run', name)
        if job['progress']:
            with open(job['progress'], 'w') as f:
                f.write(f'v3 {n} {name}\n')
        write_to_device(CORE, A['V3_IN'], open(src, 'rb').read())
        write_words_to_device(CORE, A['V3_PROGRAM'], [i])
        write_words_to_device(CORE, A['V3_GO'], [n])
        t = time.time()
        while word(A['V3_DONE']) != n:
            if job['limit'] and time.time() - t > job['limit']:
                say(f'stuck {name} after {job["limit"]} s')
                os._exit(3)
        with open(f'{dst}.part', 'wb') as f:
            f.write(bytes(read_from_device(CORE, A['V3_OUT'], num_bytes=12288)))
        os.replace(f'{dst}.part', dst)
        say('ok', name)
    write_words_to_device(CORE, A['V3_GO'], [A['V3_STOP']])
    time.sleep(0.01)
reset(True)
say('end')
os._exit(0)
