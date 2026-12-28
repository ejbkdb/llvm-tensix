#!/usr/bin/env python3
"""Runs compute.cpp with tt-metal's own reader and writer, and compares the result with numpy.

  TT_METAL_RUNTIME_ROOT=<root> TT_METAL_HOME=<root> TT_METAL_CACHE=<empty folder> python3 run.py

<root> is a copy of the ttnn folder in which runtime/sfpi is the toolchain made by checks/cc/setup: see docs/user-guide.md.
What it proves: this one kernel is built, loaded and run by tt-metal, and gives the numbers its source says. Nothing about other kernels.
"""
import os
import numpy as np, torch, ttnn

HERE = os.path.dirname(os.path.abspath(__file__))
THEIRS = 'ttnn/cpp/ttnn/operations/eltwise/unary/device/kernels/dataflow'      # below TT_METAL_HOME
TILES = 4

device = ttnn.open_device(device_id=0)
# Quarters from -8 to 7.75: every result is exact in bfloat16, so the comparison needs no tolerance.
x = (torch.randint(-32, 32, (1, 1, 32, 32 * TILES), generator=torch.Generator().manual_seed(1)) / 4).to(torch.bfloat16)
tin = ttnn.from_torch(x, dtype=ttnn.bfloat16, layout=ttnn.TILE_LAYOUT, device=device)
tout = ttnn.allocate_tensor_on_device(tin.shape, ttnn.bfloat16, ttnn.TILE_LAYOUT, device)

core = ttnn.CoreCoord(0, 0)
cores = ttnn.CoreRangeSet([ttnn.CoreRange(core, core)])
PAGE = 2 * 32 * 32


def buffer(i):
    return ttnn.CBDescriptor(total_size=2 * PAGE, core_ranges=cores,
                             format_descriptors=[ttnn.CBFormatDescriptor(buffer_index=i, data_format=ttnn.bfloat16, page_size=PAGE)])


def kernel(source, constants, config, arguments=()):
    args = ttnn.RuntimeArgs()
    args[0][0] = list(arguments)
    return ttnn.KernelDescriptor(kernel_source=source, core_ranges=cores, compile_time_args=constants, runtime_args=args, config=config)


program = ttnn.ProgramDescriptor(cbs=[buffer(0), buffer(16)], kernels=[
    kernel(f'{THEIRS}/reader_unary_interleaved_start_id.cpp', ttnn.TensorAccessorArgs(tin).get_compile_time_args(),
           ttnn.ReaderConfigDescriptor(), [tin.buffer_address(), TILES, 0]),
    kernel(f'{THEIRS}/writer_unary_interleaved_start_id.cpp', [16, *ttnn.TensorAccessorArgs(tout).get_compile_time_args()],
           ttnn.WriterConfigDescriptor(), [tout.buffer_address(), TILES, 0]),
    kernel(f'{HERE}/compute.cpp', [TILES], ttnn.ComputeConfigDescriptor())])
y = ttnn.to_torch(ttnn.generic_op([tin, tout], program)).float().numpy()

x = x.float().numpy()
want = np.where(x >= 0, 2 * x + 0.5, 1).astype(np.float32)
wrong = int((y != want).sum())
print(f'{wrong} of {want.size} values differ')
ttnn.close_device(device)
raise SystemExit(wrong != 0)
