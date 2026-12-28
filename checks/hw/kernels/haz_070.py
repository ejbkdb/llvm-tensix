#!/usr/bin/env python3
"""HAZ-070 in Qwen's own kernel: does clearing both banks of SrcB while unpacker 0 works cost data?

  haz_070.py [--rounds 200]     in Qwen's image only, about two minutes:
     checks/hw/card run --name haz_070 --check haz_070 --ids HAZ-070 --first 400 --image tt-model/qwen4-35b-a3b-tt-p150:25a29aad4626 \\
       -e TT_METAL_CACHE=/tmp/cache -- python3 $PWD/checks/hw/kernels/haz_070.py

Runs models/common/modules/moe/batched_experts.py of the image, with its real sizes (hidden 2048, intermediate 512, 8 experts per row), random
weights, and 1 to 16 rows. UNPACR_NOP.md:246-257: an unpack on unpacker 0 during the clear can lose writes to SrcA if unpacker 0's last own
clear had value 2 or 3, or if it had none since the reset. So the same kernel runs in five forms:
  as it is        nothing changed. Run before all others with what the card was left with (untouched), and after "last 0" and "last 1", which
                  leave their state to it
  waits           the two STALLWAITs of the row around the clear
  last 0          unpacker 0 clears once with value 0 in the kernel's init. The document calls this state safe
  last 1          the same with value 2, which writes ones. The document calls this state unsafe
  last -inf       value 1, which writes minus infinity, as a maximum over rows or a top-k leaves it. The document calls this state safe, a comment in
                  Tenstorrent's tests (custom_mm_test.cpp, matmul_custom_compressed_test.cpp) calls every value but 0 unsafe
  last 1, waits, last -inf, waits   both
The switches are added to a copy of the library header in this container, off by default. Every result word is compared with the first result of
"waits", and that with torch.

It fails if a form with the waits, or the kernel as it is after "last 0" or untouched, ever differs. What the other states do is reported only: no kernel
library function clears SrcA with ones, but several do with minus infinity. The other way into it, no clear since the reset: `card reset`, then this with --state, whose "as found" is the answer.
What a pass proves: no lost data in this many calls on 24 to 64 cores. What it does not prove: that it cannot happen with other timing.
Covers: HAZ-070
"""
import argparse, collections, os, sys, time
import torch, ttnn
from models.common.modules.moe import batched_experts as op, streaming_experts as st

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--rounds', type=int, default=200, help='0: only leave the safe state behind')
ap.add_argument('--state', action='store_true', help='only: which cores are in the unsafe state, shown to be able to tell, and set it back')
ap.add_argument('--arm', action='store_true', help='only: leave every core in the unsafe state, for a reset that follows. The next run must be --state')
a = ap.parse_args()
ROOT, W = '/opt/tt-metal', '/tmp/haz_070'
os.makedirs(W, exist_ok=True)
path = f'{ROOT}/models/demos/deepseek_v3_b1/kernel_includes/tt_metal/third_party/tt_llk/tt_llk_blackhole/llk_lib/llk_unpack_AB_custom_mm.h'
text = open(path).read()
CLEAR = '        TTI_UNPACR_NOP(SrcB, 0, 0, 0, 0, 0, 1, 0, p_unpacr_nop::CLR_SRC);\n'
INIT = '    cfg_reg_rmw_tensix<THCON_SEC0_REG2_Haloize_mode_RMW>(transpose ? 1 : 0);\n'
if 'HW_WAIT' not in text:
    assert text.count(CLEAR) == text.count(INIT) == 1, 'the library is not the one this test was written for'
    text = text.replace(CLEAR, '#ifdef HW_WAIT\n        TTI_STALLWAIT(p_stall::STALL_UNPACK, p_stall::UNPACK0 | p_stall::UNPACK1);\n#endif\n' + CLEAR +
                        '#ifdef HW_WAIT\n        TTI_STALLWAIT(p_stall::STALL_UNPACK, p_stall::UNPACK1);\n#endif\n')
    text = text.replace(INIT, '#ifdef HW_LAST\n    TTI_UNPACR_NOP(SrcA, 0, 0, 0, 0, 0, 0, HW_LAST, p_unpacr_nop::CLR_SRC);\n'
                        '    TTI_STALLWAIT(p_stall::STALL_UNPACK, p_stall::UNPACK0);\n#endif\n' + INIT)
    with open(path, 'w') as f:
        f.write(text)
