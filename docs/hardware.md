# The hardware, as a compiler sees it

What someone generating code for a Blackhole Tensix core needs to know. This page explains, the complete lists in [`spec/`](../spec/) decide.

| About the facts here | |
|---|---|
| Source | Tenstorrent's [instruction documents](https://github.com/tenstorrent/tt-isa-documentation), revision `4ddee45f821523564a8736b3c59836c3d7c7e7c9`, folder `TensixTile`. Page and line numbers refer to it |
| "On the card" | Measured on one p150a, on 27 and 28 December 2026, with GCC-built programs unless a line says otherwise |
| Chip | Blackhole only. The documents cover several chips on one page |

## One core

| Part | What it does | Source |
|---|---|---|
| L1 | 1,536 KiB of memory for programs and data, not a cache | `README.md`, `L1.md:5` |
| 5 RISC-V processors | Run the kernel's programs. Usually two move data and three drive the coprocessor | `README.md` |
| Coprocessor | Runs instructions from three threads at once | `TensixCoprocessor/README.md:3` |
| Matrix unit, vector unit, scalar unit, unpackers, packer | The coprocessor's parts | `README.md` |

| A load from | Takes |
|---|---|
| L1 | At least 8 cycles, or 2 if a small cache of 64 bytes holds the word |
| A processor's own memory | 2 cycles |

[PAS-cpu_2](../spec/passes/overview.md) names the page for each kind of address.

**Pushed instructions.** The coprocessor does not fetch. The RISC-V processors push one 32-bit word at a time (`TensixCoprocessor/README.md:3`). `.ttinsn` in assembly is a store of such a word that takes one 32-bit slot in the program, where the word is rotated left by two bits (`BabyRISCV/PushTensixInstruction.md:46-48`).

## The vector unit

| | | Source |
|---|---|---|
| Lanes | 32 of 32 bits | `TensixCoprocessor/LReg.md:10` |
| L0 to L7 | General registers | the same |
| L11 to L14 | A program can change them with `SFPCONFIG`. L11 is -1.0 after a reset and not for ever, so a compiler may not take it for a constant | FND-058 |
| Other registers | Constants | |
| Loads and stores | From and to `Dst`, a register file shared with the matrix unit, not L1 | `TensixCoprocessor/SFPLOAD.md:3` |
| Instructions | 137 of all units, with fields, registers and effects. For 10 the documents do not describe Blackhole | [`spec/instructions.yaml`](../spec/instructions.yaml) |

**Saving registers.** A mode of load and store keeps a stack in `Dst`. Neither GCC nor LLVM uses it when registers run out, because `Dst` holds the kernel's own data ([ADR-007](decisions/ADR-007-no-spilling.md)). [On the card](../evidence/v3-20261227T215126Z-card-02f7253.json) (FND-017):

- All 32 lanes come back whatever the mask, last in, first out, three levels deep
- If `Dst` holds 16-bit data, a save at row 64 overwrites the 16-bit rows 128 and 136

### Lane mask

| | | Source |
|---|---|---|
| Enable bit | One for each lane. Most vector instructions leave the lanes that are off unchanged. Compares switch lanes off | `TensixCoprocessor/VectorUnit.md:200-240` |
| Stack | 8 entries, saves the bits for nested conditions. Pushing onto a full one is not allowed, and nothing stops a program that does | the same, FND-015 |
| `ROW_MASK` | A field of the configuration that can hold rows of lanes off whatever the bits say | FND-057 |
| `SFPMOV` in mode 2 | Copies all lanes, whatever the mask. A compiler needs it for its own copies | `TensixCoprocessor/SFPMOV.md:32-39`, `:68` |

How `v_if` uses them is in [`spec/masks.md`](../spec/masks.md).

### Arithmetic

| | Source |
|---|---|
| `SFPMAD` rounds once. A multiply followed by an add rounds twice and can give other bits | `TensixCoprocessor/SFPMAD.md:73`, FND-004 |
| Results too small for a normal number become zero with their sign kept | `TensixCoprocessor/SFPMAD.md:75` |
| Seven of GCC's merge rules change result bits, on the simulator | [S2's check](../evidence/s2-20261227T212542Z-simulator-2f6cf6c.json), [`spec/merging.md`](../spec/merging.md) |

### Waits

`SFPMAD` and similar instructions deliver their result one cycle late.

| The next instruction | What happens |
|---|---|
| Reads the result in a way listed in `TensixCoprocessor/VectorUnit.md:164-180` | The hardware holds it back |
| Reads it in another way | It gets an unpredictable value. The compiler must put an instruction of the vector unit in between |
| Is a `NOP`, `INCRWC` or `SETRWC`, and the first one was itself held back | **It does not wait.** The reader behind it was wrong in every pair tried [on the card](../evidence/hazards_nop-20261228T042839Z-card-aa68850.json) (FND-051) |

