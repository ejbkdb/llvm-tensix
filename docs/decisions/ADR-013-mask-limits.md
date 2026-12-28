# ADR-013: Broken lane mask limits are compile errors

## Context

The chip's mask stack has 8 entries. GCC does not check it (MSK-061). GCC also lets a condition contain a call that is not inlined,
although the callee turns all lanes on and vector registers are not saved (MSK-062). The results are wrong, without a message.

## Decision

LLVM reports an error, with function and line, when masks nest deeper than 8, or when a function that uses vector instructions is called
inside a condition without being inlined.

## Alternatives

- Follow GCC and say nothing. Rejected: silent wrong results.
- Save masks and registers around the call. Rejected for now: it needs free rows of `Dst`, see ADR-007.

## Evidence

`checks/S2/sim/overflow/` and `checks/S2/sim/call_in_if.cc`, on the simulator.

## What would reverse it

A real kernel that GCC compiles correctly and this rule refuses. V5 compiles all cached model kernels and would show it.
