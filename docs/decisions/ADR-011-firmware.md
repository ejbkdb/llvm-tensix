# ADR-011: tt-metal's firmware stays built by GCC

## Context

In tt-metal, a small firmware program on each processor starts the kernels. Kernels are built when a program runs, the firmware before.

## Decision

LLVM builds the five kernel programs of each core. tt-metal's firmware stays as GCC built it. `tt-lab` has no such split, so all of its chip
code is built by LLVM.

## Alternatives

Building the firmware with LLVM as well. Not discussed in the plan. Rejected for the reason below.

## Evidence

**Why the firmware is left out** (the integrator, 2026-12-27), reasoned and not measured:

- tt-metal ships its firmware ready built and builds only kernels at run time. The aim of the project is to build kernels.
- Leaving the firmware alone keeps one side of every comparison unchanged.

**That it works.** LLVM's kernels run next to GCC's firmware:

| Where | What |
|---|---|
| Card | `recursive_tbd` with every kernel from LLVM, and 19 of 19 tt-metal operations ([the records](../what-works.md#shown-without-a-comparison)) |
| Simulator | [19 of 19 operations](../../evidence/v4b-20261228T023253Z-simulator-6ea24df.json) |
| Types, layout and calls | `checks/B2/abi.py`, 4,000 layouts and 4,000 functions, none differs, by [B2's report](../../reports/B2.md), no record |

**That the split is kept.** `checks/cc/setup` sends firmware to GCC, and `checks/lib/binaries.py` reads the compiler's name from each kernel. tt-metal's own dispatch programs are kernels and not firmware.

## What would reverse it

GCC-built firmware and LLVM-built kernels that disagree about calling convention or memory layout in a way the kernels cannot match.
