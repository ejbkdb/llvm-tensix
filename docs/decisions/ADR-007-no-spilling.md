# ADR-007: Vector registers never spill

## Context

There are 8 general vector registers. When a program needs more values at once, a compiler normally saves some to memory.

## Decision

LLVM does not save vector registers. It reports an error that names the function.

## Alternatives

Saving registers to the stack in `Dst` that Blackhole offers through the mode `MOD0_FMT_INT32_ALL` of `SFPSTORE` and `SFPLOAD`. Rejected:

- `Dst` holds the kernel's own tiles. The compiler cannot know which rows are free, and would silently overwrite data.
- If `Dst` holds 16-bit data, each saved register overwrites two groups of rows, at twice the row number, which makes a wrong guess more likely.

## Evidence

- The chip can do it, as [the card shows](../../evidence/v3-20261227T215126Z-card-02f7253.json) (FND-017). So the decision rests only on who owns `Dst`.
- GCC 7.94.0 refuses a program with 9 live vectors: "too few lregs to hold live values". `docs/repro/traps.py` shows it, and the
  integrator repeated it. Refusing therefore matches GCC.

## What would reverse it

A real kernel that GCC accepts and LLVM cannot fit in 8 registers, together with a way to reserve rows of `Dst`.
