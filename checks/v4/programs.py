#!/usr/bin/env python3
"""The fixed tt-metal programs of V4 part (b). Each runs reader, writer and compute kernels through tt-metal's own build and
loader. Started by metal.py. Writes the raw bytes of every result to <out>/<name>, and prints one line per finished program."""
import os, sys, time
import torch, ttnn

F16, F32, B8 = ttnn.bfloat16, ttnn.float32, ttnn.bfloat8_b
TILE, ROW = ttnn.TILE_LAYOUT, ttnn.ROW_MAJOR_LAYOUT


def rand(*shape, lo=-4.0, hi=4.0):
    return torch.rand(shape, dtype=torch.float32) * (hi - lo) + lo


def whole(*shape):
    return torch.randint(-1000, 1000, shape, dtype=torch.int32)


def programs(d):
    def t(x, dtype=F16, layout=TILE):
        return ttnn.from_torch(x, dtype=dtype, layout=layout, device=d)
    s = (1, 1, 64, 96)
    return {
        'add': lambda: ttnn.add(t(rand(*s)), t(rand(*s))),
        'mul_f32': lambda: ttnn.multiply(t(rand(*s), F32), t(rand(*s), F32)),
        'add_int': lambda: ttnn.add(t(whole(*s), ttnn.int32), t(whole(*s), ttnn.int32)),
        'add_bcast': lambda: ttnn.add(t(rand(*s)), t(rand(1, 1, 1, 96))),
        'exp': lambda: ttnn.exp(t(rand(*s))),
        'relu': lambda: ttnn.relu(t(rand(*s))),
        'sigmoid_f32': lambda: ttnn.sigmoid(t(rand(*s), F32)),
        'where': lambda: ttnn.where(t((rand(*s) > 0).float()), t(rand(*s)), t(rand(*s))),
        'typecast': lambda: ttnn.typecast(t(whole(*s), ttnn.int32), F32),
        'matmul': lambda: ttnn.matmul(t(rand(1, 1, 64, 96)), t(rand(1, 1, 96, 64))),
        'matmul_bfp8': lambda: ttnn.matmul(t(rand(1, 1, 64, 64), B8), t(rand(1, 1, 64, 64), B8), dtype=F16),
        'softmax': lambda: ttnn.softmax(t(rand(*s)), dim=-1),
        'sum': lambda: ttnn.sum(t(rand(*s)), dim=-1),
        'max': lambda: ttnn.max(t(rand(*s)), dim=-2),
        'transpose': lambda: ttnn.transpose(t(rand(*s)), -2, -1),
        'tilize': lambda: ttnn.to_layout(t(rand(*s), layout=ROW), TILE),
        'untilize': lambda: ttnn.to_layout(t(rand(*s)), ROW),
        'concat': lambda: ttnn.concat([t(rand(*s)), t(rand(*s))], dim=-1),
        'layer_norm': lambda: ttnn.layer_norm(t(rand(*s))),
    }


if __name__ == '__main__':
    out, only = sys.argv[1], sys.argv[2].split(',') if len(sys.argv) > 2 else None
    progress = os.environ.get('PROGRESS')
    d = ttnn.open_device(device_id=0)
    for i, (name, f) in enumerate(programs(d).items()):
        if only and name not in only:
            continue
        torch.manual_seed(1000 + i)
        t0 = time.time()
        print(f'run {name}', flush=True)
        r = ttnn.to_torch(f()).contiguous()
        r = r.view(torch.int16) if r.dtype == torch.bfloat16 else r
        with open(f'{out}/{name}', 'wb') as g:
            g.write(f'{tuple(r.shape)} {r.dtype}\n'.encode() + r.numpy().tobytes())
        print(f'done {name} {time.time() - t0:.1f} s', flush=True)
        if progress:
            with open(progress, 'w') as g:
                g.write(f'v4b {i + 1} {name}\n')
    ttnn.close_device(d)
    print('end', flush=True)
