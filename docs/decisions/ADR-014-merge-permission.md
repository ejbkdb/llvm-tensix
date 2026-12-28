# ADR-014: Plain multiplies and adds are merged only with permission

## Context

Merging a multiply and an add changes the result on this chip (ADR-008).

| Code | What permits merging |
|---|---|
| SFPI, which uses builtins | GCC's fixed rules |
| Plain LLVM arithmetic | A flag, `contract`. Mojo sets it on every float add, subtract and multiply, unless it is given `-fp-mode contract=off` (FND-033) |

## Decision

Two plain operations may become one multiply-add only if both carry `contract`. The pinning pass must keep that information. Builtins from
SFPI follow GCC's rules in `spec/merging.md`, with or without the flag.

## Alternatives

- Merge everything, as for SFPI. Rejected: `contract=off` would be ignored, and there would be no way to get unmerged results.
- Never merge plain arithmetic. Rejected: slower than the user asked for, and Mojo merges on its other targets.

## Evidence

`reports/J1.md`: a probe pass counts two flags for one multiply-add, and none with `contract=off`. The merging is in [Combine](../compiler/combine.md) since then.

## What would reverse it

A comparison between Mojo and SFPI code that has to be equal bit for bit in the default mode.
