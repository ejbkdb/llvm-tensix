# Scheduler: eight registers must be enough

| | |
|---|---|
| File, place | `RISCVTensixScheduler.cpp`, eleventh, LLVM's place for a scheduler before register allocation. For functions with vector values. Not at `-O0` |
| Relies on | The live ranges after LLVM has joined copies |
| May not | Make wrong code by a wrong hint: the allocator checks each one. It reports no lack of registers itself. Without hints the allocator may still succeed, or gives the error |
| Leaves out | Moving an instruction to another block, a vector that changes its register for another reason than those below, and the registers that assembly takes when it looks for an order |
| **Open** | Programs are refused that GCC builds (ISS-003), see [below](#programs-that-are-refused-although-gcc-builds-them) |
| IDs | ADR-007, BLT-sfpreadlreg, BLT-sfpwritelreg, INS-SFPLUT, INS-SFPLUTFP32, INS-SFPCONFIG |
| Tests, in `vector/` | `pressure.ll`, `groups-full.ll`, `group-members.ll`, `group-orders.ll`, `too-many-values.ll`, `lookup-in-condition.ll`, `two-lookups.ll`, `fixed-operand-first.ll`, `fixed-operand-reused.ll`, `hidden-uses.ll` |
| Other tests | `skeleton/spill.ll`. `checks/B3/orders.py` tries [all orders of the members of groups](../../evidence/v3-20261228T151706Z-simulator-83fec01.json) |

## What it does

| Step | Detail |
|---|---|
| 1. Keeps vector code in the order of the program | That is the order in which the programmer counted registers |
| 2. In a block where that needs too many, **searches for an order in which every vector finds a register** | It follows the registers and not only their number, so it finds orders that a count misses. It stops after 10,000 steps, which is rare ([report](../../reports/B3.md), part 3) |
| 3. Gives every vector a register, for the whole function at once, as hints for LLVM's allocator | The allocator alone decides one by one and relies on memory if an early decision was bad |
| 4. Removes the move in front of an instruction with a fixed register | Only if the variable can have that register itself and nothing writes it between the move and the instruction ([FND-047](../findings.md)) |

If that is not enough, it changes the program, each step only while a block has no order or the function no assignment:

| Step | Why it helps |
|---|---|
| A copy is made as late as possible | Until the two values differ, one register is enough for both |
| The operand of a lookup gives up its register at the move and gets one again behind the lookup | The lookup's own registers are free for it |
| Every value that lives at a lookup gets a register of its own there | Two lookups, each with the other's operand alive, can want one register for two values |
| The members of a group are taken apart, except at the instruction that works on the group. There they change places all at once | They can then come from any registers and go to any. Values that go round in a circle need one free register |

**Raw code.** LLVM does not know which vector registers assembly, a pushed word, `sfpreadlreg` and `sfpwritelreg` use. Nothing that writes a vector moves across one (`KeepHiddenUses`). [Pin](pin.md) puts the values there. The price is registers.

## The check at its end

`ValueOrigins` compares, for each operand, which instructions its value comes from with what it was before the pass. If they differ the compiler stops with "Tensix scheduler: ... gets another value than before". That is a fault of this file.

**It does not look at the allocator behind it.** B3's check there finds 54 of 61 planted wrong programs.

## Programs that are refused although GCC builds them

This is a fault of the port and [open](../testing.md#known-issues). [Random programs](../what-works.md#random-programs) are refused, and no real kernel that we build. The causes that B3 found ([report](../../reports/B3.md), part 3):

| Cause | |
|---|---|
| Copies for a phi, a value that comes from two branches, stand in front of the branch and hold a register there | No kernel of V5 has a vector phi (LLVM be77587ab, counted) |
| No order exists, because a value would have to change its register in the middle of a block | |
| -1.0 takes a register where GCC reads `L11` ([FND-058](../findings.md)) | In a sum it needs none (MRG-027) |
| Where a function begins, the values come out of their fixed registers one after the other, and two can want the same one | |
