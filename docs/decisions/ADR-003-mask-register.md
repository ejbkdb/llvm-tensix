# ADR-003: The lane mask is a real register in the compiler

## Context

The vector unit works on 32 lanes. Each lane has an enable bit, and most vector instructions write only the enabled lanes. Compares change the
bits, and `v_if` in kernel code becomes such compares.

LLVM moves instructions freely unless it sees a reason not to. A write moved
across a mask change would reach the wrong lanes.

## Decision

The mask is a register in LLVM's description of the chip. Every masked instruction reads it, and every step of a `v_if` writes it.

## Alternatives

Not recorded.

## Evidence

- Documented: `VectorUnit.md:189-240` in the instruction documents defines the enable bits, the stack that saves them, and which instructions
  change them.
- The rules GCC follows are written in [`spec/masks.md`](../../spec/masks.md), and [S2's check](../../evidence/s2-20261227T212542Z-simulator-2f6cf6c.json) repeats their examples.
- In use: random programs with conditions show [no wrong lane on the simulator](../../evidence/masks.model-20261228T151100Z-simulator-83fec01.json).
- Not tested: that this keeps LLVM from every wrong move, and what it costs in speed.

## What would reverse it

The ordering it forces makes code much slower than GCC's and cannot be relaxed.
