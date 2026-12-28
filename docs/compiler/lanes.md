# Lanes: which old values are needed

| | |
|---|---|
| File, place | `RISCVTensixLanes.cpp`, `RISCVTensixLanes.h`, fifth, after Conditions. Runs at every level |
| Why | For every assignment to a vector variable, clang writes down the old value, for the lanes that are off. Each needs a register |
| Relies on | Conditions: only plain steps of the mask are left, and the rules of the mask hold. A broken one here is an internal error |
| May not | Drop an old value because nobody seems to read it |
| Leaves out | Exactly that: old values that are defined but never read later cost a register |
| IDs | PAS-live; MSK-040 to MSK-048, MSK-066, MSK-068. The names of masks: MSK-001, MSK-002, MSK-060 to MSK-062; ADR-013, ADR-015 |
| Tests | Those of [Conditions](conditions.md). `vector/groups-in-condition.ll`, `mask/half-load.ll`, `mask/rows*.ll` for `ROW_MASK`. For pushed instructions `mask/pushed.ll`, `words.ll`, `saved.ll`, and `checks/B4/pushed.py` with random programs: [none wrong, many refused](../what-works.md#random-programs) ([ISS-003](../testing.md#known-issues)) |

## What it does

| Step | Why it is right |
|---|---|
| 1. Drops the old value if it is already undefined in every lane that is off | The meaning stays the same whoever reads it later, and one decision never depends on another |
| 2. Lets the instruction that made the new value keep the old lanes itself, instead of a separate assignment | It fills lanes that were undefined |
| 3. Swaps the two sources of `SFPXOR` and `SFPIADD` if that saves a move | MSK-046 |

Steps 1 and 2 compare masks by *name*. Each mask has one place that defines it, as in SSA form, and a comparison makes a mask that is a part of the one before.

Nothing asks which pop belongs to which push, so copied mask instructions do no harm (MSK-068).
**This is an argument, not a test.** The full one is at the top of the source file.

## Instructions that the program writes by hand

`ttinsn`, assembly and a store of a word to the instruction buffer can change the lanes. A table made from the instruction definitions says what each opcode does:

| The word | Behind it |
|---|---|
| Does not change the lanes, such as `INCRWC` | Nothing is different |
| Changes only the flags of the lanes, such as `SFPSETCC` | The current mask has a new name that is part of nothing known, so every older value stays. The saved masks keep their names, so behind the `v_endif` the old names hold |
| Changes the stack of masks or the configuration of the lanes, or its opcode is not known | Every mask has a new name |
| Can change the lanes, and is a volatile store to an unknown address | The same. That can only keep an old value that nobody needs |
| `SFPENCC 3, 10` | As the intrinsic, see below |

## Two special cases

| Case | What the pass knows |
|---|---|
| `SFPENCC 3, 10` sets the flags of all lanes | It turns on the lanes that `ROW_MASK` leaves on ([FND-057](../findings.md)). That set has the name `Full`. It is the mask at the start of a function (MSK-002), and gets a new name behind whatever may write the configuration |
| Modes 14 and 15 of `SFPLOAD`, and two modes of `SFPLOADI`, write one half of a register | They keep the other half in the lanes that are *on*. There the old value is an input like any other and stays, also with all lanes on |

**Nothing checks that a function is called, or returns, with `ROW_MASK` 0.** V5 has no program that sets it.
