# ADR-002: Behaviour is ported, not GCC's text

## Context

GCC is under the GPL. LLVM is under the Apache licence with LLVM exceptions, and the result is meant to go upstream and into Mojo.

## Decision

| Who | Works from |
|---|---|
| One agent, S2 | GCC's source. S2 writes down what it does, in its own words and with its own examples |
| The agents that write LLVM code | Those specs, Tenstorrent's Apache-licensed instruction documents, and the behaviour of the GCC binary. Their containers do not hold GCC's source |

## Alternatives

Translating GCC's passes into LLVM. Rejected because translated GPL code could not go upstream or ship under Mojo's licence.

## Evidence

- `dev.sh` mounts GCC's source for S2 alone. While a check runs, it also mounts GCC's tests, read-only, for check V2.
- The licence reasoning is the plan's. No legal advice is recorded, and neither licence text is cited.
- `checks/K1/gcctext.py` compares every file of ours and all LLVM changes with 234 files of GCC: no 12 words in a row are shared, assembly listings aside.
- With 8 words, what is shared is short pieces of assembly and of vector code, and two error messages. **It cannot find a translation.**

## What would reverse it

Tenstorrent offering its GCC code, or a private LLVM backend, under a licence LLVM accepts.
