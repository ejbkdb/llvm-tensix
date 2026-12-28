#!/usr/bin/env python3
"""One side of haz_021.py: tt-metal operations whose kernels set Misc and then use SFPLOADMACRO.

  haz_021_job.py <output folder> <rounds>

Every operation runs once in each round, on one tile for each core, so every core runs the kernel's own init and then its first
SFPLOADMACRO each time. The order changes with the round, so that Misc holds another kernel's setting before. Keeps the raw result words of
the first round, and counts for every operation the rounds whose result differs from it.
"""
import os, random, sys
import torch, ttnn
out, rounds = sys.argv[1], int(sys.argv[2])
progress = os.environ.get('PROGRESS')
d = ttnn.open_device(device_id=0)
g = d.compute_with_storage_grid_size()
tiles = g.x * g.y
torch.manual_seed(1)
shape = (1, 1, 32, 32 * tiles)
sign = torch.where(torch.rand(shape) < 0.5, -1.0, 1.0)
f = [sign * torch.exp2(torch.rand(shape) * 40 - 20), torch.randn(shape) * 100]
i = [torch.randint(-2**31 + 1, 2**31 - 1, shape, dtype=torch.int32) for _ in range(2)]
put = lambda t, kind: ttnn.from_torch(t, dtype=kind, layout=ttnn.TILE_LAYOUT, device=d)
f32, b16, i32 = ([put(t, k) for t in v] for v, k in ((f, ttnn.float32), (f, ttnn.bfloat16), (i, ttnn.int32)))
OPS = {'reciprocal_float32': lambda: ttnn.reciprocal(f32[0]), 'reciprocal_bfloat16': lambda: ttnn.reciprocal(b16[0]),
       'maximum_float32': lambda: ttnn.maximum(f32[0], f32[1]), 'minimum_float32': lambda: ttnn.minimum(f32[0], f32[1]),
       'maximum_bfloat16': lambda: ttnn.maximum(b16[0], b16[1]), 'maximum_int32': lambda: ttnn.maximum(i32[0], i32[1])}
first, differ = {}, dict.fromkeys(OPS, 0)
order = random.Random(1)
for n in range(rounds):
    for name in order.sample(sorted(OPS), len(OPS)):
        r = OPS[name]()
        t = ttnn.to_torch(r)
        r.deallocate()
        if name not in first:
            first[name] = t
        elif not torch.equal(t.view(torch.int16 if t.dtype == torch.bfloat16 else torch.int32), first[name].view(torch.int16 if t.dtype == torch.bfloat16 else torch.int32)):
            differ[name] += 1
    if progress:
        with open(progress, 'w') as p:
            p.write(f'haz_021 {out[-5:]} round {n}\n')
torch.save({'first': first, 'differ': differ, 'inputs': {'f': f, 'i': i}, 'cores': tiles}, f'{out}/result.pt')
ttnn.close_device(d)
