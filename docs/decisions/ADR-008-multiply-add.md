# ADR-008: Merging a multiply and an add is correctness work

## Context

The chip can multiply and add in one instruction, `SFPMAD`. GCC replaces a multiply followed by an add with it when its rules allow. The
project's goal is the same results as GCC, bit for bit.

## Decision

LLVM's rules for merging must equal GCC's exactly. Merging where GCC does not, or the reverse, is a wrong result.

LLVM has all Blackhole rules of `spec/merging.md`, in GCC's order ([its page](../compiler/combine.md)). In 50,000 random programs against GCC at `-O2` none merged differently ([C1's report](../../reports/C1.md), third round, LLVM 5db49ed92, on the simulator, a trial without a record).

## Alternatives

Treating merging as an optimisation to add later. This was the first plan. It changed when it became clear that results differ (see the
[log](../log.md)).

## Evidence

- Documented: `SFPMAD.md:73` says the product is kept in more than 32-bit precision and rounded once, so the result can differ from a
  separate multiply and add, which round twice.
- GCC 7.94.0 does merge at `-O2`, and one switch that should stop it does not (FND-003).
- Measured on the simulator ([S2's check](../../evidence/s2-20261227T212542Z-simulator-2f6cf6c.json)): programs built with and without GCC's merging pass give
  different bits. The merged multiply-add (MRG-017) is one of seven active rules that change bits. See the table at the top of
  [`spec/merging.md`](../../spec/merging.md).
- Not recorded: the same on the card.

## What would reverse it

Nothing, while "same results as GCC" is the goal.
