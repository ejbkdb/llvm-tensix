#!/usr/bin/env python3
"""One run of recursive_tbd k22-r16, with every frame's result kept. Started by run.py.

  job.py <recursive_tbd/tt folder> <output folder>

It runs the user's own driver, k22_run.py, unchanged, with the settings of run_tbd.sh. It only listens: each result slot the driver
reads is also kept, and after the driver's last pass the final filter state is read back from the card.
Writes top100.npy (frames x 2 x 100: values as raw words, then cells), state.npy, and the frame number to $PROGRESS.
"""
import os, sys, time
import numpy as np
tt, out = sys.argv[1:3]
sys.path.insert(0, tt)
import k12_run, k22_run
import torch, ttnn

FRAMES = int(os.environ['BV_K20_FRAMES'])
top = np.zeros((FRAMES, 2, 100), np.int64)
seen, last = 0, 0.0
progress = os.environ.get('PROGRESS')


def tell(text, force=False):
    global last
    if progress and (force or time.time() - last > 0.1):
        last = time.time()
        with open(progress, 'w') as f:
            f.write(f'v6 {text}\n')


read_slot, drive = k12_run.Z4.res_slot, k22_run.persistent_k22w


def res_slot(self, words):
    global seen
    vals, cells, tag, clk = read_slot(self, words)
    top[tag - 1] = vals.view(torch.int32).numpy(), cells.numpy()
    seen += 1
    tell(f'frame {tag}')
    return vals, cells, tag, clk


def persistent(z4, dev, hf, X, S, *rest):
    tell('frame 0', True)
    drive(z4, dev, hf, X, S, *rest)
    pair = S[z4.state_after(0, FRAMES)]
    state = np.stack([ttnn.to_torch(t).contiguous().view(torch.int16).numpy().reshape(-1) for t in pair])
    np.save(f'{out}/state.npy', state)
    tell('state read', True)


k12_run.Z4.res_slot = res_slot
k22_run.persistent_k22w = persistent
k22_run.main()
assert seen == FRAMES, f'{seen} results for {FRAMES} frames'
np.save(f'{out}/top100.npy', top)
print('end', flush=True)
