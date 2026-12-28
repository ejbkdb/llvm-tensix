# ADR-015: Who adds the wait next to hand-written instructions

## Context

Some vector instructions need a wait after a multiplication or addition. GCC adds none if either instruction is hand-written (`ttinsn` or `asm`), at the
edge of a hand-written `REPLAY`, or across a call (PAS-rtl_schedule_4). There the result can be wrong with nobody told.

Hand-written code depends on its exact length and timing: a `REPLAY` recording names how many instructions follow, and programmers place their own waits.

## Decision

| | Place | What LLVM does |
|---|---|---|
| 1 | It chose at least one of the two instructions | Adds the wait |
| 2 | Both are hand-written | Nothing. It never moves or removes a wait that the programmer wrote |
| 3 | Inside a hand-written `REPLAY` recording, also between two instructions that LLVM chose | Adds nothing, because the length would be wrong. If a wait is needed there, a compile error names both instructions |
| 3 | Across the edge of such a recording | The wait goes outside. If that is not possible, the same error |
| 3 | It cannot know whether the pair needs the wait, for example whether an `UNPACR` writes to `Dst` | A warning that says what is not known and what to write. An error would refuse right programs |
| 4 | Across a call or a return | Assumes the worst: an open late result of an instruction that LLVM chose gets its wait there, unless LLVM can see that the next vector instruction does not need it |
| 5 | Which pairs | The rows of `spec/hazards.md`, not GCC's list, which has gaps (FND-038) |
| 6 | A store to `__instrn_buffer` | Is a hand-written instruction too. All 385 `TT_` macros of tt-metal push that way, with a plain `volatile` store, in the kernel library for vector instructions in about 80 places |

- LLVM takes the instruction from the constant part of the stored word if it can see it, and assumes the worst if not.
- If it cannot tell whether a `volatile` store goes to the buffer, it assumes whichever is worse: the store may need a wait before it, and does not count as one.

**A wait is not free of effect** (added 2026-12-27, FND-043). `SFPNOP` counts in a running `SFPLOADMACRO` schedule, also of another thread:

- LLVM puts one only next to an instruction that it chose, so a function without a chosen vector instruction gets none.
- A hand-written late result at a call or return gets none either. A chosen reader on the other side has the wait in front of it.
- Where the pass cannot know, and a wait would fall into a hand-written schedule, there is a warning.

## Alternatives

- Do as GCC does. Rejected: it copies silent faults (ADR-012).
- Add waits in hand-written code too. Rejected: it breaks `REPLAY` lengths and timing that the programmer chose. S1's checker reports such pairs.

## Evidence

| Claim | Shown by |
|---|---|
| What GCC does | `checks/S2/waits.py` |
| The rows are real | On the card for HAZ-007 to 009 (FND-038) and [those since tried](../hardware.md#waits). For the others only the documents say so |
| LLVM's pass puts in what is needed | On the card (HW, 2026-12-27, `checks/hw/own_waits`): 17 programs and 1,000 random chains right with the waits. Without them exactly those are wrong in which S1's checker finds a missing wait, 12 of 17 and 297 of 300 |
| Cost | [B6's report](../../reports/B6.md): in V5 2,715 `SFPNOP`s in 218 of 10,971 programs |

LLVM reads registers over blocks, because otherwise a constant that it moves out of a loop hides an instruction from the pass (point 6).

## What would reverse it

A kernel that is measurably slower because of a wait at a call, or a card test which shows that a row needs no wait.
