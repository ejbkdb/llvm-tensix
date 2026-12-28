# Hazards: where Blackhole does not wait by itself

One row per case where two Tensix instructions (or a RISC-V store and a Tensix instruction) give a wrong or unpredictable result
when they come too close, and the hardware does not hold the second one back.

| About this page | |
|---|---|
| Written for | the compiler pass that inserts the waits (B6), the checker in `checks/hazards/`, and the card tests (HW) |
| Left out: cases that the hardware handles by itself | listed [at the end](#handled-by-the-hardware-no-wait-needed) |
| Left out: rules that no wait can satisfy | they are `restrictions` of the instruction in `instructions.yaml` |
| Left out: rules for Wormhole and Quasar | |

## How to read it

| Entry | Meaning |
|---|---|
| **ID** | Permanent. New rows take new numbers. Gaps between groups are free numbers, not lost rows |
| A row that turns out wrong | stays, marked `retired`, with the reason. Only the documents or a card test can retire a row |
| **Between** | Counts Tensix instructions that reach the backend. Instructions that come out of `REPLAY` and `MOP` count one by one, `REPLAY` and `MOP` themselves do not count |
| RISC-V instructions between two pushes | do not count: the coprocessor's queue closes that gap |
| **Wait** | The shortest one the source guarantees, see below |
| **Source** | File and line in [tt-isa-documentation](https://github.com/tenstorrent/tt-isa-documentation) at commit `4ddee45f821523564a8736b3c59836c3d7c7e7c9`, folder `TensixTile/TensixCoprocessor` (or `BabyRISCV` where stated) |
| **Confidence** | See below |
| **Decides on** | What the checker needs to know, see below |

| Wait | Means |
|---|---|
| "1 instruction" | any one that does not itself break a rule: `SFPNOP`, `NOP`, or useful unrelated work |
| "1 vector instruction" | one that the vector unit executes, `SFPNOP` or useful work, or a `STALLWAIT` B8, C11 |
| `STALLWAIT Bx, Cy` | a `STALLWAIT` between the two whose block mask holds the second instruction (bit `Bx`) and whose condition mask has bit `Cy`. Bits are numbered as Blackhole numbers them (`STALLWAIT.md:92-259`) |
| A `STALLWAIT` that blocks another instruction, `STALLWAIT` or `SEMWAIT` | also counts, if what it blocks comes before the second instruction (`STALLWAIT.md:181`) |

**Another unit's instruction is no "1 vector instruction"**, such as `NOP`, `INCRWC` (also `dst_reg++`) or `SETRWC`. If the hardware holds the late writer back, it passes the writer, and the reader is wrong
(seen on the card, FND-051).

The documents ask for one instruction of any kind, which is right only for a writer that starts at once.

| Confidence | Means |
|---|---|
| `documented` | the source states the case. If the card was tried and did not show it, the row says "not seen" and in how many tries |
| `inferred` | we combined statements; the reason is under the table |
| `measured` | the wrong result was seen on the card without the wait; the row's source names the record. Which pairs were tried is under [On the card](#on-the-card) |
| two words | The brackets say which part of the row each word is for |

| Decides on | Means |
|---|---|
| `words` | the instruction words alone, so a report is certain |
| `state` | also `Dst` rows, configuration, timing or another thread, which a binary does not show, so a report means "nothing orders these two" |

| Term | Means |
|---|---|
| `L0`-`L7` | the vector registers (`LReg` in the documents) |
| `VA`, `VB`, `VC`, `VD` | register fields |
| *Matrix unit*, *vector unit*, *scalar unit* | the FPU, the SFPU, ThCon |
| `Dst`, `SrcA`, `SrcB` | the shared register files |
| *Late writer* | `SFPMAD`, `SFPADD`, `SFPMUL`, `SFPMUL24`, `SFPADDI`, `SFPMULI`, `SFPLUT` or `SFPLUTFP32`: its result lands one cycle later than other results |

## Vector unit: a read the stall logic does not see

| For all rows of this table | |
|---|---|
| First instruction | a late writer of register R (R below 8). With its `INDIRECT_VD` mode, R is the register that L7 names, so any of L0-L7 |
| Without the wait | the second instruction computes from an unpredictable value |
| No hazard | when the second instruction also reads, in a way the stall logic does see (`VectorUnit.md:166-180`), any register the stall logic expects the first to write |
| Why | the hardware then waits, and that covers every read of the second instruction (`VectorUnit.md:164`) |

| ID | Second instruction | Condition | Wait | Source | Confidence | Decides on |
|---|---|---|---|---|---|---|
| HAZ-001 | `SFPAND` with `Mod1` bit 0 (`USE_VB`) | `VB` = R | 1 vector instruction | SFPMAD.md:104; evidence/hazards_vector-20261228T013900Z-card-f295613.json | measured | words |
| HAZ-002 | `SFPOR` with `Mod1` bit 0 (`USE_VB`) | `VB` = R | 1 vector instruction | SFPMAD.md:104; evidence/hazards_vector-20261228T013900Z-card-f295613.json | measured | words |
| HAZ-003 | `SFPARECIP` with `Mod1` = 1 (`COND_RECIP`) | `VB` = R | 1 vector instruction | SFPMAD.md:105; evidence/hazards_vector-20261228T013900Z-card-f295613.json | measured | words |
| HAZ-004 | `SFPIADD` without `Mod1` bit 0 (`ARG_IMM`) | `VD` = R | 1 vector instruction | SFPMAD.md:106; SFPIADD.md:45-51; evidence/hazards_vector-20261228T013900Z-card-f295613.json | measured | words |
| HAZ-005 | `SFPSHFT` unless `Mod1` has both bit 0 and bit 2 | `VD` = R | 1 vector instruction | SFPMAD.md:107; SFPSHFT.md:60-64; evidence/hazards_vector-20261228T013900Z-card-f295613.json | measured | words |
| HAZ-006 | `SFPCONFIG` that takes its value from L0: `Mod1` bit 0 clear, or `VD` 0 to 3 | R = L0 | 1 vector instruction | SFPMAD.md:108; SFPCONFIG.md:49-113; evidence/hazards_vector-20261228T013900Z-card-f295613.json | measured | words |
| HAZ-007 | `SFPSETEXP` without `Mod1` bit 0 (`ARG_IMM`) | `VD` = R | 1 vector instruction | SFPMAD.md:109; evidence/hazards_vector-20261228T013900Z-card-f295613.json | measured | words |
| HAZ-008 | `SFPSETMAN` without `Mod1` bit 0 (`ARG_IMM`) | `VD` = R | 1 vector instruction | SFPMAD.md:109; evidence/hazards_vector-20261228T013900Z-card-f295613.json | measured | words |
| HAZ-009 | `SFPSETSGN` without `Mod1` bit 0 (`ARG_IMM`) | `VD` = R | 1 vector instruction | SFPMAD.md:109; evidence/hazards_vector-20261228T013900Z-card-f295613.json | measured | words |
| HAZ-010 | `SFPSWAP` with `Mod1` not 0 | `VC` or `VD` = R | 1 vector instruction | SFPMAD.md:110; SFPSWAP.md:154-158; evidence/hazards_vector-20261228T013908Z-card-f295613.json | measured | words |
| HAZ-011 | `SFPSHFT2` with `Mod1` 2, 3 or 4 | `VC` = R | 1 vector instruction | SFPMAD.md:111; SFPSHFT2.md:233-237; evidence/hazards_vector-20261228T013908Z-card-f295613.json | measured | words |
| HAZ-012 | `SFPSHFT2` with `Mod1` 5, or 7 to 15 | `VB` = R | 1 vector instruction | SFPMAD.md:111; SFPSHFT2.md:233-237; evidence/hazards_vector-20261228T013908Z-card-f295613.json | measured (5 and 7), inferred (8-15) | words |
| HAZ-013 | `SFPSHFT2` with `Mod1` 6 | `Imm12 & 15` = R | 1 vector instruction | SFPMAD.md:111; SFPSHFT2.md:233-237; evidence/hazards_vector-20261228T013908Z-card-f295613.json | measured | words |
| HAZ-014 | `SFPLOADI` with `Mod0` 8 (`UPPER`) or 10 (`LOWER`) | `VD` = R; the half meant to be kept is lost | 1 vector instruction | SFPMAD.md:113; SFPLOADI.md:112; evidence/hazards_vector-20261228T013908Z-card-f295613.json | measured | words |
| HAZ-015 | `SFPLOAD` with `Mod0` 14 (`LO16_ONLY`) or 15 (`HI16_ONLY`) | `VD` = R; the half meant to be kept is lost | 1 vector instruction | SFPMAD.md:113; SFPLOAD.md:469; evidence/hazards_vector-20261228T013908Z-card-f295613.json | measured | words |
| HAZ-016 | `SFPLUTFP32` with `INDIRECT_VD` (bit 3) set in `Mod1` but not in `Mod1Mirror` (bits 19:16) | R = L7 | 1 vector instruction, or set the bit in `Mod1Mirror` | SFPLUTFP32.md:156; evidence/hazards_vector-20261228T013908Z-card-f295613.json | measured | words |

HAZ-012: `Mod1` 7 to 15 behaves as 5 in the functional model. The documents' table of missed reads names only 5. The card was wrong for both that were tried, 5 and 7.

The reverse of HAZ-016, where `SFPLUTFP32` is the first instruction:

| ID | First instruction | Second instruction | Condition | Wait | Source | Confidence | Decides on |
|---|---|---|---|---|---|---|---|
| HAZ-017 | `SFPLUTFP32` with `INDIRECT_VD` set in `Mod1` but not in `Mod1Mirror` | Any vector instruction that reads one of L0-L7 | It reads the register L7 names, and that is not the `VD` field | 1 vector instruction, or set the bit in `Mod1Mirror` | SFPLUTFP32.md:157; evidence/hazards_vector-20261228T013908Z-card-f295613.json | measured | state |

## Vector unit: `SFPCONFIG`, `SFPLOADMACRO` and random numbers

| ID | First instruction | Second instruction | Condition | Wait | Source | Confidence | Decides on |
|---|---|---|---|---|---|---|---|
| HAZ-020 | `SFPCONFIG` with `VD` = 15 (`LaneConfig`) | Next vector instruction, `VD` field 12 to 15, not `SFPCONFIG` or `SFPLOADMACRO` | The first changes `DISABLE_BACKDOOR_LOAD` (bit 1). The second is executed or captured as a template, by chance | `SFPNOP` directly after the first | SFPCONFIG.md:157; evidence/hazards_vector-20261228T013908Z-card-f295613.json | measured | state |
| HAZ-021 | `SFPCONFIG` with `VD` 4 to 8 (`Sequence`, `Misc`) | `SFPLOADMACRO` as the next vector instruction | Always | `SFPNOP` directly after the first | SFPLOADMACRO.md:412; evidence/hazards-20261227T215253Z-card-8f8fb9e.json | measured | words |
| HAZ-022 | `SFPCONFIG` with `VD` 0 to 3 (`InstructionTemplate[i]`) | An instruction that an `SFPLOADMACRO` scheduled from template i | It executes in the cycle after the first | `SFPNOP` directly after the first | SFPLOADMACRO.md:414; evidence/hazards_vector-20261228T013918Z-card-f295613.json | measured | state |
| HAZ-023 | `SFPCONFIG` with `VD` 0 to 3 | Next vector instruction, `VD` field 12 to 15, not `SFPCONFIG` or `SFPLOADMACRO` | `DISABLE_BACKDOOR_LOAD` is clear, so the second is written to a template | `SFPNOP` between them | SFPLOADMACRO.md:415; evidence/hazards_vector-20261228T013908Z-card-f295613.json | measured | state |
| HAZ-024 | Matrix unit instruction that writes `Dst` | `SFPLOADMACRO` | Same `Dst` rows, two or fewer between | 3 instructions, or `STALLWAIT` B8, C4 | SFPLOADMACRO.md:403; evidence/hazards_vector-20261228T013918Z-card-f295613.json | documented; on the card not seen in 128,000 lanes for each distance | state |
| HAZ-025 | `SFPLOADMACRO` | Vector instruction issued by software | It goes to the sub-unit (Simple, MAD, Round, Store) that a scheduled instruction reaches in the same cycle, which is `Delay` + 1 cycles after the first | Not in that cycle: enough instructions for the schedule to run out | SFPLOADMACRO.md:173, 406; evidence/hazards_vector-20261228T013918Z-card-f295613.json | measured | state |
| HAZ-026 | `SFPLOADMACRO` that schedules an `SFPSTORE` | Matrix unit instruction that accesses `Dst`, or `UNPACR` to `Dst` | Same half of `Dst`, fewer than 4 + `Delay` cycles after the first, for a store whose delay is 5 or more or counts instructions | Spacing of 4 + `Delay` cycles; for a delay that counts instructions, the `SFPNOP`s that drain it and two more instructions | SFPLOADMACRO.md:410; Dst.md:280-283, 304-307; evidence/hazards_vector-20261228T013918Z-card-f295613.json | measured (`MOVD2B`), documented (the others; `MOVB2D` was tried and not seen) | state |
| HAZ-027 | MAD-column instruction (a late writer), one of the two scheduled by `SFPLOADMACRO` | Instruction in the next cycle that reads the result | None of the automatic stalls apply to scheduled instructions | 1 cycle between them | SFPLOADMACRO.md:411, 420; SFPMAD.md:91; evidence/hazards_vector-20261228T013918Z-card-f295613.json | measured (the first is scheduled), documented (the second is scheduled: tried and not seen) | state |
| HAZ-028 | `SFPLOADMACRO` that schedules `SFPSWAP` | MAD-column instruction in the same cycle, or Simple or Round instruction in the next | Always | Keep those cycles free, or `SFPNOP` | SFPLOADMACRO.md:11; SFPSWAP.md:162; evidence/hazards_vector-20261228T013918Z-card-f295613.json | measured | state |
| HAZ-029 | `SFPLOADMACRO` that schedules `SFPSHFT2` with `Mod1` 2, 3 or 4 | Vector instruction in the cycle after the scheduled one | Always | Keep that cycle free, or `SFPNOP` | SFPSHFT2.md:242; evidence/hazards_vector-20261228T013918Z-card-f295613.json | measured | state |
| HAZ-030 | Write of `PRNG_SEED_Seed_Val` (word 186) by `WRCFG` or a RISC-V store | `SFPMOV` with `Mod1` = 8 and `VC` = 9, `SFPCAST` with `Mod1` = 1, or `SFPSTOCHRND` with `RoundingMode` 1 | Fewer than 800 cycles after the write | 800 cycles | VectorUnit.md:306-310; evidence/hazards-20261227T215253Z-card-8f8fb9e.json | measured | state |
| HAZ-031 | Write of `PRNG_SEED_Seed_Val` | Another write of it | Fewer than about 1800 cycles after the first | 1800 cycles | VectorUnit.md:310; evidence/hazards-20261228T011656Z-card-5750e37.json | measured | state |

## `Dst` shared between units

The compiler sees these only when both instructions are in one thread. Across threads the first thread must wait before it signals
the second: that is HAZ-059.

| ID | First instruction | Second instruction | Condition | Wait | Source | Confidence | Decides on |
|---|---|---|---|---|---|---|---|
| HAZ-040 | `UNPACR` to `Dst` | Matrix unit instruction that writes `Dst` | Any rows: they share one write path | `STALLWAIT` B6, C1 | Dst.md:287-290, 328; evidence/hazards_vector-20261228T013931Z-card-f295613.json | documented; on the card not seen in 2,000 tries for each distance and build | state |
| HAZ-041 | `UNPACR` to `Dst` | `SFPLOAD`, `SFPLOADMACRO`, `PACR`, or a matrix unit instruction that reads `Dst` | Same cells | `STALLWAIT` C1 with B8, B2 or B6 for the second's unit | Dst.md:291-293, 328; evidence/hazards_vector-20261228T013931Z-card-f295613.json | measured | state |
| HAZ-042 | `UNPACR` to `Dst` | `SFPSTORE` | Same cells | `STALLWAIT` B8, C1 | SFPSTORE.md:520-536; evidence/hazards_vector-20261228T013931Z-card-f295613.json | measured | state |
| HAZ-043 | `UNPACR` to `Dst` | `SFPLOADMACRO` that schedules an `SFPSTORE` | Same half of `Dst` | `STALLWAIT` B8, C1 | SFPSTORE.md:520-536; evidence/hazards_vector-20261228T013944Z-card-f295613.json | documented; on the card not seen in 4,000 tries for each distance, eleven runs | state |
| HAZ-044 | Matrix unit instruction that writes `Dst` | `UNPACR` to `Dst` | Any rows: shared write path | `STALLWAIT` B3, C4 | Dst.md:295-297, 329; evidence/hazards_vector-20261228T013931Z-card-f295613.json | documented; on the card not seen in 2,000 tries for each distance and build | state |
| HAZ-045 | `PACR` | Any instruction that writes `Dst` | Same cells, however many instructions between | `STALLWAIT` C3 with B6, B8 or B3 for the second's unit | Dst.md:298-300, 330; evidence/hazards_vector-20261228T013944Z-card-f295613.json | measured | state |
| HAZ-046 | `MOVA2D` or `MOVB2D` issued while an earlier `MVMUL`, `DOTPV`, `ELWADD`, `ELWSUB`, `ELWMUL`, `GAPOOL` or `GMPOOL` of the thread was not waited for | `PACR` | Same cells | `STALLWAIT` B2, C4 | Dst.md:301-303, 331; MOVB2D.md:323; MOVA2D.md:317; evidence/hazards_vector-20261228T013944Z-card-f295613.json | documented; on the card not seen in 2,000 tries for each distance and build | state |
| HAZ-047 | Matrix unit instruction that writes `Dst` | `SFPLOAD` | Same rows, two or fewer between | 3 instructions, or `STALLWAIT` B8, C4 | SFPLOAD.md:472-483; evidence/hazards_vector-20261228T013918Z-card-f295613.json | documented; on the card not seen in 128,000 lanes for each distance | state |
| HAZ-048 | `SFPSTORE` of register R, directly behind a late writer of R (the hardware holds the store back) | Matrix unit instruction that accesses `Dst`, or `ZEROACC` | Same cells, nothing between | 1 instruction, or `STALLWAIT` B6, C11 | Dst.md:308-311, 333; SFPMAD.md:115; evidence/hazards_held-20261228T051850Z-card-aedbf84.json | measured | state |
| HAZ-049 | `SFPSTORE` of any register, directly behind `SFPSWAP` or behind `SFPSHFT2` with `Mod1` 2, 3 or 4 (they take two cycles, and the hardware holds the store back) | Matrix unit instruction that accesses `Dst`, or `ZEROACC` | Same cells, nothing between | 1 instruction, or `STALLWAIT` B6, C11 | FND-054; SFPSWAP.md:144; SFPSHFT2.md:231; Dst.md:308-311, 333; evidence/hazards_held-20261228T051850Z-card-aedbf84.json | measured (`SFPSWAP` mode 0 and `SFPSHFT2` mode 3 with `MOVA2D`, `MOVD2A`, `MOVD2B`, `MVMUL`), inferred for the rest | state |
| HAZ-059 | `PACR`, `UNPACR`, a matrix unit instruction that writes `Dst`, or a vector unit instruction | `SEMPOST`, `SEMGET` or `SEMINIT` meant to say that the first has finished | Another thread, or RISC-V, acts on the semaphore | `STALLWAIT` B1 with C3, C1 or C2, C4, C11 for the first's unit | SEMWAIT.md:105; Dst.md:335; evidence/hazards-20261228T011656Z-card-5750e37.json | documented; on the card not seen in 40,000 tries for each distance | state |

An `SFPLOAD` with `VD` 8 or above does not read `Dst`, because the whole read stands behind `if (VD < 8)` (SFPLOAD.md:132). So it is no second instruction for HAZ-041 and HAZ-047.
It still changes the counters, and for every other row it is a vector instruction.

## `SrcA`, `SrcB` and the unpackers

| ID | First instruction | Second instruction | Condition | Wait | Source | Confidence | Decides on |
|---|---|---|---|---|---|---|---|
| HAZ-060 | `UNPACR`, or `UNPACR_NOP` that clears, on unpacker 0 | `MOVB2A` or `MOVD2A` (they write `SrcA`) | The matrix unit does not have the bank yet. Either order | `STALLWAIT` B6, C7, or an earlier matrix unit instruction that reads `SrcA` | MOVB2A.md:204; MOVD2A.md:313; evidence/hazards_vector-20261228T013918Z-card-f295613.json | measured | state |
| HAZ-061 | `UNPACR`, or `UNPACR_NOP` that clears, on unpacker 1 | `MOVD2B` (writes `SrcB`) | The matrix unit does not have the bank yet. Either order | `STALLWAIT` B6, C8, or an earlier matrix unit instruction that reads `SrcB` | MOVD2B.md:341; evidence/hazards_vector-20261228T013931Z-card-f295613.json | measured | state |
| HAZ-062 | `MVMUL`, `DOTPV`, `ELWADD`, `ELWSUB`, `ELWMUL`, `GAPOOL` or `GMPOOL` | `MOVB2A` | It starts exactly three cycles after the first. Later `Dst` writes then go wrong until reset | `STALLWAIT` B6, C4. Counting instructions is not reliable | MOVB2A.md:208; evidence/hazards_lasting-20261228T003523Z-card-6ad00dc.json | measured | state |
| HAZ-063 | `UNPACR` | `SETDVALID` of the same register file | The first is still writing | `STALLWAIT` B0 with C1 (`SrcA`) or C2 (`SrcB`) | SETDVALID.md:114-122; evidence/hazards_vector-20261228T013944Z-card-f295613.json | measured | words |
| HAZ-064 | `UNPACR`, or `UNPACR_NOP` that clears | `ZEROSRC` of the same register file | The first is still writing | `STALLWAIT` B6 with C1 or C2, or a matrix unit instruction that waits for the bank the first gave | ZEROSRC.md:131-142; evidence/hazards_vector-20261228T013944Z-card-f295613.json | measured | words |
| HAZ-065 | `UNPACR` with `SetDatValid`, or `UNPACR_NOP` with `Set_Dvalid` | `CLEARDVALID`, or `SETRWC` with a flip bit, of the same register file | The bank has not been given yet. The banks then stay out of step until reset | `STALLWAIT` B6 with C1 or C2, or a matrix unit instruction that reads the bank | CLEARDVALID.md:155-157 | documented; the card stopped, without a record | words |
| HAZ-066 | `UNPACR` on unpacker 0 | `UNPACR` on unpacker 0 | One writes `Dst`, the other `SrcA`. On the card only `SrcA` first was wrong: its data is lost, and the core can stay damaged until a reset of the card | `STALLWAIT` B3, C1. `NOP`s do not help | SrcASrcB.md:85-96; UNPACR_Regular.md:1035; evidence/hazards_vector-20261228T013753Z-card-f295613.json | measured (`SrcA` first), documented (`Dst` first: tried and not seen) | state |
| HAZ-067 | `UNPACR` with `OutDataFormat` `BFP2` (or `BFP8`, `BFP4`, `FP8`, `INT8`) | `UNPACR` on the same unpacker with a format other than `BFP2` (or `BFP2`) | The first has not finished | `STALLWAIT` B3 with C1 or C2 | UNPACR_Regular.md:1036; evidence/hazards_lasting-20261228T011455Z-card-5750e37.json | measured | state |
| HAZ-068 | `UNPACR` | `UNPACR` on the same unpacker whose `AllDatumsAreZero` differs | The first has not finished | `STALLWAIT` B3 with C1 or C2 | UNPACR_Regular.md:1037; evidence/hazards_vector-20261228T013944Z-card-f295613.json | measured | words |
| HAZ-069 | `UNPACR` to `Dst` | `SETC16` that sets `SRCA_SET_SetOvrdWithAddr` | The first has not finished | `STALLWAIT` B7, C1 | UNPACR_Regular.md:1033; evidence/hazards_vector-20261228T013944Z-card-f295613.json | measured | state |
| HAZ-070 | `UNPACR_NOP` that clears both banks (`Bank_Clr_Ctrl`), or an instruction on the other unpacker | The other of the two | They overlap | `STALLWAIT` B3 with C1 and C2 before and after the clear | UNPACR_NOP.md:246-257; evidence/haz_070-20261228T001317Z-card-bada325.json | measured | words |

## Configuration, scalar unit and general registers

| ID | First instruction | Second instruction | Condition | Wait | Source | Confidence | Decides on |
|---|---|---|---|---|---|---|---|
| HAZ-080 | `WRCFG` | The very next instruction | It uses the configuration the first writes | 1 `NOP` | WRCFG.md:59; evidence/hazards_held-20261228T051850Z-card-aedbf84.json | measured | state |
| HAZ-081 | `CFGSHIFTMASK` | The very next instruction, not on the configuration unit | It uses the configuration the first writes | 1 `NOP` | CFGSHIFTMASK.md:84; evidence/hazards_held-20261228T051850Z-card-aedbf84.json | measured | state |
| HAZ-082 | `STREAMWRCFG` | Any configuration unit instruction except `STREAMWRCFG` (it can overtake), or any instruction that uses the configuration | The first has not finished | `STALLWAIT` C12 with the second's block bit | STREAMWRCFG.md:40-44; evidence/hazards-20261228T011656Z-card-5750e37.json | documented; on the card not seen in 40,000 tries for each distance | words |
| HAZ-083 | `RDCFG` | Instruction that reads the general register the first writes | It comes right after. More instructions are at risk when others write general registers | `STALLWAIT` C12 with the second's block bit | RDCFG.md:58; evidence/contention-20261227T230011Z-card-18e9c95.json | measured (`WRCFG` second), documented (the others; `ADDDMAREG` was tried and not seen) | words |
| HAZ-084 | Scalar unit instruction that writes a general register | `WRCFG` that reads that register | However many instructions between | `STALLWAIT` B7, C0. `NOP`s are not reliable | ScalarUnit.md:11; SETDMAREG.md:55; evidence/hazards-20261227T215253Z-card-8f8fb9e.json | measured (`MULDMAREG` first), documented (the others; `SETDMAREG` was tried and not seen) | words |
| HAZ-085 | Scalar unit instruction that writes a general register | `RDCFG` that writes the same register | However many instructions between | `STALLWAIT` B7, C0 | ScalarUnit.md:11; RDCFG.md:59; evidence/hazards-20261227T215253Z-card-8f8fb9e.json | measured (`MULDMAREG` first), documented (the others; `SETDMAREG` was tried and not seen) | words |
| HAZ-086 | `REG2FLOP` to configuration | Instruction that uses that configuration | However many instructions between | `STALLWAIT` C0 with the second's block bit | REG2FLOP.md:131; evidence/hazards-20261228T011656Z-card-5750e37.json | measured | state |
| HAZ-087 | `LOADIND`, `LOADREG` or `ATINCGET` | Any instruction, scalar unit included, that reads or writes the register the first loads | The load has not returned | `STALLWAIT` C0 with the second's block bit (B5, B7), or `FLUSHDMA` with C0 | LOADIND.md:68; LOADREG.md:50; ATINCGET.md:64; evidence/hazards-20261228T011656Z-card-5750e37.json | measured (read; write behind `LOADIND`), inferred (write behind the other two) | words |
| HAZ-088 | `SETC16` of `CFG_STATE_ID_StateID` | Up to three `.ttinsn` directly behind it in memory, except another `SETC16`, which does not read the state | They use the configuration state it selects, and the four are pushed in one cycle | Something other than `.ttinsn` between them, or 3 `NOP`s | SETC16.md:23-55, 66-68; evidence/hazards-20261228T011656Z-card-5750e37.json | documented (rule), inferred (wait); on the card not seen in 40,000 tries for each distance | state |
| HAZ-089 | `PACR` | `WRCFG`, `RMWCIB`, `SETC16`, `REG2FLOP` or `STREAMWRCFG` of a field the packer reads while data passes: edge masks, ReLU, `Gasket_srnd_en`, `Dstacc_val`, `Dstacc_override` | The first is still in the packer | `STALLWAIT` C3 with B7 (B5 for `REG2FLOP`) | PACR.md:311; evidence/hazards_vector-20261228T013944Z-card-f295613.json | measured (`WRCFG` of the edge mask), documented (the others) | state |

| Notes on | |
|---|---|
| HAZ-080, HAZ-081: what was tried | The reader was a vector instruction only |
| HAZ-080, HAZ-081: nothing between the two instructions | all 128,000 lanes were wrong |
| HAZ-080, HAZ-081: one `NOP` | none was wrong, also where the write was surely held back (`CFGSHIFTMASK` behind `CFGSHIFTMASK`) or very probably (`WRCFG` behind `CFGSHIFTMASK`) |
| HAZ-087: read | the documents describe waiting for the result |
| HAZ-087: write | That a second write of the same register can be overtaken by the returning load follows from "the load result isn't delivered until some time later" (ScalarUnit.md:27). The card showed it for `SETDMAREG` behind `LOADIND` |
| HAZ-088: wait | The documents say what must not follow in the bundle, not how to separate it. Filling the bundle does |

## L1 memory

| ID | First instruction | Second instruction | Condition | Wait | Source | Confidence | Decides on |
|---|---|---|---|---|---|---|---|
| HAZ-095 | `PACR` | `UNPACR` that reads the same L1 bytes | The first has not written them | `STALLWAIT` B3, C3 | STALLWAIT.md:252; evidence/hazards_vector-20261228T013944Z-card-f295613.json | measured | state |
| HAZ-096 | `UNPACR` | `PACR` or scalar unit store that writes the first's input | The first has not read it | `STALLWAIT` C1 or C2 with B2 or B5 | STALLWAIT.md:251; evidence/hazards_vector-20261228T013944Z-card-f295613.json | measured (`STOREIND`), documented (`PACR`: tried and not seen) | state |

## RISC-V and the coprocessor

For T0, T1 and T2, *Auto TTSync* handles HAZ-100 once software has switched it on (`BabyRISCV/AutoTTSync.md:5-7`). It never helps RISC-V B
or NC, or one Tensix instruction with another.

| ID | First instruction | Second instruction | Condition | Wait | Source | Confidence | Decides on |
|---|---|---|---|---|---|---|---|
| HAZ-100 | RISC-V store to a general register or to `Config` | Pushed instruction that uses it | Auto TTSync is off | `STALLWAIT` C10 with the second's block bit, or load the value back and use it | ScalarUnit.md:49-58; BackendConfiguration.md:59-61; evidence/hazards-20261228T011656Z-card-5750e37.json | documented; on the card not seen in 40,000 tries for each distance | state |
| HAZ-101 | Pushed instruction that writes a general register | RISC-V store to the same register | Always, Auto TTSync included | Wait for the instruction with TTSync, then store | BabyRISCV/AutoTTSync.md:44; evidence/hazards-20261228T011656Z-card-5750e37.json | measured (`LOADIND` first), documented (the others; `SETDMAREG` was tried and not seen) | state |
| HAZ-102 | Pushed instruction that writes a general register or `Config` | RISC-V load of it | Always for general registers; for `Config`, unless a `fence` follows the push | TTSync, for `Config` also `fence` | BabyRISCV/AutoTTSync.md:46-54; evidence/hazards-20261228T011656Z-card-5750e37.json | measured (general registers), documented (`Config`: tried and not seen) | state |
| HAZ-103 | `MOP` | RISC-V store to the MOP configuration | The first is still expanding or queued | TTSync (`mop_sync`) before the store | MOPExpander.md:248; evidence/hazards-20261228T011656Z-card-5750e37.json | measured | state |

## On the card

What the card did without the wait, on a p150a with one thread at work unless the table says more. The checks are in `checks/hw/hazards/`, and [`reports/hw/baseline.md`](../reports/hw/baseline.md) describes the runs.

| | |
|---|---|
| Rows with card results | the Confidence of the row says `measured` or "not seen" |
| With the wait of the row | no case went wrong. For a late writer that is held back, the wait has to be a vector instruction (FND-051) |
| "Not seen" | holds for the pairs and timings tried, and does not remove a row |
| Vector, matrix and unpack rows | 2,000 tries for each case in 32 lanes on two builds, so 128,000 lanes for each result that is read |
| Scalar unit, configuration and RISC-V rows | 40,000 tries for each case, 400 for HAZ-030, 200 for HAZ-031 |

### Wrong without the wait

| Pairs tried | Row | Detail |
|---|---|---|
| `SFPMAD` first, for HAZ-004 all eight late writers, for HAZ-017 `SFPLUTFP32` | HAZ-001 to HAZ-017 | Wrong with nothing between, pushed and replayed |
| with `dst_reg++` between, compiled by GCC | HAZ-004, HAZ-010, HAZ-011 | Wrong in the second pass through the code (FND-053) |
| also as GCC compiles `copyexp`, `copyman` and `copysgn` | HAZ-007 to HAZ-009 | Records `gcc_late-20261227T223507Z-card-8e053e1` and `gcc_late-20261227T223510Z-card-8e053e1` |
| `SFPMOV`, or a scheduled instruction from template 0 | HAZ-020, HAZ-022, HAZ-023 | Wrong in every lane |
| `Sequence` and `Misc` | HAZ-021 | With `SFPLOADMACRO` directly behind, the macro used the old setting in every try |
| `SFPNOT` with delay 1, `SFPSWAP`, `SFPSHFT2` mode 3 | HAZ-025, HAZ-028, HAZ-029 | Wrong in the cycle that the row names |
| A store with delay 7, then `MOVD2B` of its rows | HAZ-026 | Wrong with 0, 2, 4 and 6 `NOP`s |
| `SFPLOADMACRO` of `SFPMAD` with delay 1, then `SFPMOV` of the result | HAZ-027 | Wrong with 0, 1 and 2 `SFPNOP`s |
| `SFPMOV` of a random number | HAZ-030 | The seed reaches the lanes from 31 down to 0. 10 lanes lack it after 600 cycles, 3 after 700, none from 750 on |
| 0 to 1700 cycles between two seeds | HAZ-031 | Wrong in every lane and try |
| `SFPLOAD`, `SFPLOADMACRO`, `MOVD2B` of the last of 256 words | HAZ-041 | The old rows with 0 to 12 `NOP`s, about half with 20, never with 40 |
| `SFPSTORE` to the last rows | HAZ-042 | The store is lost with 0, 1 and 3 `NOP`s |
| `MOVA2D` and `SFPSTORE` | HAZ-045 | Wrong with 0 and 1 `NOP`, not with 3 |
| `MOVA2D`, `MOVD2A`, `MOVD2B`, `MVMUL` | HAZ-048, HAZ-049 | Wrong with nothing between, right with any one instruction. `ZEROACC` was not tried |
| `UNPACR_NOP`, then `MOVB2A`, `MOVD2A` or `MOVD2B` | HAZ-060, HAZ-061 | Wrong with 0 and 1 `NOP`; with 3, HAZ-060 wrong and HAZ-061 right |
| `ELWADD`, then `MOVB2A` | HAZ-062 | Wrong with 2 `NOP`s, right with 0, 1, 3, 4 and 6. A program two seconds later found nothing wrong, without a reset |
| `UNPACR` to `SrcB` | HAZ-063, HAZ-064 | Wrong with 0, 1 and 3 `NOP`s |
| `SrcA` first | HAZ-066 | 128 words wrong with 0 `NOP`s and right with 3, 256 words wrong with 0 and 3 |
| BFP2 to BF16, FP32 and BFP8; BFP8 to BFP2; BFP4 to BFP2 | HAZ-067 | Wrong in all five pairs |
| zeros behind data and data behind zeros; `SetOvrdWithAddr` | HAZ-068, HAZ-069 | Wrong with 0, 1 and 3 `NOP`s |
| a kernel of Qwen with 16 rows | HAZ-070 | Wrong in every call if the last clear of `SrcA` wrote ones or minus infinity (FND-036) |
| `SFPLOAD` that uses the configuration | HAZ-080, HAZ-081 | See the notes under the table of these rows |
| `WRCFG` second | HAZ-083 | The old value in every try with nothing between, whatever the other two threads did. With 1 or 3 `NOP`s never |
| `MULDMAREG` first | HAZ-084 | `WRCFG` read the old value in every try with 0 or 1 `NOP` between, and in none with 2 or 3 |
| `MULDMAREG` first, while another multiplication runs | HAZ-085 | The register ended with the scalar unit's value in every try |
| `RDCFG` second | HAZ-086 | The old value with nothing between, not with 1 `NOP` or more |
| `LOADIND`, `LOADREG`, `ATINCGET`, then a read; `LOADIND`, then `SETDMAREG` | HAZ-087 | The old value with 0, 1, 3 and 7 `NOP`s |
| `WRCFG` of the edge mask | HAZ-089 | Wrong with 0 `NOP`s, half with 1, not with 3 |
| the same L1 bytes | HAZ-095 | The old bytes with 0, 1 and 3 `NOP`s |
| `STOREIND` over the end of the input | HAZ-096 | Four words wrong with 0 and 3 `NOP`s, none with 6 |
| `LOADIND` first | HAZ-101 | The old value with 0 to 7 RISC-V `nop`s |
| `SETDMAREG`, then a load of the register | HAZ-102 | The old value with 0 and 1 RISC-V `nop`, not with 3 |
| a store to the configuration of the `MOP` | HAZ-103 | Wrong with 0 to 7 RISC-V `nop`s |

### Not seen

| Pairs tried | Row | Remark |
|---|---|---|
| `SETC16` and `STALLWAIT` between | HAZ-021, as in compiled kernels | 1,280,000 lanes, record `hazards_setting-20261228T152942Z-card-797f264` |
| `ELWADD` first, for HAZ-047 also `MOVA2D`, 0 to 2 `NOP`s | HAZ-024, HAZ-047 | |
| `MOVB2D` to the same half | HAZ-026 | |
| `SFPMAD`, then a scheduled `SFPIADD` that reads its result | HAZ-027 | |
| 100 instructions behind the unpack | HAZ-040, HAZ-043 | |
| 100 `MOVB2D` or `MOVA2D`, then the unpack | HAZ-044 | Shows little: in one thread the two do not meet |
| `ELWADD`, then `MOVA2D` or `MOVB2D` | HAZ-046 | |
| `PACR` and `UNPACR`, 0 to 7 `NOP`s | HAZ-059 | |
| `Dst` first, 128 and 256 words | HAZ-066 | |
| `RDCFG`, or `WRCFG` of the same word, 0 to 15 `NOP`s | HAZ-082 | |
| `ADDDMAREG` second, also while other threads write general registers | HAZ-083 | |
| `SETDMAREG` first. For HAZ-085 also `MULDMAREG` with 1 `NOP` or with idle units | HAZ-084, HAZ-085 | HAZ-084 as in the kernels: 4,000,000 tries, record `same_lines-20261228T152418Z-card-a9f40f6` |
| `RDCFG` behind `SETC16` | HAZ-088 | |
| `PACR` over the end of the input | HAZ-096 | |
| `WRCFG` behind a RISC-V store to its register | HAZ-100 | |
| `SETDMAREG` first | HAZ-101 | |
| `WRCFG`, then a load of the word | HAZ-102 | |

HAZ-065: the core stopped with nothing between, for `SrcA` and for `SrcB`. `reports/hw/baseline.md` says so, but a run that stops leaves no record in `evidence/`, so the row stays `documented`. With 3 `NOP`s (`SrcB` only) nothing went wrong.

## What kernels built by GCC contain

`checks/hazards/kernels.py` ran over all 5,664 programs for the vector, matrix, pack and unpack threads that check V5 builds with GCC: two models, `recursive_tbd` and
the firmware of `tt-lab`. Each missing wait falls into one of three classes:

| Class | Meaning | In these programs |
|---|---|---|
| **hand-written** | the programmer wrote both instructions or left the order to the library; GCC adds no waits there | the table below |
| **GCC gap** | GCC chose both instructions | none |
| **table error** | | no row was shown to be wrong |

GCC has gaps all the same: it leaves out waits of HAZ-003, HAZ-006 to HAZ-009, HAZ-014 and HAZ-015 (FND-038, PAS-rtl_schedule_3 and
PAS-rtl_schedule_4). These programs do not show it, because the two models hold only 20 pairs chosen by GCC that need a wait (all HAZ-011).

The table says what the source shows, and what the card showed where it was tried. The numbers and the source lines are in [`reports/S1.md`](../reports/S1.md).
Every row in it is hand-written. In HAZ-059 and HAZ-100 one group is mixed.

| Harm | Row | What the source shows |
|---|---|---|
| none if `DISABLE_BACKDOOR_LOAD` was 0 before | HAZ-020 | `_init_sfpu_config_reg` writes `LaneConfig` and the next line writes a template. It writes 0, so nothing changes in that case |
| not seen on the card | HAZ-021 | The library sets `Misc` and starts the first `SFPLOADMACRO` with no `SFPNOP` between. They are neighbours for the vector unit only: at least two other instructions, a `STALLWAIT` among them, come between. The card failed with direct neighbours |
| | HAZ-059, one group mixed | The library releases a semaphore with `t6_semaphore_get` and names no unit to wait for. In the mixed group the first instruction is an `SFPCONFIG` from a vector expression, but the missing wait belongs to the release ([places](#places-where-the-wait-is-the-programmers)) |
| none if neither changes | HAZ-066, HAZ-067 | Two unpacks follow each other. Target and format come from configuration, which the binary does not show |
| | HAZ-069 | The library configures the unpackers again after a tile was unpacked to `Dst` |
| depends on what ran before | HAZ-070 | Both banks of `SrcB` are cleared directly before an unpack on the other unpacker. See below |
| not seen on the card | HAZ-083 | Matrix multiply reads a register directly after `RDCFG` writes it, see below. The other cases save a value at the start and use it at the end, far apart |
| not seen on the card | HAZ-084 | `WRCFG` follows `SETDMAREG` with no `STALLWAIT`, or with one that waits for the packer only. All start with `SETDMAREG`. Where the register is chosen at run time the finding is only possible |
| not seen on the card | HAZ-085 | All start with `SETDMAREG`, which one of the two sources does not list |
| | HAZ-100, one group mixed | RISC-V stores to `Config` are followed by pushed instructions. No kernel switches Auto TTSync on |
| none in the mixed group | HAZ-100, that group | The store is the library's and the `SFPLOAD` comes from a vector expression; GCC does not order the two, and need not ([places](#places-where-the-wait-is-the-programmers)) |
| | HAZ-101 | The packer is configured with `SETDMAREG` and later with a store to the same register. The firmware of `tt-lab` clears a flag register for its next wait, after it has seen the flag that `SETDMAREG` wrote |
| none: the loop is itself the wait | HAZ-102 | Only in the firmware of `tt-lab`. `wait_tensix` pushes `SETDMAREG` and loads the register until the value is there |

HAZ-070: whether writes are lost depends on the value that the other unpacker's last own clear wrote.

| Value | |
|---|---|
| 2 and 3 | unsafe in the document |
| 1, minus infinity | unsafe too, on the card (FND-036) |
| 0 | the only one that was safe on the card |

A program cannot know what ran before it, so the wait is needed whatever the value.

HAZ-083, the matrix multiply:

| Topic | Fact |
|---|---|
| Function | `_llk_unpack_AB_matmul_mop_config_` in `llk_unpack_AB_matmul.h`: `RDCFG`, `ADDDMAREG`, `STALLWAIT`, `WRCFG`, recorded into the replay buffer. `ADDDMAREG` reads the register at once |
| Who plays the recording | In V5 mostly a `MOP` that the checker can read |
| Recordings that nothing is seen to play | They hold 740 pairs in LLVM's build and 548 in GCC's, certain in both |
| Length | The function records 12 or 18 instructions. The length and the code hang on the same condition, so a way from the recording of 12 into the code for 18 does not count |
| Proof of that | With all 8 cases of the function's three conditions the machine code of both builds, in one test, records exactly the code that follows |
| What the checker says | It leaves such a way out if length and code hang on one comparison of the same registers, none of them written between. Otherwise the pair is possible, "issued only if a recording is the shorter one" |

### A wait has an effect of its own

`SFPNOP` is an instruction of the vector unit, and the three Tensix threads share that unit.

| Topic | Fact |
|---|---|
| Effect | While a sub-unit counts instructions for a schedule of `SFPLOADMACRO`, any vector instruction of any thread counts, `SFPNOP` included. What is scheduled then runs one instruction early |
| Source | `SFPLOADMACRO.md:157`; measured on the card for the unpack thread, FND-043 |
| Why it is no row | The checker sees one thread at a time |
| What follows | The compiler puts an `SFPNOP` only next to an instruction that it chose (ADR-015) |
| Checked by | `checks/B6/foreign.py` over whole programs, `checks/hw/hazards/foreign.py` on the card |

### What LLVM's pass misses without a message

The pass puts in a wait or warns if it can read both instructions and chose one of them. It cannot read assembly, a `MOP`, a `REPLAY` of what another function recorded, or a word that it cannot work out.
In five cases it says nothing about that:

| What such code does | Rows |
|---|---|
| **A `MOP` unpacks to `Dst` or writes the configuration,** directly in front of an `SFPLOAD` or `SFPSTORE` that the compiler chose | HAZ-041, HAZ-042, HAZ-047, HAZ-100 and the other configuration rows |
| **It releases a semaphore** while vector code still runs | HAZ-059 |
| **It holds an `SFPLOADMACRO`** whose schedule still runs | HAZ-025 |
| **It sets a new random seed** | HAZ-030 |
| **A `SETC16` selects the configuration state,** as the last instruction of assembly | HAZ-088 |

| About the first case | |
|---|---|
| Why there is no warning | It was false in every kernel that got it, `generalized_moe_gate_test` and `deepseek_moe_gate_test` of tt-metal (integrator's decision, 2026-12-28) |
| What finds it | `checks/hazards` reads the configuration of the `MOP`, so it finds such a pair in the finished program |
| A pushed word or a `REPLAY` in that place | still gets the warning |

### What the checker does not follow

`checks/hazards` counts in its `limit` lines what it could not read. One of them can hide a pair: **a function that begins a recording and returns before it is full.** What its caller pushes next is recorded too, and the checker does not
follow that.

It names each such place as `not followed, the recording goes on behind a return`, with the address of the `REPLAY` and of the return. The gate prints these lines, and `kernels.py --judge` fails for them.

| Programs | Places | Functions |
|---|---|---|
| LLVM's V5, and tt-lab's two `batch_mtp` | 0 | |
| GCC's V5 without tt-lab | 411 in 166 of 10,971 files | `matmul_configure_mop`, `matmul_configure_mop_throttled` |
| LLVM's V4a | 141 in 94 of 3,691 | the same two, `_llk_unpack_AB_matmul_mop_config_` |
| GCC's V4a | 28 in 27 of 3,808 | the first two |

At each of them another way fills the recording, and none is known to be a real one. In two of the functions the length and the code hang on the same conditions, but not on one comparison of the same registers, so the checker does not see it.

`matmul_configure_mop_throttled` records nothing for a tile that is not 32x32, but sets a length of 4 or 8. It asserts that no such tile comes.

`checks/hazards/test_ways.py` runs random programs step by step and compares the ways that the checker follows. It has no `MOP`, and it compares what is recorded, not what a `REPLAY` or a `MOP` plays. That the checker takes those apart rightly is shown by the cases of `test_check.py` only.

### Pairs in tt-lab's `trisc1_pf` that the program does not take

All pairs that the checker reports in LLVM's build of this program are between two hand-written instructions, so none counts as the compiler's.

`checks/B6/lines.py` has to give the program its lines and sources first. Without them the judge cannot tell, and 39 pairs counted, or 55 in a build with `-g` whose sources were not there.

Those pairs were read one by one in the machine code and in the source. The table has them, with 6 more of the same run. The judge does not read it.

| Group | Place in the source | Pairs | Rows |
|---|---|---|---|
| 1 | `trisc_mm.cpp:277`, `math_fill`: `REPLAY` of slots 0 to 30 | 13, 2 of them certain | HAZ-014, 048, 059 |
| 2 | `trisc_gdn.h`, `gdn_fpu_hifi3_trisc1`: `REPLAY` of slots 0 to 15 | 15, 1 of them certain | HAZ-014, 047, 059 |
| 3 | `trisc_qsa.h`, `run_qsa_idx_trisc1`: `REPLAY` of slots 12 to 31 | 6 | HAZ-047, 059 |
| 4 | `trisc_qsa.h:469`, `trisc_gr.h:222`, `:343`: an `SFPADD` or `SFPMUL` into `L0`, then `SFPLOADI` of the next command | 12 | HAZ-014 |
| 5 | `trisc_gdn.h:192`, `:214`, `trisc_qsa.h:241`, `:331`, `trisc_gr.h:222`, `:265`, `:271`: a vector instruction, then `SEMGET` or `SEMPOST` | 9 | HAZ-059 |
| 6 | `trisc_qsa.h:174`, called by `run_qsa_sm_trisc1` and `run_qsa_idx_trisc1` | 3 | HAZ-059 |
| 7 | `trisc_mm.cpp:44-49`, `wait_tensix` | 3 | HAZ-101, 102 |

| Group | What the checker assumes | Why it does not happen |
|---|---|---|
| 1 | The slots hold what another command recorded | `run_math` starts with `record = true`, so it fills all 31 slots before it plays them |
| 2 | `do_rec` is 0 and the slots hold what another command recorded | The host sets `do_rec` in the first call of a pass (`qwen38_pf_gdn_rec.h:175`). The certain pair needs slot 11 from one recording and 12 to 15 from another that also writes slot 11 |
| 3 | The same as in 2 | The host sets it in the first call (`qwen38_pf_qsa_idx.h:407-430`), and the command between two calls records nothing |
| 4 | The word pushed between them can be anything | It is an `SFPSTORE` whose address is added at run time, and one vector instruction is enough |
| 5 | The semaphore says that the vector unit has finished | The semaphore says that other data is ready or that the matrix unit is idle. Nothing waits there in the source either |
| 6 | A recorded word is issued: its recording has an unknown length, or the word in front is taken from the other of two ways | The word is only recorded |
| 7 | The load does not wait for `SETDMAREG` | The loop around the load is the wait |

| Group | Can the checker learn it? |
|---|---|
| 1 | Not at a reasonable cost. It would have to follow the flag, the count of phases and the slots together, for each combination of values, through three loops |
| 2, 3 | No. `do_rec` comes from the host and is not in the binary |
| 4 | Only with ranges of numbers: a carry out of the address could change the opcode |
| 5 | No. What a semaphore means is not in the binary |
| 6, 2 of the 3 pairs | Yes, if a stored word that differs by way gets a copy of the code for each way |
| 6, the third | Only by comparing two counts that are known at run time |
| 7 | It would need a rule for loops that poll |

### Places where the wait is the programmer's

`kernels.py --judge` decides whether the compiler missed a wait.

| Pair | Counts as the compiler's |
|---|---|
| The compiler chose one of the two instructions, or nobody can tell | yes |
| It is at a place of the table below | no, for the reason given. A new place needs its own reason here |
| A half is on line 0: its origin is unknown, LLVM merged equal code from two places | no, but it is printed. Yes, if the other half is the compiler's |

So read the printed pairs too: an instruction that LLVM chose can stand on line 0. A place is part of a function's name, of `file:line`, or of the source line.

| Place | Row | Reason |
|---|---|---|
| `_llk_packer_set_math_semaphore_<0ul>` | HAZ-059 | The function releases the semaphore through `t6_semaphore_get<p_stall::NONE>`, which leaves the `STALLWAIT` out by request (`llk_pack_common.h:40`, `ckernel.h:304-312`). So the release waits for nothing, whichever instruction came before, an `SFPCONFIG` from a vector expression included |
| `trisc_mm.cpp:?` | any | The firmware of `tt-lab`, compiled without line numbers. Its source has no vector expression: no SFPI header, vector type or `__builtin_rvtt` call. A compiler chooses vector instructions only for those, so all of them come from macros |

GCC's kernels have the same release as in the first row after `ZEROACC` and `PACR` from macros.

## Handled by the hardware: no wait needed

Kept here so nobody adds them. Each was checked against the source named.

| First | Second | Source |
|---|---|---|
| A late writer | a read the stall logic sees: one cycle of stall | `SFPMAD.md:88`, `VectorUnit.md:164-180` |
| `SFPSWAP`, and `SFPSHFT2` with `Mod1` 2, 3 or 4 | any vector instruction. Wormhole needs an `SFPNOP` here, Blackhole does not | `VectorUnit.md:164` |
| `RMWCIB` of matrix unit formats, and `SETC16` of the `Dst` offset or address modes | matrix and vector instructions, before or after | `RMWCIB.md:68`, `SETC16.md:63` |
| `MOVD2A`, `MOVB2A`, `MOVD2B`, `SHIFTXB` | matrix unit instructions | `MOVD2A.md:315`, `MOVB2A.md:206`, `MOVD2B.md:343`, `SHIFTXB.md:92` |
| Writes of `Dst` by the matrix unit | its own reads of `Dst` | `Dst.md:270` |
| `SFPSTORE`, `ZEROACC` or `ELWADD` | `PACR` of the same thread | `Dst.md:272` |
| `SFPSTORE` | `UNPACR` to `Dst` | `SFPSTORE.md:518` |
| `UNPACR`, except HAZ-069 | configuration writes | `UNPACR_Regular.md:1027` |
| `PACR`, except HAZ-089 | configuration writes | `PACR.md:311` |
| `RMWCIB` and `SETC16` | an instruction that uses the value | `RMWCIB.md:68`, `SETC16.md:63` |
