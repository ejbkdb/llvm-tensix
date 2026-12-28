# ADR-010: Which GCC judges what

## Context

Tenstorrent's compiler package is called SFPI. Different programs here were built with different versions. Judging one version's kernels by
another would report differences that are not LLVM's.

## Decision

| Judged | Reference |
|---|---|
| `recursive_tbd`, and everything not named below | SFPI 7.94.0, GCC 15.1.0, source revision 386042cb60bc |
| Inkling 2 Mini, and the Lottolabs Qwen (compile coverage only) | SFPI 7.67.0 |
| `tt-lab`, the engine of the sign-off Qwen | SFPI 7.76.0 |

## Alternatives

One version for everything. Not discussed in the plan. The rebuild result below is a reason against it.

## Evidence

- The versions are fixed in [`pins.env`](../../pins.env). `container/setup.sh` checks the image ID, the source revision and the hash of
  `tt-lab`'s compiler.
- Measured by H0, not repeated by the integrator, and with no evidence file yet: with SFPI 7.67.0 all 11,009 cached programs of the two
  models rebuild bit for bit, which shows it is the compiler that made them (commit `333a077`, FND-018).
- `recursive_tbd` runs on the card with GCC on both sides: [the baseline](../../evidence/v6-20261227T211859Z-card-66cbd66.json). The record does not name the compiler.

## What would reverse it

A workload moving to a newer SFPI. Its reference then moves too, and the affected baselines are made again.
