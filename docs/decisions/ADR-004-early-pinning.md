# ADR-004: Plain vector arithmetic is pinned early

## Context

Code such as Mojo's `a * b + c` on 32-lane vectors is ordinary arithmetic to LLVM, with no link to the lane mask. LLVM may move it across
a mask change before the backend sees it.

## Decision

A pass at the start of the pipeline turns such arithmetic into Tensix operations that read the mask register of
[ADR-003](ADR-003-mask-register.md).

## Alternatives

Not recorded.

## Evidence

- Reasoned from ADR-003. No example of LLVM making the wrong move is recorded.
- [The pass](../compiler/pin.md) exists and runs in clang.
- For Mojo: J1 reports that a target can add a pass at the start of Mojo's pipeline without changing Mojo, also at `-O0`. Its probe there sees the plain multiply and add (`reports/J1.md`). The integrator has not finished repeating it.

## What would reverse it

- Mojo runs optimisations that move vector code before any point a target can reach.
- Optimisations lost by pinning early make code clearly worse than GCC's.
