#!/opt/llk-venv/bin/python3
"""Where the five processors of each Tensix core are, read over the debug bus without halting them. Works beside a running job.

  where.py [core ...]     cores such as 0,0. Without any, every worker core. Cores in the same place share a line.
"""
import collections, sys
from ttexalens import tt_exalens_init
from ttexalens.coordinate import OnChipCoordinate

RISCS = ['brisc', 'ncrisc', 'trisc0', 'trisc1', 'trisc2']
ctx = tt_exalens_init.init_ttexalens()
dev = ctx.devices[0]
cores = sys.argv[1:] or [c.to_str('logical') for c in dev.get_block_locations('functional_workers')]
seen = collections.defaultdict(list)
for c in cores:
    b = OnChipCoordinate.create(c, device=dev).noc_block
    held = b.get_register_store().read_register('RISCV_DEBUG_REG_SOFT_RESET_0')
    row = []
    for r in RISCS:
        d = b.get_risc_debug(r)
        pcs = {d.get_pc() for _ in range(8)}
        row.append(f'{r} ' + ('in reset' if d.is_in_reset() else f'{min(pcs):#x}' + (f'..{max(pcs):#x}' if len(pcs) > 1 else '')))
    seen['  '.join(row) + f'  soft_reset {held:#x}'].append(c)
for k, v in sorted(seen.items(), key=lambda x: -len(x[1])):
    print(f'{len(v)} cores ({" ".join(v[:6])}{" ..." if len(v) > 6 else ""}): {k}')
