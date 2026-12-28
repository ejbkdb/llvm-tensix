# ADR-012: Where GCC's output contradicts the program, LLVM follows the program

## Context

GCC is the reference for this port. For some programs the code made by SFPI 7.94.0 gives another result than the source says, without a message, and some ordinary programs stop the compiler (FND-020).

We have not reported any of it, and do not know whether it is known or intended.

## Decision

Where the meaning of a program is clear and GCC's output differs from it, LLVM does what the program means.

| Case | Counts as |
|---|---|
| Listed in `spec/`, with a small program that shows it | A listed difference. The expected result comes from the spec and not from GCC |
| No such program | Not listed |
| Not listed | A fault of LLVM until proven otherwise |

This is not a licence to round differently: the merge rules of ADR-008 are GCC's normal behaviour, and LLVM follows them.

## Alternatives

- Copy the differences, so that every comparison is exact. Rejected: users would get known wrong results from a new compiler.
- Leave each case to the package that meets it. Rejected: a real LLVM fault could be excused as a difference of GCC.

## Evidence

- `docs/repro/gcc-faults/`: the integrator's own program for MSK-034 gives 8 of 1,024 lanes wrong on the simulator, for seed 1. The same
  logic with nested `v_if` is right.
- `checks/S2/sim/` holds the programs for the other listed differences. Eight of the cases, MSK-034 among them, give
  the same wrong lanes on the card ([recorded](../../evidence/gcc_faults-20261227T212803Z-card-1ec7512.json), FND-020).

The folder `docs/repro/gcc-faults/` and the check name `gcc_faults` keep their names, because records of evidence use them.

## What would reverse it

A sign-off model that needs a faulty result to work. A search for the MSK-034 and MSK-063 forms found none in ttnn's kernels, but it
looked only at conditions written on one line. The user decides if such a case appears.
