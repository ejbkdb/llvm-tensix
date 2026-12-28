# Pin: vector arithmetic gets its link to the lane mask

| | |
|---|---|
| File, place | `RISCVTensixPin.cpp`, first in the optimiser, and again first in code generation. Runs at every level |
| Does | Replaces plain arithmetic on vectors, such as `a * b` from Mojo or from SFPI's operators, by intrinsics that read the lane mask. Without it another pass could move the arithmetic across a step of a condition |
| Relies on | Nothing before it |
| May not | Move an operation, or merge two |
| Errors, with the place in the program | What the hardware cannot do, such as a division. In the second run also a vector in memory |
| Leaves out | Comparisons of whole vectors and everything else on vectors of `i1`. Programs switch lanes off with the mask intrinsics |
| Raw code | A register that raw code shares with SFPI is held from the write to the last raw word that can use it (ISS-001, repaired in 4740899c5946) |
| IDs | ADR-004, ADR-007, ADR-014, ADR-016; MSK-001, MSK-002, MSK-022, MSK-032; MRG-103; PAS-dce, PAS-immvar_expand, PAS-immvar_expand_2, PAS-immload_shorten_2, PAS-immload_shorten_3, PAS-immload_combine_2; BLT-sfpreadlreg, BLT-sfpwritelreg; FND-035 |
| Tests, in `vector/` | `constant-registers.ll`, `constants-and-mask.ll`, `shared-constant.ll`, `memory.ll`, `equal-operations.ll`, `lookup-in-condition.ll`, `sum-of-constants.ll`, `hidden-uses.ll`, `same-phis.ll` |
| Tests, in `mask/` | `call-constant.ll`, `rows-call.ll` |

## What only the second run does

| Work | Detail |
|---|---|
| Gives constants a register | See the next table |
| Splits what does not fit an immediate | |
| Carries values to and from raw code | Assembly, a pushed word, a called function and the caller can use L0 to L7 without LLVM seeing it. See the last part |
| Joins values that are the same | Where two paths meet, LLVM can keep one value twice, in two types, and that takes two registers |
| Deletes values that nobody uses, also if they only use each other | The optimiser keeps them (ADR-016) |

With LLVM's new pass manager the second run does not do this, see [the overview](README.md#order).

## Where a constant is loaded

A load of a constant writes only the lanes that are on, so the place depends on the use:

| Constant | Loaded |
|---|---|
| 0, 1 and 0.8373 | Not at all, they are in constant registers |
| For an instruction that only computes, a table lookup included | In front of it, under the same mask |
| For every other use: old value, join, cast, select, instructions that mix lanes | At the nearest place before where all lanes are on |
| For all lanes, used behind a call | Behind the call, so it holds no register across it. This holds if all lanes were on before the function wrote any configuration |

## Values beside raw code

A register that the program names with `sfpreadlreg` or `sfpwritelreg` is a variable here. The rules are in [`spec/interfaces.md`](../../spec/interfaces.md), section 8.

- Its value is put into the register directly in front of the raw code and taken out directly behind it. In between it can wait in any register
- Raw code without an operation of the program on a vector in it is one *run*, over branches and loops too. What one word of a run uses is held at all of its words