FORMS = {'as it is': '', 'waits': '#define HW_WAIT\n', 'last 0': '#define HW_LAST 0\n', 'last 1': '#define HW_LAST 2\n',
         'last 1, waits': '#define HW_LAST 2\n#define HW_WAIT\n', 'last -inf': '#define HW_LAST 1\n', 'last -inf, waits': '#define HW_LAST 1\n#define HW_WAIT\n'}
kernel = str(op._KERNEL)
source = {}
for n, d in FORMS.items():
    source[n] = kernel
    if d:
        source[n] = f'{W}/{n.replace(" ", "_").replace(",", "")}.cpp'
        with open(source[n], 'w') as f:
            f.write(f'{d}#include "{kernel}"\n')

H, I, E, TOP = 2048, 512, 24, 8
torch.manual_seed(1)
dev = ttnn.open_device(device_id=0)
banks = dev.dram_grid_size().x
gate, up, down = (torch.randn(E, H, I) * .05 for _ in range(3))
down = down.transpose(1, 2).contiguous()
put = lambda t, k, n: ttnn.from_torch(st.shuffle_for_banks(t, banks).reshape(1, 1, E * k, n), dtype=ttnn.bfloat4_b, layout=ttnn.TILE_LAYOUT,
                                      device=dev, memory_config=st.stream_weight_memory_config(dev, E * k, n))
gu = put(st.interleave_gate_up_for_banks(torch.cat([gate, up], 2), banks), H, 2 * I)
dn = put(down, I, H)
ops, inputs, first, want = {}, {}, {}, {}
ROWS = (1, 2, 4, 8, 16)
fail = []
for rows in ROWS:
    for n in FORMS:
        ops[rows, n] = op.BatchedExperts(dev, gu, dn, hidden=H, intermediate=I, stored_experts=E, top_k=TOP, rows=rows)
    o = ops[rows, n]
    count = min(o.selected - 1, 20)
    ids = torch.randperm(E)[:count]
    sel = torch.zeros(1, 1, 1, o.metadata_width, dtype=torch.int32)
    sel[0, 0, 0, :count], sel[0, 0, 0, -1] = ids, count
    route = torch.zeros(1, 1, rows, o.metadata_width)
    for r in range(rows):
        route[0, 0, r, torch.randperm(count)[:TOP]] = torch.rand(min(TOP, count)) + .1
    x = torch.randn(1, 1, rows, H)
    inputs[rows] = [ttnn.from_torch(x.bfloat16(), dtype=ttnn.bfloat16, layout=ttnn.TILE_LAYOUT, device=dev, memory_config=ttnn.L1_MEMORY_CONFIG),
                    ttnn.from_torch(sel, dtype=ttnn.uint16, layout=ttnn.ROW_MAJOR_LAYOUT, device=dev, memory_config=ttnn.L1_MEMORY_CONFIG),
                    ttnn.from_torch(route.bfloat16(), dtype=ttnn.bfloat16, layout=ttnn.ROW_MAJOR_LAYOUT, device=dev, memory_config=ttnn.L1_MEMORY_CONFIG)]
    want[rows] = sum(route[0, 0, :, s:s + 1] * ((torch.nn.functional.silu(x[0, 0] @ gate[e]) * (x[0, 0] @ up[e])) @ down[e]) for s, e in enumerate(ids))
# (what runs, what the unpacker's last clear was before it). A form with "last" sets it itself, on every core it runs on.
STEPS = [('waits', ''), ('last 0', ''), ('as it is', 'after last 0'), ('last 1', ''), ('as it is', 'after last 1'), ('last 1, waits', ''), ('waits', 'after last 1'),
         ('last 0', ''), ('last -inf', ''), ('as it is', 'after last -inf'), ('last -inf, waits', ''), ('waits', 'after last -inf')]
bad, words, t0 = collections.Counter(), collections.Counter(), time.time()


def call(n, state, rows):
    op._KERNEL = op.Path(source[n])
    r = ops[rows, n](*inputs[rows])
    t = ttnn.to_torch(r).view(torch.int16).clone()
    ttnn.deallocate(r)
    first.setdefault(rows, t)
    d = int((t != first[rows]).sum())
    bad[n, state, rows] += d > 0
    words[n, state, rows] += d
    return t


def cores(rows, stage):
    """The cores of a stage: [(x, y)] by bank and part."""
    o = ops[rows, 'waits']
    return [[(c.x, c.y) for c in row] for row in op._bank_workers(dev, o._bank_cores, o.splits[stage])]


