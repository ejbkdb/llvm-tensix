# ADR-016: LLVM's optimiser does not join or move vector operations

## Context

An intrinsic such as `sfpmul` only computes a value. LLVM would join two equal ones, move one into the block that uses it, or take it out of a loop. For most targets that is an improvement.

Here it changes results: a multiply and an add become one instruction, with one rounding instead of two, only in the same block and if the product has no other use (MRG-101, MRG-103). GCC does none of these moves (MRG-120).

## Decision

| Who | Rule |
|---|---|
| The IR optimiser | Leaves vector operations where the program has them. Intrinsics that compute a value count as reading and writing inaccessible memory |
| SimplifyCFG | Does not join two equal operations of the two sides of a branch. The intrinsics are also `IntrNoMerge` (added 2026-12-28, LLVM 0c3e40093, `skeleton/not-joined.ll`), because the memory effects did not stop it |
| Machine passes | Run after merging and may join them. They may not take a vector value out of a loop, because it cannot be spilled (ADR-007) |

## Alternatives

- Merge before the optimiser runs. Rejected: SFPI's functions and constants must be inlined first, and GCC merges late too.
- Accept other results than GCC's. Rejected: "the same bits as GCC" is how the port is checked, and a kernel's accuracy would depend on unrelated code.
- Switch off the passes that do this. Rejected: scalar code needs them.

## Evidence

One program with all three cases, GCC 7.94.0 at `-O2`, and LLVM before this change. They are LLVM tests in `not-joined.ll`:

| Case | GCC | LLVM then |
|---|---|---|
| Two equal products, each with a sum | Two `SFPMAD` | One shared product |
| A product before a branch, the sum behind it | `SFPMUL` before, `SFPADD` behind | The product behind the branch |
| A product and a sum in a loop | One `SFPMAD` in the loop | The product in front of the loop |

- Reported by B3 from the measured entries MRG-101, MRG-103 and MRG-120. Compared with GCC by the integrator, 2026-12-27.

## What would reverse it

A merge step that records its decision before the optimiser runs, or a kernel where the lost optimisation costs speed that matters.
