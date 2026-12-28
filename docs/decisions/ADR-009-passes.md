# ADR-009: 23 of GCC's 27 Tensix passes matter for Blackhole

## Context

GCC does its Tensix work in 27 extra compiler passes. S2 found 24 that can do something for Blackhole, the load scheduler among them.

## Decision

| Skipped | Because |
|---|---|
| `rvtt_attrib`, `rvtt_fix_raw` | They are for Wormhole |
| `rvtt_fix_rocc` | It is for Quasar |
| `rvtt_hll`, the load scheduler | GCC runs it only with `-mtt-optimize-hll` |

What the other 23 do is ported as behaviour, not pass by pass. [`spec/interfaces.md`](../../spec/interfaces.md), section 11, says which part of LLVM or clang takes over each. Two (`iptr_anull`, `synth_renumber`) have no counterpart.

## Alternatives

- One LLVM pass for each of GCC's: not recorded as considered.
- Porting `rvtt_hll`: open. GCC leaves it off, and no measurement of it exists.

## Evidence

- The list, and the three passes that do nothing on Blackhole: [`spec/passes/overview.md`](../../spec/passes/overview.md), PAS-order. Measured.
- `rvtt_hll` is off by default: PAS-hll, with an example for both settings. Measured. Why GCC leaves it off is not recorded.

## What would reverse it

A Blackhole kernel whose GCC output changes when one of the first three is switched off, or a kernel that `-mtt-optimize-hll` makes faster on the card.
