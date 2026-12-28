# ADR-006: Masked instructions are never recomputed at a later point

## Context

When registers run short, LLVM may repeat a cheap instruction later instead of keeping its result. Under a different mask the repeated
instruction would write different lanes.

## Decision

No instruction that depends on the mask may be recomputed.

## Alternatives

Not recorded. Allowing it where the mask is provably the same would be possible.

## Evidence

Reasoned from [ADR-003](ADR-003-mask-register.md). Nothing was measured.

## What would reverse it

Programs that GCC accepts run out of vector registers under LLVM for this reason, and a safe exception can be shown.