`dst_reg++` in SFPI is such an `INCRWC`. In plain SFPI code built by GCC 7.94.0 it made [32 of 32 lanes wrong](../evidence/gcc_increment-20261228T051957Z-card-cab9b81.json) from the second pass through the code on. The first pass was right, so a test that runs the code once can pass (FND-053).

Other units have the same problem. [`spec/hazards.md`](../spec/hazards.md) lists 67 cases, each with the two instructions, the condition and the wait. Examples:

| First | Second | Needed between them, by the documents | Without it, on the card | Row |
|---|---|---|---|---|
| `SFPMAD` and similar | A read the hardware does not see | One instruction | Wrong for the ten rows [tried with LLVM-built programs](../evidence/own_waits-20261228T014603Z-card-b23b8fb.json), HAZ-001, HAZ-002 and HAZ-004 to HAZ-011 | HAZ-001 to HAZ-016 |
| `SFPCONFIG` that changes the settings of `SFPLOADMACRO` | `SFPLOADMACRO` | `SFPNOP` | Wrong every time. One `NOP` or `SETC16` between is enough only if the `SFPCONFIG` starts at once: [held back, it is wrong every time](../evidence/hazards_setting-20261228T152942Z-card-797f264.json) | HAZ-021 |
| Seeding of the random generator | An instruction that uses it | 800 cycles | Wrong every time up to 700 cycles, not seen from 750 on | HAZ-030 |
| `RDCFG` | An instruction that reads the register it writes | `STALLWAIT` for the configuration unit | Before `WRCFG`: wrong every time with nothing between, not seen with 1 or 3 `NOP`s. Before `ADDDMAREG`: not seen | HAZ-083 |
| `UNPACR` to `Dst` | `SFPLOAD` of its last rows | See the row | The old rows every time with 0 to 12 `NOP`s, half with 20, not seen with 40 | HAZ-041 |
| `MULDMAREG` | `WRCFG` that reads the register it writes | `STALLWAIT` for the scalar unit. `NOP`s are not reliable | Wrong every time with 0 or 1 `NOP`, not seen with 2 or 3 | HAZ-084 |
| `SETDMAREG` | the same | the same | Not seen | HAZ-084 |
| `MULDMAREG` | `RDCFG` into the same register | the same | Wrong every time if another multiplication runs, otherwise not seen | HAZ-085 |
| `SETDMAREG` | the same | the same | Not seen | HAZ-085 |

Where the table links no run, it is 40,000 tries for each case, 400 for HAZ-030, with one thread at work ([one run](../evidence/hazards-20261227T215253Z-card-8f8fb9e.json)). [The report](../reports/hw/baseline.md#hazard-rows) has all rows with the number of tries. With the wait no case in it went wrong.

| Remember | Why |
|---|---|
| **"Not seen" is not "safe".** A compiler should insert every wait in the list | It covers the timings that were tried. Other threads, or other work in the units, may bring the failure out, as they did for HAZ-085 |
| **A wait can also do harm** | The three threads share one vector unit, and `SFPLOADMACRO` can count its delays in instructions of *any* of them (`TensixCoprocessor/SFPLOADMACRO.md:157`). One `SFPNOP` in the unpack program made `ttnn.where` wrong in [19 of 20 runs](../evidence/hazards_foreign-20261228T023307Z-card-86b368c.json) (FND-043) |
| Some of Tenstorrent's own kernels lack a wait that a row asks for | We have seen no wrong result from them (FND-019). For HAZ-083 and HAZ-084 their pairs were [tried as the kernels have them](../reports/hw/baseline.md#the-pairs-of-haz-083-and-haz-084-as-the-kernels-have-them) |
| For one row the documents disagree | FND-022 |

## What the simulator leaves out

| Gap | Known from | Consequence |
|---|---|---|
| A missing vector wait does not change the result | H0's test (no record), FND-005 | Only the hazard checker and the card can judge waits |
| `SFPLOADMACRO` is not supported | FND-006 | Kernels with it run only on the card. [Two small programs do there what the documents say](../evidence/v3-20261227T215126Z-card-02f7253.json) |
| Some modes of other instructions are missing too | Check V2, which runs these functions on the card instead | They run only on the card. With LLVM 9231e7c36 [35 of 35 agree there](../evidence/v2-20261228T095659Z-card-a5d9561.json). The record says "fail" for two tests that this LLVM refused wrongly |
| Timing is not the chip's | The plan. No measurement recorded | Speed is measured on the card |

Which of Tenstorrent's kernel library tests pass on the card with GCC is in `checks/hw/expected/llk-card.tsv`.
