# Hazards: the waits that the chip does not make itself

| | |
|---|---|
| File, place | `RISCVTensixHazards.cpp`, fourteenth, when no Tensix instruction moves any more. Runs at every level |
| Does | Inserts a wait wherever the coprocessor would use a value before it is there: an `SFPNOP`, a `STALLWAIT`, or for long ones a loop of eight `SFPNOP` |
| Relies on | Nothing moving Tensix instructions after it, and every store that pushes an instruction being visible as such |
| May not | Wait between two hand-written instructions, or count RISC-V instructions as a wait |
| Leaves out | [Five silent places](#silent-places). Hazards without a late result are followed inside one function only |
| Switch, for tests only | `-mllvm -riscv-tt-insert-waits=0` |
| IDs | ADR-015, PAS-replay_8 and the rows below |
| Tests | `hazards/`, 26 files. `checks/B6/rows.py` tries [a case for each row](../../evidence/b6.rows-20261228T151705Z-none-83fec01.json) and fails for a row without one. [Random programs and the card](../what-works.md#shown-without-a-comparison) |

## Who gets a wait

[ADR-015](../decisions/ADR-015-waits-in-hand-written-code.md) has the reasons.

| First and second instruction | Wait |
|---|---|
| The compiler chose at least one | Inserted |
| Both written by hand: `ttinsn`, `ttreplay`, assembly, a store to the instruction buffer | None, it is the programmer's |
| Inside a hand-written recording | Goes outside. If it cannot, a message names both: an error if they surely need it, else a warning |
| A recording that goes on in a called function | Followed through calls and returns. An error if a wait of the compiler's stands in it, because the recording would end too early ([FND-063](../findings.md)) |
| A vector instruction that the compiler chose stands in a recording | A warning: the author cannot know their number |

## Which rows

The compiler can only choose vector instructions and `INCRWC`, so these rows of [`spec/hazards.md`](../../spec/hazards.md) remain:

| Rows | About |
|---|---|
| HAZ-001 to HAZ-017 | A result that lands a cycle late |
| HAZ-020 to HAZ-023 | `SFPCONFIG`, and the next vector instruction |
| HAZ-022, HAZ-025, HAZ-027 to HAZ-029 | Instructions that `SFPLOADMACRO` has scheduled |
| HAZ-030 | Seeding the random numbers |
| HAZ-041, HAZ-042, HAZ-045, HAZ-047 to HAZ-049 | `Dst`, shared with other units. HAZ-049 is a store right behind an `SFPSWAP` or a two-cycle `SFPSHFT2`, measured on the card ([FND-054](../findings.md)) |
| HAZ-059 | A semaphore that says that vector code has finished |
| HAZ-080 to HAZ-082, HAZ-086, HAZ-100 | Configuration, and an access to `Dst` |
| HAZ-088 | Up to three instructions behind a `SETC16` that selects a configuration state are pushed in the same cycle and use the wrong state. Another `SETC16` is not concerned |

## What counts as a wait

| For | Counts | Does not count |
|---|---|---|
| A late result | An instruction of the vector unit, or a `STALLWAIT` for that unit | `NOP`, `INCRWC` (`dst_reg++`), `SETRWC`. If the hardware holds the writer back they pass it ([FND-051](../findings.md), FND-053) |
| HAZ-030, HAZ-047 to HAZ-049, HAZ-080, HAZ-081, where the documents ask for cycles or any instructions | All instructions of the coprocessor | |
| Any of them | | A word that nobody can read |

## How it follows a program

It follows every path through a function and keeps, for each point, what may still be under way.

| Place | What it assumes |
|---|---|
| Start of a function, behind a call | The last instruction is unknown, so a chosen reader has the wait in front of it |
| Control leaves the function | An open late result of an instruction that the compiler chose gets its wait |
| A hand-pushed instruction | Its word is read from the scalar code, over blocks, loops and stack slots. If paths bring different words, each is followed |
| A recording that is not executed at once | Judged where it stands, and once more as if code that the pass cannot read played it |
| **A word that nobody can read:** an unknown opcode, a MOP, a replay of what another function recorded, assembly, a volatile store to an unknown address | It may start with a reader and end with a late writer of every register. It ends no wait and counts as no instruction |

If an `SFPLOAD` or `SFPSTORE` of the compiler follows a word that nobody can read with no `STALLWAIT` between, there is a warning, but not for a MOP, assembly and unknown addresses.

## A wait can do harm

All three threads share the vector unit, and the delays of `SFPLOADMACRO` can count an `SFPNOP`. On the card one made `ttnn.where` wrong ([FND-043](../findings.md)).
So an `SFPNOP` stands only next to an instruction that the compiler chose, and a function without one is not touched.

## Silent places

Behind or inside a word that cannot be read, five things get neither a wait nor a message. The [user guide](../user-guide.md#what-the-compiler-does-not-see) says what to do, and the comment at the top of the source file names them:

| In that code | Rows |
|---|---|
| A MOP that unpacks to `Dst` or writes the configuration directly in front of an access to `Dst`. The [checker](../architecture.md#built-the-checks) finds this one | HAZ-041, HAZ-042, HAZ-047, HAZ-100 |
| A semaphore that is released while vector code still runs | HAZ-059 |
| An `SFPLOADMACRO` whose schedule still runs | HAZ-025 |
| A new random seed | HAZ-030 |
| A `SETC16` at the end of assembly that selects a configuration state | HAZ-088 |

The semaphore, the `SFPLOADMACRO` and the seed get no message because most programs with such a second half would get it.