def state(what, times=20):
    """Which cores are in the unsafe state? The kernel as it is with 16 rows: in its last stage every core makes output columns of its own.
    Cores that work in the first stage only show as a difference that all columns share. Prints and returns the cores with a wrong word."""
    want = call('waits', 'state', 16).reshape(16, H).clone()
    last, wrong = cores(16, 1), collections.Counter()
    for i in range(times):
        d = (call('as it is', 'state', 16).reshape(16, H) != want).sum(0)
        width = H // len(last) // len(last[0])
        for b, row in enumerate(last):
            for k, c in enumerate(row):
                wrong[c] += int(d[(b * len(row) + k) * width:(b * len(row) + k + 1) * width].sum())
    n = sum(len(r) for r in last)
    print(f'  {what}: {sum(v > 0 for v in wrong.values())} of {n} cores of the last stage give wrong words with 16 rows in {times} calls. Right: '
          f'{sorted(c for c in wrong if not wrong[c])}', flush=True)
    return {c for c in wrong if wrong[c]}


def restore():
    """The state outlives this program, closing the device and other programs. Leave the safe one on every core that was used."""
    for rows in ROWS:
        call('last 0', 'at the end', rows)


used = {s: sorted({c for rows in ROWS for row in cores(rows, s) for c in row}) for s in (0, 1)}
print(f'cores of the first stage, any size: {used[0]}\ncores of the last stage, any size: {used[1]}\n'
      f'first stage only: {sorted(set(used[0]) - {c for r in cores(16, 1) for c in r})}, last stage but not with 16 rows: '
      f'{sorted(set(used[1]) - {c for r in cores(16, 1) for c in r})}')
if a.arm:
    for rows in ROWS:
        call('last 1', 'state', rows)
    armed = state('left behind')
    ttnn.close_device(dev)
    print(f'HAZ-070 armed {"PASS" if armed else "FAIL"}: {len(armed)} cores are left in the unsafe state')
    sys.exit(not armed)
if a.state:
    try:
        found = state('as found')
        for rows in ROWS:
            call('last 1', 'state', rows)
        armed = state('after last 1 on every core')
    finally:
        restore()
    left = state('after last 0 on every core')
    ttnn.close_device(dev)
    print(f'HAZ-070 state {"FAIL: unsafe cores are left" if left else "PASS: no unsafe core is left"}, as found: {len(found)}, provoked: {len(armed)}')
    sys.exit(bool(left))
ALONE = a.rounds // 4
try:
    untouched = {rows: [] for rows in ROWS}
    for i in range(ALONE):          # before anything here has set the state
        for rows in ROWS:
            untouched[rows].append(call('as it is', 'untouched', rows))
    first.clear(); bad.clear(); words.clear()
    for i in range(a.rounds):
        for n, before in STEPS:      # all sizes with one form, then the next form: sizes share cores
            for rows in ROWS:
                call(n, before, rows)
        with open(os.environ['PROGRESS'], 'w') as p:
            p.write(f'haz_070 round {i + 1}\n')
finally:
    restore()
for rows, v in untouched.items():
    for t in v:
        d = int((t != first[rows]).sum())
        bad['as it is', 'untouched', rows] += d > 0
        words['as it is', 'untouched', rows] += d
print(f'{a.rounds} rounds, {time.time() - t0:.0f} s. Calls whose result differs from the first with the waits, of {a.rounds} ({ALONE} for untouched), and the words that differ')
for n, state in [('as it is', 'untouched')] + list(dict.fromkeys(STEPS)) + [('last 0', 'at the end')]:
    print(f'  {n:18}{state:17}' + ''.join(f'  {rows:2} rows: {bad[n, state, rows]:4} ({words[n, state, rows]})' for rows in ROWS))
    if 'waits' in n or n not in ('last 1', 'last -inf') and state not in ('after last 1', 'after last -inf'):
        fail += [f'{n} {state}, {rows} rows' for rows in ROWS if bad[n, state, rows]]
for rows, w in want.items():
    g = first[rows].view(torch.bfloat16).float().reshape(rows, H)
    c = float(torch.corrcoef(torch.stack([g.flatten(), w.flatten()]))[0, 1])
    print(f'  {rows:2} rows: correlation with torch {c:.4f}')
    if c < .97:
        fail.append(f'{rows} rows: the result is not the product')
print(f'HAZ-070 in batched_experts_kernel {"FAIL " + str(fail) if fail else "PASS"}, {len(ops[1, "waits"]._bank_cores)} banks')
ttnn.close_device(dev)
sys.exit(bool(fail))
