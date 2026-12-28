# Project log

What happened, with dead ends and corrections, newest last. Kept by the integrator.

| | |
|---|---|
| Time | UTC, when the entry was written. What it tells is a little older |
| Not repeated here | What the linked page, report or record says |
| Proof | A number without a link has no record |
| A wrong entry | Is corrected in its row, with the word "corrected" |

## Full runs on the simulator

The integrator's run after a merge, with new seeds. Where a number of random programs stands, none was wrong. An empty cell: the entry did not say. "Pushed" are programs that push instructions by hand. `--lregs`, `--cregs` and `--raw` are the forms with registers shared with raw code.

| LLVM | Run, seeds | LLVM's RISC-V tests | V5 | Ordinary random programs: refused | Pushed: refused of 2,004 | Else |
|---|---|---|---|---|---|---|
| 26334d348 | 903101 to 903105 | 6,552 | 1.065 of GCC's size, `tt-lab` 17 of 17 | 12 | 403 | 24,005 random programs in all. V4b 19 of 19. 2,715 `SFPNOP`s |
| d1744ba63 | 903301 to 903306 | 6,556 | Code and data as 26334d348 | 20 | | 28,004 random programs in all. V4b passes |
| 5db49ed92 | 903501 to 903506 | | As 26334d348 | 29 | | 28,004 in all. None merges differently from GCC without a rule |
| aab2c1a62 | rel4, 910601 to 910606 | 6,562 | As 26334d348 | 30 | 391 | V4b 19 of 19, `tt-lab` 17 of 17, foreign 0 wrong |
| 587a783c0 | rel5, 910801 to 910806 | 6,567 | As 26334d348 | 34 | 403 | The same. `checks/B4/luck.py`: GCC wrong in 16 of 32 variants, LLVM in none |
| e79706929 | rel6, 9112xx | 6,569 | 1.065, `tt-lab` 17 of 17 | 26 of 26,000 | 357 | V4b 19 of 19. No wait missing in 10,000 (911101), nor in V5 beside an instruction of the compiler's |
| 9231e7c36 | rel7, 9123xx, 9124xx | 6,570 | Same bytes | 14 of 26,000 | 367 | V4b, `tt-lab`, waits as rel6. S2 and the builtins pass |
| 7fb40750f | rel8, 9128xx | 6,571 | Same bytes | 16 of 26,000 | 383 | As rel7, and V2 for the first time: fails by the known functions and `tensix/dyn-bh` |
| c6003bb2c | rel9, 9130xx | 6,575 | Same bytes | 13 of 26,000 | 357 | As rel7. V2: `read-write-uninit` is gone, `dyn-bh` is left |
| d814b8df6 | rel10, 9133xx | 6,576 | Same bytes | 15 of 26,000 | 365 | As rel7, and every order of a group's members. V2: only known failures, 116 of 116 accepted or rejected |
| d475164af | rel11, 9134xx | 6,577 | 7,316 of 10,971 differ (load latency), 1.065 | 18 of 26,000 | 360 | V4b, `tt-lab` as before. 9,304 waits, 7 spare. S2 failed: no example for PAS-cpu_2, which now says why |
| 87a2c4fa2 | rel12, 913501 | 6,579 | 0 of 10,988 differ | 16 of 26,000 | | V4a `--quick` as GCC. `--cregs` 4 of 3,000 refused. **`--lregs` 15 of 6,001 wrong**, 9 do not build, 138 refused |
| 43474d9ba | rel13, 913601 | 2 fail, on warnings | 48 of 10,988 differ | | | V4a `--full` for the first time in this run: 125,325 pass, none wrong, 129 do not build. `--lregs` 0 of 6,000 wrong, 174 refused. `--cregs` 1 refused |
| e0cb24eee | rel14, 913701 | | 1 of 10,988 differs | | | V4a as rel13. `--lregs` 0 of 6,000 wrong, 149 refused. `--cregs` 0 wrong, 3 refused. The same code with and without `-g` |
| 2327fc593 | rel15, 913801 | 6,588 (all) | 1 of 10,988 differs | | | V4a 125,389, 65 do not build. `--lregs` 0 of 6,000 wrong, 157 refused. `--raw kernel` 0 of 3,002, 10 refused. **`--raw` 60 of 3,007 wrong** |
| 2327fc593 | `base-2327fc593`, 914401 | pass | | | | The first run of `tools/test.py`: 64 of 78 tests pass, 13 fail by known issues, 1 was new (ISS-013) |

**Overlooked in rel13 and rel14, corrected after rel15:** V2 had a new failure, `sfpi/clobber` (ISS-002). `release.sh` had printed it. V2 names each new failure since.

## `recursive_tbd` on the card

Million cycles a frame, GCC 5.302. Every run gave GCC's bits. No run was the sign-off G1, which needs C1, C2 and C3 and GCC's speed.

| LLVM | All kernels | Reader alone | Math alone | Remark |
|---|---|---|---|---|
| 85e6ca596 | 13 % more | 9.3 % more | | The first time that all five came from LLVM. One run for each step, dispatch kernels from GCC |
| ecde96eb6 | | 5.351 | | With the inlining limit 225. 5.440 with 100, 5.459 with the rule for functions with loops, 1.4 % more with 150. So 225 stays |
| aeeb4e9eb | 5.654 | | | 6 of 6 runs equal, and 6 of 6 with the dispatch kernels from LLVM too. The record says 12 of 12 because it counts GCC's own runs |
| 26334d348 | 5.574 | 5.351 | 5.541 | All 14 kernel programs. Writer, unpack and pack 5.302. Resident 242.0 frames a second, GCC 254.4, so V6's speed is FAIL. Stream 198.3, GCC 198.6 |
| 9231e7c36 | | 5.351 | 5.541 | Reader 5.265 with loads from L1 counted as 8 cycles. With `unroll 4` in the kernel's `scale_pass`: math 5.187, GCC 5.141 |
| e79706929 and d814b8df6 | 5.574 | | | 12 of 12 runs equal with e79706929 |
| d475164af | 5.499 | 5.265 | 5.541 | Two rounds. [The newest records](what-works.md#speed-of-recursive_tbd-on-the-card) |

The math program is on the critical path: GCC with a delay of 100 and 200 cycles a tile takes 5.454 and 5.619 (HW, 9231e7c36).

## 2026-12-27

| Time | What happened | Result | More |
|---|---|---|---|
| 18:35 | Goal set | GCC's Tensix support for Blackhole in LLVM, as the base for Mojo and MAX. Sign-off by `recursive_tbd`, Inkling 2 Mini and the bare-metal Qwen4 35B engine, all built by one compiler | [Plan](../PLAN.md) |
| 18:35 | Front-end experiment with unmodified clang 23 | It accepts 149 of the 151 cached Inkling kernel builds that GCC accepted there, and `recursive_tbd`'s five after small header changes. Object files only, nothing linked or run | `spike/` |
| 18:35 | First plan rejected | It aimed at a small demonstration. The user asked for the foundational work | |
| 18:35 | Independent review of the second plan | 12 problems, corrected before work began: tt-metal's helper objects hold only GCC link-time data, readers and writers had no test before the card, two packages would have written their own checks | |
| 18:35 | Merging a multiply and an add changes results | GCC's merge rules moved from "speed" to "correctness" | [ADR-008](decisions/ADR-008-multiply-add.md) |
| 18:35 | Base checked, GCC on both sides, simulator v1.16.0 | 137 instructions and 126,011 words, 20 of 20 vector programs, 19 of 19 tt-metal programs equal. Repeated later with records | |
| 18:35 | Work split, this standard adopted | Seven agents side by side, a hardware tester (HW) from the start | [Standard](STANDARD.md) |
| 20:46 | All agents stopped at 18:44:39 | A cleanup command in another project stopped the login session's service manager. No committed work lost. A card job was cut off and is not counted. Work resumed after about two hours | [Rules 7 and 8](../AGENTS.md) |
| 20:55 | Agents stopped again, about 20:50 | Progress files and `progress.sh` added | |
| 20:55 | Our guard test left the model server stuck | The guard had not reset a card that still ran a cut-off job. It resets first now | [Incidents](../reports/hw/incidents.md) |
| 21:01 | Documentation tools merged | Evidence library, traceability check, 11 decisions, 19 findings | [D1](../reports/D1.md) |
| 21:01 | Decision 7 had a wrong reason | The chip can save vector registers, to a stack in `Dst`. The decision stands, because `Dst` holds the kernel's tiles | [ADR-007](decisions/ADR-007-no-spilling.md) |
| 21:25 | S2 merged and verified | GCC's behaviour in 110 builtins and 24 passes, 451 examples that a script repeats | [S2](../reports/S2.md) |
| 21:25 | GCC has silent faults (FND-020) | They are not copied. Broken mask limits become errors | [ADR-012](decisions/ADR-012-gcc-faults.md), [ADR-013](decisions/ADR-013-mask-limits.md) |
| 21:33 | H1 merged, verified 21:38 | 116 of Tenstorrent's 226 compiler tests apply to Blackhole and pass, 394 functions also run. An earlier false pass withdrawn (FND-021) | [H1](../reports/H1.md) |
| 21:35 | LLVM work starts (K1) | Before S1 and H0 were finished, because it needed only their finished parts | |
| 21:36 | An evidence file names an ID that does not exist | `v1-20261227T213306Z-none-898d3f4` has Tenstorrent's internal spelling of `SFPSTOCHRND`. The integrator deleted it, and the trace refused that, rightly. Restored, and withdrawn while it stays on record | [Standard](STANDARD.md#evidence) |
| 21:36 | V1 can fail by chance | With some seeds it draws no valid word for `SFPADD` or `SFPMUL` | [S1](../reports/S1.md), finding 8 |
| 21:47 | K1's design approved with six changes | The main one: every inline assembly statement counts as a change of the lane mask | [K1](../reports/K1.md) |
| 21:48 | GCC's silent faults are the same on the card | 18 cases with 7.94.0 and 7.67.0: the lanes that are wrong on the simulator. Nothing reported to Tenstorrent, that is the user's decision | FND-020 |
| 21:54 | Mojo builds with a changed LLVM | 9 min 43 s from clean. Repeated by the integrator at 22:11: 9 of 9 marks, 10 min 17 s, and none of them in the unmodified build | [J1](../reports/J1.md) |
| 21:54 | Permission to merge decided | | [ADR-014](decisions/ADR-014-merge-permission.md) |
| 21:56 | First card baseline merged, GCC on both sides | V3, V4b and `recursive_tbd` repeat exactly, 12 of 12 runs. Nothing passed on the simulator and failed on the card. Corrected: only in these runs, see FND-038 and FND-043 | [Baseline](../reports/hw/baseline.md) |
| 21:56 | The register stack in `Dst` works on the card | ADR-007 rests only on `Dst` belonging to the kernel | FND-017 |
| 21:56 | One more fault of GCC by chance (MSK-068) | S2's list of faults cannot be promised to be complete | [Masks](../spec/masks.md) |
| 22:11 | The random program generator is merged (T1) | Two more silent faults of GCC (FND-034) and a suspected third (FND-035). The integrator's planted fault, a flipped third compare, was found | [T1](../reports/T1.md) |
| 22:16 | T1 and J1 verified | T1: 10,000 programs in each of three checks, seed 164376289. J1: the first run failed because it got 9 GB of memory, the repeat with 26 GB passes. Both are on record | |
| 22:17 | GCC's fault with a constant mantissa shows on the card | LLVM's rule for `SFPSETMAN` is recorded there | FND-035 |
| 22:41 | S2's second follow-up merged | Exact triggers of GCC's lane faults (MSK-041, MSK-048), small programs for its crashes (MSK-069, MSK-070) | [Masks](../spec/masks.md) |
| 22:43 | GCC's loop fault and tt-metal's exponential function | It does not show there, the only Blackhole kernel found with that form. A control shows that the test sees the fault | `docs/repro/gcc-faults/exp-loop/` |
| 22:58 | S1 verified | Every planted violation found. No certain missing wait in the two models' kernels comes from the compiler alone. The integrator's loop and branch judged right | [S1](../reports/S1.md) |
| 22:58 | A fault in a Qwen kernel of Tenstorrent (FND-036) | Found by S1's checker, shown on the card. No shipped configuration reaches it | [Findings](findings.md) |
| 22:58 | H0 merged, verified 23:14 | GCC's result for each of 144,965 kernel library tests, and 17 planted faults found | [H0](../reports/H0.md) |
| 23:14 | T1's count of planted faults was wrong | 1,225 of 1,280 found, not 1,273 of 1,325. Withdrawn. The check runs four inputs for each program now | |
| 23:21 | GCC leaves out waits that the chip needs (FND-038) | The first program that is right on the simulator and wrong on the card. No surveyed kernel has it | [Findings](findings.md) |
| 23:21 | T1's check fails with seed 257524192 | 1 program of 10,000, two merge rules together. T1 open again | FND-039 |
| 23:24 | First vector programs from LLVM on the simulator | Two of K1's and two of the integrator's, equal to GCC at three levels | |
| 23:24 | The user gave the card to the project | HW runs without asking | |
| 23:31 | HAZ-070's unsafe state survives a reset of the card | Only a clear with zeros removes it | FND-036 |
| 23:41 | S2 lists every gap in GCC's waits | What LLVM does next to hand-written code is decided. The gaps are in older releases too, and in no compiled kernel found so far | FND-038, [ADR-015](decisions/ADR-015-waits-in-hand-written-code.md) |

## 2026-12-28, 00:00 to 06:00

| Time | What happened | Result | More |
|---|---|---|---|
| 00:08 | K1 merged, 12 commits, verified 00:12 | 6 of 6 steps from clean. LLVM's and clang's whole test suites pass except two that failed before (FND-040). `patches/` rebuild the merged LLVM exactly, tests aside. Two programs of the integrator's agree with GCC at four levels | [K1](../reports/K1.md) |
| 00:14 | "No text from GCC" has a check (REQ-019) | No shared run of 12 words in 587 files and in LLVM's changes. All 448 planted pieces found. It cannot find translations | [ADR-002](decisions/ADR-002-no-gcc-text.md) |
| 00:14 | LLVM is built without precompiled headers | Packages can reuse each other's compiled files. It showed a missing `#include` of K1's, with which Mojo's build would have failed. Repaired before B1 to B6 started | |
| 00:17 | B1 to B6 started | | |
| 00:17 | HAZ-070 is wider than the document says | Minus infinity as the last clear is unsafe too, and ordinary kernels write it. The rule demands the wait for every value already | FND-036 |
| 00:17 | The whole kernel library suite with GCC on the card | 140 of 140 files | [Baseline](../reports/hw/baseline.md) |
| 00:25 | Waits next to plain stores | `TT_` macros push instructions with a `volatile` store, which B6's first plan did not see. Found in review | [ADR-015](decisions/ADR-015-waits-in-hand-written-code.md) |
| 00:25 | The switch `-riscv-tt-insert-waits` exists | Tests of other packages do not break when B6 is merged | |
| 00:27 | First vector code from LLVM on the card (K1, `hw/K1`) | Six programs, seeds 1 to 3, equal to GCC and to calculated values. The records name the compiler's hash 3df7cb1f, that of `tensix` 2096f8f78, and not the commit | [HW on LLVM](../reports/hw/llvm.md) |
| 00:27 | HW merged: GCC's full baseline, tests of hazard rows, the gate | HAZ-067 and HAZ-043 stay open, HAZ-062 and HAZ-065 need new records. 30 records withdrawn, from one script that did not count what it looked at | [Baseline](../reports/hw/baseline.md) |
| 00:36 | Three faults in K1's design, found by B3 and B4 | Multiplications moved and changed rounding (ADR-016). One masked move stood for two on both sides of a mask change. Vector values were taken out of loops. Repaired, each with a test | [B3](../reports/B3.md), [B4](../reports/B4.md) |
| 00:40 | LLVM's readers and writers are 1.06 times GCC's size | 221 programs, 1.77 before. A tuning flag for unrolling was the cause | [B2](../reports/B2.md) |
| 00:40 | T1's judge reads from the instructions that ran whether a merge happened | It no longer searches for an explanation. One new difference, seed 918273641, was open | FND-039 |
| 00:45 | One more silent fault of GCC | A value stored as `F32` is reused as if the store were exact | FND-041 |
| 00:47 | B1 merged | Equal to Tenstorrent's assembler for 137 instructions and the 1,188,144 of 10,914 kernels. GCC's assembly text gives the same linked bytes in 10,967 of 10,971, the other four differ by one branch each | [B1](../reports/B1.md) |
| 00:54 | Another hole in K1's design, found by B2 with `tt-lab`'s firmware | Clearing 128 bytes, or any short vector, stopped the compiler: it took the 32-lane type for a type of memory. Core code is now the same with and without the coprocessor | `scalar-code.ll` |
| 01:00 | First parts of B4 and B6 merged | Of 5,490 random programs with conditions none wrong, 541 refused. No missing wait in 1,500, in 490 of them with the pass off. Corrected: no such record, and refused programs count as failures | |
| 01:00 | B3's register work held back | A constant used as an old value, or at a join inside a condition, was loaded only in the lanes that were on | |
| 01:14 | A silent fault of ours, found by HW | Storing a programmable constant wrote nothing, because `SFPSTORE` of L12 to L15 means something else. No other instruction reads its operand from that field. Repaired | `constant-register-uses.ll` |
| 01:14 | A fault of GCC in the same program | It reads a constant after the program changed it | FND-042 |
| 01:42 | LLVM's own waits on the card, 72df6accc | 17 programs and 1,000 chains right. Without the waits 12 of 17 and 297 of 300 wrong, those that the checker names. Corrected: right in these programs only, FND-043 was a wrong wait | [HW on LLVM](../reports/hw/llvm.md) |
| 01:42 | A check that did not check | `run.py --ir --conditions` drew programs without conditions and said nothing. Three runs had counted as evidence. It is an error now, and one file is withdrawn | |
| 01:42 | V5 reported failures that were none | Three jobs of `recursive_tbd` replaced each other's files. Found by B5, repaired | |
| 01:50 | B5 merged, and B2 without its inlining limits | All but 19 programs of Inkling, Qwen and `recursive_tbd` link: 18 of Inkling's `glue_step` and `recursive_tbd`'s math need more registers. With B2's limits 47 of 470 did not link | [B5](../reports/B5.md) |
| 01:50 | LLVM links all programs of V5, b2df96cf6 | B3 follows each of a transpose's 8 results on its own. Corrected: 10,971 different programs, the other 43 are copies. Of `tt-lab`'s 17 programs 12 build | |
| 01:50 | V4b with every kernel from LLVM, simulator | 19 of 19 equal. V4a does not build yet: Tenstorrent's start-up code has C++ in a `naked` function | |
| 02:00 | V5 passes with `tt-lab`'s 17 too, 85e6ca596 | Size 1.07 of GCC's. Lower inlining limits only without the coprocessor. Corrected: 6 kernels did not load (FND-044) | |
| 02:00 | Two incidents with the model server, by HW's scripts | It ran under three minutes on a core that a hazard test had damaged and answered a test question wrongly. And it was away for four minutes. No user was connected in the first | [Incidents](../reports/hw/incidents.md) |
| 02:00 | Rule for the card | A program with a missing wait runs there only if GCC's build has the same one. V4b has 58, all from the kernel library's own text | |
| 02:04 | V2 with LLVM, all parts, first time, 85e6ca596 | 108 of 116 accepted or rejected as they say, 346 of 378 functions equal, 226 of 425 with other instruction counts. 16 of the 32 others do not link, none of six read closely was wrong | [V2 today](what-works.md#tenstorrents-compiler-tests) |
| 02:18 | First complete programs from LLVM on the card | 7 of V4b's, all five processors, equal. The gate refuses 1 of 95 kernels, softmax's trisc2 | |
| 02:18 | B6's second part merged, fe381a876 | 20,000 random programs without a missing wait around recordings. **Known fault:** a hand-written word that LLVM moves out of a loop is not recognised. The integrator had accepted that and withdrew it | [B6](../reports/B6.md) |
| 02:18 | T1's float arithmetic under conditions in LLVM IR | Two crashes and one cause of needless refusals in B3's work. No wrong lane | |
| 02:48 | V4b on the card | 18 of 19. In `where` a wait of LLVM's shifts the math program's macro schedule. The integrator had said that an unneeded wait does no harm, which was wrong | FND-043 |
| 02:48 | "All programs load" was not shown | V5's loader step stopped before the real loader refuses absolute jump tables. 6 of 10,971 were refused. Two passes withdrawn | FND-044 |
| 02:48 | B2's, B3's and B5's next parts merged, c7fa02af7 | Inline atomics, small sections, error lines without `-g`, lookups with single operands, naked functions. The kernel library's tests compile unmodified | |
| 02:58 | Silent wrong code on `tensix`, 4a33e0091 to c7fa02af7 | A lookup reads its operand too late. 1 of 6,000 random programs, and no check before the merge showed it. The card never used these compilers | FND-047 |
| 03:56 | bb30de700 released to HW, with both repairs | At 04:21: V4b 19 of 19 on the card, `where` 20 of 20 | FND-043 |
| 03:56 | A Tensix `NOP` as a wait | 30 pairs right in 2,000 tries each. At 04:16: all 30 wrong behind a late writer that is itself held back. The pass keeps `SFPNOP` | FND-051 |
| 03:56 | aeeb4e9eb: jump tables, limits, B4's proof, HW's reader | All 10,971 kernels pass tt-metal's loader. The checker reads calls through `t0` and jump tables, which hid up to 36,224 words of one program | FND-044 |
| 03:56 | C1 started before `phase3` | `lgamma`, part of the math program's speed and most differences of V3 wait for the merge rules | |
| 04:16 | A verdict against LLVM that was the test's fault | `cond_l6_d6_4551ebf03c97` (seed 5154): the check stopped after 64 readings, the right one was number 143. A used-up limit is a verdict of its own now | [T1](../reports/T1.md) |
| 04:16 | A form missing in the check | `ircond_l1_d6_0185603514ba` was "reference wrong", and GCC was right | |
| 04:16 | B3's last part merged, a4755ced3 | L11 to L14 used directly where nothing can have written them, operations of two branches not joined, lookups in groups. V4a `--quick`: 11 problems left of 34, all known | [B3](../reports/B3.md) |
| 04:16 | Four silent faults known in LLVM | A pushed `SFPSETCC` not seen, code moved across it (both B4), a byte stored into a record read as words (B2), a wait left out for a mode bit made at run time (B6). No real kernel known | FND-049, FND-052 |
| 04:17 | Two more silent faults of GCC | `x = x` in a loop, and a constant used before an `if`. No kernel of Inkling, Qwen or `recursive_tbd` shows the second: 1,886 math programs searched, not the unpack and pack programs | FND-048, FND-050 |
| 04:18 | First of the four repaired, 0d801a8c7 | 13 known answers, of which GCC gets 7 wrong. No byte of V5 changes | FND-049 |
| 04:26 | Second repaired | 5 programs of V5 and 7 of `tt-lab`'s change, none lacked a store | FND-052 |
| 04:26 | The one with moved code is more frequent than said | 61 of 200 programs written for it, not 2. `checks/v3/run.py` printed 15 failures and not that there were more. It does now | |
| 04:34 | B6's 20,000 programs were red, and the check was wrong | It judged number 321 of seed 4068064488 with two words at once. Earlier green runs of `checks/B6/fuzz.py`, before d92ebce, say nothing about stores whose word differs by path | [B6](../reports/B6.md) |
| 04:36 | B3's report merged, no `done/B3` | 48 of 30,000 programs that GCC builds are refused, none wrong | |
| 04:36 | B3's slip | A text search over `work/ref` showed three lines of GCC's source. None was used, and `gcctext.py` finds nothing | |
| 04:36 | A fifth silent fault in LLVM, on the card | Any instruction counted as the wait. Behind a held writer only a vector instruction or a `STALLWAIT` for the vector unit waits | FND-051 |
| 04:43 | Unrolling is not the cause of the refusals | Without it 57 of 30,000 are refused, not 48. The models' math programs would be 7 % smaller | [B3](../reports/B3.md) |
| 04:45 | B6's pass over blocks merged, 629fcf192 | The third of the five repaired. 4,000 new random programs without a missing wait, V4b 19 of 19 | |
| 04:45 | The checker reads `tt-lab`'s `batch_mtp` to the end | 11 words unread and not 26,337. V6 gives results and speed as two verdicts | |
| 04:46 | It does not read all of tt-metal's dispatch kernels | 22,440 words behind jump tables, 10,046 in LLVM's 80 programs. No `.ttinsn` in them, but an address from memory would not show. "0 certain findings" is about the parts read | |
| 04:50 | No loop becomes a `memcpy`, 7a7ab88a8 | tt-metal's print of `DEST` works. 475 kernels and `tt-lab`'s 17 programs keep their bytes. V4a `--quick` has one problem left, `lgamma` | |
| 04:51 | Why 48 of 30,000 are refused | 22: an order exists and is not found. 22: none, because the instructions are not GCC's. 4: the assignment fails. C1's branch builds 30, an exact search 5 more, splitting edges 2 | [B3](../reports/B3.md) |
| 05:04 | T1's checks tell more apart | A program with two answers of GCC's, a limit of readings, a listed fault. 0 of 1,427 planted wrong results accepted | [T1](../reports/T1.md) |
| 05:06 | HAZ-001 to HAZ-017 changed | The wait is one instruction of the vector unit, or `STALLWAIT` B8, C11. `dst_reg++` in plain SFPI code is no wait (D1) | FND-051 |
| 05:06 | `dst_reg++` as a wait in V5 | 0 of 5,658 programs from LLVM, 1 of 5,664 from GCC: `trisc1_pf`, 23 pairs, all by hand. Two kinds look harmless, others cannot be decided from the binary | |
| 05:13 | Plain SFPI code wrong on the card, GCC 7.94.0 and LLVM aeeb4e9eb | `dst_reg++` between a multiply-add and a rotation: 32 of 32 lanes in 2,000 of 2,000 tries | FND-053 |
| 05:14 | A hazard that no row named | A store held back by `SFPSWAP` or `SFPSHFT2` is passed by a matrix instruction. About 98 % of the lanes wrong. One `NOP` is enough behind a held `WRCFG` or `CFGSHIFTMASK` | HAZ-049, FND-054 |
| 05:14 | Lookups in a condition refused too often | 70 of about 1,000 LLVM IR programs that GCC builds, one with a single variable | |
| 05:42 | C1's merging pass merged, f90a1a081 | 1 of 10,000 programs with conditions merges differently, about 1 in 40 before. `recursive_tbd`'s math has 22 `SFPMOV`, 64 before, GCC 18. It crashed on 2 of 22,000 (seed 902704), repaired in 4db9f69db | [C1](../reports/C1.md) |
| 05:42 | `--ir` strict stays a count | About 20 of 4,000 programs differ for reasons that lie in the comparison, not in a rule | |

## 2026-12-28, 06:00 to 12:00

The results of the full runs and the speeds are in the first two tables.

| Time | What happened | Result | More |
|---|---|---|---|
| 06:27 | The session ended, about 06:00 | No memory was left: another project's training had 109 GB, files in `/tmp` 62 GB. Nothing committed was lost, the card was idle. `dev.sh` waits for free memory now, and the kernel ends our containers first | |
| 06:32 | B2 done, 399409c95, seed 902901 | All 12 steps. Zero-width bit-fields are ignored, as the calling convention and GCC do, against clang. GCC does not ignore arrays of length 0, against the convention. LLVM keeps to it. No code here is concerned | [B2](../reports/B2.md) |
| 06:48 | B4's three steps pass, 3d9d33f62 | 9,996 of 10,000 mask programs right, 4 refused (seed 903001). 0 of 3,004 pushed programs wrong, 567 refused, GCC 538 wrong (903002). The tag was taken away later | [B4](../reports/B4.md) |
| 06:48 | B6 found a missing wait with its random programs | HAZ-048 behind a pushed word that the pass cannot read. As old as the pass, and in no program of V5. Repaired in 26334d348 | [B6](../reports/B6.md) |
| 06:48 | `tools/export-patches.sh` writes one patch for each step of `tensix` | The packages' own series did not apply any more | |
| 07:06 | T1's programs with fixed registers merged | 26334d348, seeds 903202 to 903204: none wrong in 11,000, 212 refused, 195 of them a lookup in a condition. Four merge differently (MRG-017, -019, -020). **Older names and seeds mean other programs from here on**, except `mask_` | [T1](../reports/T1.md) |
| 07:22 | B3's exact order and lookups in conditions merged, d1744ba63 | No byte of code or data in V5 changes | [B3](../reports/B3.md) |
| 07:30 | 26334d348 cleared for the card | Judge over 5,658 programs of V5: no missing wait with a half of the compiler's. 46 pairs of unknown origin (HAZ-020, Inkling's `attn_prefill_kv_compute`) are in the source and in GCC's build. 43 of 20,752 waits spare (seeds 903401 to 903410) | |
| 07:30 | The merged checker hung in nine attention programs | Repaired in dece4f4. 305 programs finished before have the same result | |
| 07:40 | Unrolling decided: below `-O3` only if the code does not grow | GCC does the same, and rounds in one block have their instructions merged, which changes rounding | [C1](../reports/C1.md), second round |
| 07:40 | A fault since the first lane masks (B4) | `SFPENCC 3, 10` counted as "all lanes on" after `ROW_MASK` was set. All 8,034 writes of `LaneConfig` found in V5 are 0. Repaired in 587a783c0. On the card 4 of 4 programs right, GCC wrong in three | FND-057 |
| 07:54 | `recursive_tbd` with all 14 kernel programs from LLVM | 6 of 6 runs equal. The gate passed with a changed checker (1625354) whose proof was still running when the card started | [HW on LLVM](../reports/hw/llvm.md) |
| 07:54 | HAZ-049 merged, 46cab93ae | No program of V5 gets another `SFPNOP` | FND-054 |
| 07:55 | A hole in the checker | Instructions that are only recorded, with a play that it cannot read, were not judged and not counted. 284 programs of V5 have some, 3,226 instructions, all written by hand | [B6](../reports/B6.md) |
| 07:59 | C1's third round, 50,000 programs, 5db49ed92 | 49,951 equal, none merges differently, none of ours wrong, 48 refused, GCC wrong in one | [C1](../reports/C1.md), FND-055, FND-056 |
| 07:59 | B6's check on c44c93501 failed | Program 648 of seed 1501007355: the pass let an instruction that nobody can read end a wait. 26334d348 has the fault, no loaded byte of V5 changes with the repair (6c91832b8) | FND-051 |
| 08:19 | T1's pushed profiles merged | 0 of 6,001 wrong, 44 refused where GCC is right. A step can end OPEN, which never counts as passed | |
| 08:19 | -1.0 is not taken from L11 | GCC does, and gives 2.0 for `vFloat(-1.0f)` after a function set L11. LLVM's merging had the same fault. 141 of 10,971 programs of V5 change with the repair (277ea0b73), none in size | FND-058 |
| 08:31 | T1's whole check passes, seed 910401 | 46cab93ae on 11,000 programs, seeds 910402 to 910404: 0 wrong, 15 refused | |
| 08:31 | One of ten runs over the limit for spare waits | 11 of 1,758, seed 1893710159, with the old pass too. At 08:50 a larger sample: 19 of 9,213, none missing in 10,000 (seed 910701) | |
| 08:57 | B5's checks again on 587a783c0 | Its nine patches had been in for six hours. V4a `--quick` 1,687 passed, 262 failed, 304 skipped, as with GCC. V2: 383 of 394 functions agree, 234 of 441 counts differ | [B5](../reports/B5.md) |
| 09:03 | B6's pass judges recordings that nothing is seen to play, e79706929 | An error for a late result, a warning for five other rows. No program of V5 gets one | |
| 09:16 | S2's check had failed on `main` since MSK-071 | No example, and not part of the run after a merge. It is now | |
| 09:22 | `_Z3twov` of `synth-1-bh` differs from GCC on purpose | GCC stores the word that the program passes, LLVM builds its own from the address. No header or kernel of the four source trees passes anything but 0 | ISS-009 |
| 09:22 | T1's `--refusals` merged, a fault of GCC found | GCC stores 0 for 1 in 32 of 32 lanes at every level | FND-059 |
| 09:22 | LLVM with the headers of 7.67.0, compared by results for the first time | First 100 programs: no fault of ours. At 10:24, e79706929, seed 78050: 0 of 9,002 wrong, GCC 48 by listed faults, LLVM refuses 32, GCC 29 of the same | [T1](../reports/T1.md) |
| 09:35 | LLVM keeps MRG-007 with the headers of 7.67.0 | GCC 7.67.0 multiplies, so a zero, a tiny value or a NaN has other bits. No cached program of the models does it (5,655 searched). **If a sign-off run differs with a new `* -1.0f`, look here first** | [Merging](../spec/merging.md) |
| 09:35 | C1's V3, 50,000 programs, 587a783c0 with the L11 repair | 49,954 agree, 45 refused, 1 where the generator misses a permitted merge (`cond_l8_d6_9f6450faba54`). No program of Inkling or Qwen has FND-056, read in GCC's dumps for all 5,655 | Seed 1798447836 |
| 09:36 | T1's whole check, seed 911501, e79706929 | All 12 steps. Two more runs of 4,000 each: 0 wrong, 14 refused, so their records say "fail" | |
| 09:36 | HW's checker and gate merged, ea5fb19 | A pair on a way that nobody has shown is "possible" and counted apart. `macro.py` needs 62 CPU seconds, 650 before, for the same 1,809 reports | |
| 09:47 | **A silent fault of ours, found on the card** | `sfpshft2_subvec_copy4` and `_shfl1_copy4` had their operands in L0 to L3. The spec's sentence was wrong, its measured example below was right. No caller in the four source trees. Repaired in 9231e7c36, right on the card at 10:03 | `skeleton/groups.ll` |
| 09:47 | Why no check saw it | The spec's examples compared GCC's text only. New `checks/v3/builtins.py`: 157 programs of 109 builtins, 105 equal, 0 different, 52 that the simulator cannot compare. 19 builtins have no program | |
| 09:47 | B3's second part merged, d1996d1b3 | 30 more of 36,492 programs build, none fewer. 19 of 30,000 still refused | [B3](../reports/B3.md) |
| 09:53 | A fault of GCC 7.67.0 alone | Integer `a <= b` inside a condition turns lanes on again, at 10:24 also `v_and (a <= b)` (MSK-034). None of the models' 5,655 programs has either | FND-060 |
| 09:58 | V2 from `main`: `tensix/dyn-bh` refused, 9231e7c36 | Four values change places between fixed registers and a group: GCC builds all 24 orders, LLVM one, e79706929 another one. V2 is part of every full run from now on | |
| 09:58 | HW merged | V6 says "not judged" if GCC's own runs lie more than 2 % apart. V2 judges the four functions of FND-035 against GCC's code with the fault repaired: all agree | |
| 10:03 | **A second silent fault of ours, on the card** | `sfpload_lv` with modes 14 and 15 lost the half that it must keep. No caller in SFPI or the kernel library. Repaired in 7fb40750f. `half_load.cc`: 64 lanes wrong before, none after | `mask/half-load.ll` |
| 10:03 | The other differences of the 52 builtins on the card | GCC wrong in the four of FND-035, `sfplz` mode 10 and `sfpwriteconfig_i` register 15. `sfpgt` and `sfple` modes 2 and 3 turn all lanes on. `sfparecip_lv` mode 1 reads L0, both right. Random rounding differs between GCC's runs too | [HW on LLVM](../reports/hw/llvm.md) |
| 10:29 | B5's third item merged, dcbb08971 | Reads of vectors that were never set are found after inlining. `-Wtensix-unused-operand` is new, and V5 and V4a have no such place | [B5](../reports/B5.md) |
| 10:29 | Accepted: clang takes what GCC refuses | A class of one vector copied in memory, `memcpy` from an unset vector, a read of `malloc`ed memory. A vector in memory has no meaning here, and an error would be better | [B5](../reports/B5.md) |
| 10:29 | HAZ-083 in matrix multiply was a false alarm | The way is impossible for all 8 cases of the arguments. `RDCFG` before `ADDDMAREG` stays certain, in Tenstorrent's own code | [B6](../reports/B6.md) |
| 10:41 | 7fb40750f on the card, seeds 1 to 4 | 21 of 21 of V3's programs | |
| 10:41 | Judge over V5, checker 1a390a1 | LLVM's 5,658: no wait missing in the compiler's code, 1,170 pairs in recordings that nothing is seen to play, all by hand. GCC's 5,664: 824 possible in the compiler's code, in two kernels | |
| 10:46 | A fault of GCC 7.76.0 alone | The minus of an integer constant is lost, at 12:10 also `5 < 0x7fff` is false. `tt-lab` writes its vector instructions with its own tool, so it cannot have it | FND-062 |
| 10:46 | 7fb40750f against 7.67.0 and 7.76.0, seed 78051 | 0 wrong of 15,004 judged so far | [T1](../reports/T1.md) |
| 10:50 | B3's third part merged, 30ee8280d | All 24 orders of `sfpshft2_subvec_copy4` build. The expectation of `member` in `fixed-operand-reused.mir` was "no assignment", and the integrator agreed to change it. 12 of 30,000 programs left | [B3](../reports/B3.md) |
| 11:03 | B6's last change to the checker merged | What is issued only behind the shorter of two recordings is never certain. Limits: an unknown inner count of a MOP is taken as three or more, `mop_sync` is not seen if its address comes from a variable | [B6](../reports/B6.md) |
| 11:15 | B5's check "Alone" could not pass, corrected by the integrator | With `--ir` clang stops before the back end, where the errors of 8 tests come from. V2 counts these apart and also runs down to objects: 116 of 116 | |
| 11:18 | B5 verified, d814b8df6 | The tag was taken away later | |
| 11:18 | `tt-lab`'s firmware judged with LLVM for the first time | 83 pairs in `trisc1_pf` counted as the compiler's, for lack of line numbers. At 11:42: a second build with `-g` shows that all are the programmer's. The three certain HAZ-014 cannot lose anything | [B6](../reports/B6.md) |
| 11:22 | C1's load latency merged, 701328bdd | 8 cycles for a load that can reach L1, 2 before. In C1's model the reader needs 8,338 cycles a task, 8,559 before, GCC 8,397. Known loss, estimated: 194 of 11,808 functions slower, two of `tt-lab`'s by 4.7 % | [C1](../reports/C1.md) |
| 11:34 | **Silent wrong code with fixed registers**, found by T1's `--lregs` | 36 of 12,000 wrong, 5 crashes. Two causes: code moved between `sfpwritelreg` and its reader, and a register free until it is read. The full runs never wrote such a register. No kernel found wrong in 2,834 returns | [B3](../reports/B3.md), ISS-001 |
| 11:42 | `-g` changes LLVM's code in two `brisc` programs | Repaired at 14:32 (e0cb24eee): the same code for all 10,988 | FND-064 |
| 11:42 | Not started: a checker that compares conditions and follows constants into calls | It would free most HAZ-100 variants of V4a, but a mistake there would hide real missing waits. The gate goes on refusing | |
| 11:48 | B6's checks pass, d475164af | No missing wait in V5 is the compiler's. `done/B6` waited for HAZ-070 in 10 variants of `matmul_face_compressed`. See ISS-013 for what the checker had not judged | |

## 2026-12-28, 12:00 and later

| Time | What happened | Result | More |
|---|---|---|---|
| 12:01 | V4a took a program that does not build for a test that fails with GCC too | d475164af fails with 8 tests of `test_topk_xl`, whose math program is up to 2,216 bytes too large. In 8 of `test_topk_xl_split` GCC's does not fit. Earlier passes said nothing about this. V4a `--quick` joins the full run | |
| 12:01 | A wait of ours can get into a recording through a call (B6) | Wrong code without a message. No program of V4a or V5 does it. An error since fd202c712 (13:49) | FND-063 |
| 12:10 | T1's second part merged | Old headers with their own GCC, loads of one half, `--cregs`, `--lregs`. 27,000 programs with old headers: LLVM 0 wrong, GCC 106 by listed faults, LLVM refuses 4 that GCC builds | [T1](../reports/T1.md), part 5: what is never drawn |
| 12:38 | HW's branch merged | The gate refuses if a MOP, a REPLAY or a call stands between the halves of a pair. V4a on the card, d814b8df6: 972 of 1,262 variants ran, none wrong, 248 refused, 4 do not build, 38 not reached | [Record](what-works.md#shown-without-a-comparison), FND-061 |
| 12:38 | What a kernel may rely on with fixed registers | Written down in six points. 317 of V5's 5,658 compute programs write L0 to L7 by hand between SFPI operations, and no random program of ours did | [Interfaces](../spec/interfaces.md), section 8 |
| 12:38 | T1's check, d475164af: 16 of 17 steps | The failed one has GCC on both sides and demands a form that GCC refuses nearly always | |
| 12:47 | `topk_xl` fits, 8,960 to 9,876 bytes, smaller than GCC's | clang had ignored `#pragma GCC optimize`. No program of V5 changes. A size limit for large functions was built and stays out | [C2's brief](../packages/C2.md) |
| 12:47 | An abort in `matmul_face_compressed`, 9231e7c36 | From our own check of `if` conditions, which looked into templates. The check is gone, two tests hold it | |
| 13:31 | Raw code between SFPI, first sort, d814b8df6 | Of 1,505 programs 142 wrong and 133 refused. GCC is wrong in 73 of the 142. Real kernels need points 1 to 3. Decided: `sfpreadlreg` with an unused result reserves nothing, `in_use()` does | [Interfaces](../spec/interfaces.md), section 8 |
| 13:46 | All of V4a with LLVM for the first time, 87a2c4fa2 | 125,325 pass, none wrong, **129 do not build**: 64 `Cos`, 64 `test_matmul_custom`, 1 of `test_fused`. "No kernel of the library is refused", said before, was wrong | |
| 13:46 | Speed measured with a limit of processors | With `--cpus 32` Inkling's 16 users got 50 to 85 tokens a second, with 32 processors of its own 264 to 276. **Speeds of V7 and V8 from before are not usable**, the answers are | [Baseline](../reports/hw/baseline.md) |
| 13:46 | `numpy` started a thread for each of 256 processors | `dev.sh` sets one: 15 % less processor time, same results | |
| 13:49 | Hand-written recordings are followed into called functions, fd202c712 | A wait of ours in there is an error, a chosen vector instruction a warning. Neither appears in V5, V4b or V4a `--quick`. The warning about an unknown `MOP` is gone: false in 17 of 17 places | [User guide](user-guide.md#what-the-compiler-does-not-see) |
| 13:59 | The checker finishes `tt-lab`'s two `batch_mtp` programs | 167 s each, before not in 45 minutes. 1,041,191 findings of V5 and V4a stay the same in every field | |
| 14:06 | B3's repair for fixed registers merged, 4c000760d | `--lregs` 0 of 12,002 wrong, 36 before. **`--raw` 82 of 4,512 still wrong**, from two causes. No compiler goes to the card before that is repaired. 48 programs of V5 differ, all right before too | [B3](../reports/B3.md), ISS-001 |
| 14:06 | Unrolling at `-O3` gets narrower (C1, accepted) | Only loops with an instruction on vectors. It waits for a run on the card: `recursive_tbd`'s unpack executes 670 instead of 589 RISC-V instructions a tile | ISS-005 |
| 14:32 | One program merges a sum and its change of sign across a branch, GCC does not | Older than rel13. C1 looks at it | |
| 15:07 | `--raw` and `--raw kernel` merged | In 1 of 938 stretches of raw code in real kernels a value lives across it, in `--raw` in 89 %. e0cb24eee: `--raw kernel` 0 of 3,000 wrong, `--raw` 40 of 3,004 wrong and 778 refused | [T1](../reports/T1.md) |
| 15:10 | `Cos` with 32 bit in `Dst` builds, 2327fc593 | -1.0 comes from L10 with the sign bit, L11 is still not trusted. 208 of 208 programs the same on the simulator. `recursive_tbd`'s math is 32 bytes smaller | MRG-027 |
| 15:48 | `sfpi/clobber` is a new failure since rel13 | A constant moves behind `in_use()` into the reserved register. A hold ended at any operation, a store too. At 16:02 the rule is stronger: until an operation with a vector as its result. 0 of 10,988 programs change (B3) | ISS-002 |
| 16:13 | **Refusals have no acceptable rate** (the user) | Each program that GCC builds right and LLVM refuses is a failure. 294 of 3,002 beside raw code (seed 1798471566, 96edade68b2a), 5 of 3,001 in real sizes. `--refusals` is out of the checks | ISS-003 |
| 16:20 | HW's gate rules merged | `test_gate.py` 130 of 130 with GCC and LLVM 2327fc593. For Inkling the gate refuses 26 of the 304 programs refused before, 9 only because a single link does not see the other two programs | |
| 16:20 | V1 with 2327fc593 | Passes: 137 instructions, 126,011 words, seed 913802. The full run had left V1 out, it is in now | |
| 16:20 | The user asked for an accounting | A page of its own, which went into the [plan](../PLAN.md), the findings and these rows the same day. `tensix` was at 2327fc593: 219 commits, 139 merges, 60,749 lines added, 109 removed | FND-065 to FND-068 |
| 16:20 | Weak control: shared registers were repaired case by case | The rules were made exact only while the repairs went on. So no merge of B3 before rules, code and T1's forms cover the same list | [Plan](../PLAN.md#what-finishes-this-stage), item 1 |
| 16:20 | Weak control: `done/` stayed set when a check failed later | The tag is taken away now, and set again only with a check that passes | [Plan](../PLAN.md#repositories-and-commits) |
| 16:20 | Weak control: many compilers, 25 in the list in two days | One merge round, then one full run, then one frozen compiler for the card | [Plan](../PLAN.md#what-finishes-this-stage), item 5 |
| 16:20 | Weak control: side work grew | Nothing is started that is not in the plan for this stage | [Plan](../PLAN.md#what-finishes-this-stage) |
| 16:20 | Weak control: refused programs that GCC gets wrong too were left out of the tables | They have a column of their own, "neither" | [Testing](testing.md#how-it-is-scored) |
| 16:22 | T1's two faults in B3's branch repaired, 673412449 | 0 wrong in 9,006 programs, 778 refused where GCC is right (B3). The check behind the allocator cannot see a rule read wrongly, so the merge asks for a table of code and test for each rule | [B3](../reports/B3.md) |
| 16:26 | V2 names new failures itself | The summary had left out that 232 or 233 of 441 functions have another number of instructions than GCC's | [What works](what-works.md#tenstorrents-compiler-tests) |
| 16:47 | An independent assessment | Its worst point was known (ISS-001). New: a vector value across a call is refused (ISS-004). The full run's script was not in git, only LLVM's RISC-V tests ran, refused programs were left out of tables | [Report](../reports/assessment-2026-12-28.md) |
| 16:47 | One standard for tests (the user) | A first run found `checks/hazards/test_gp.py` in no run, `checks/B4/pushed.py` passing with 21 of 104 refused, and the card's library test counting "it ran" as right | [Testing](testing.md) |
| 16:47 | Tags taken away | `done/B4` (971de78c6, LLVM 8fdbcee9c), `done/B5` (c167e424f, d814b8df6), `done/T1` (8b5bf9f60, db8838093) | |
| 16:58 | Hand-written recordings, repaired in B3's branch, 4740899c5946, not merged | **2327fc593 can put its own move into a recording of the program's**, and takes `TTI_MOP` and a playing `TTI_REPLAY`, as words, for touching no register. Found by B5 and by B3's table | ISS-001 |
| 16:58 | The list of issues had a wrong cause (D1) | 64 of the 65 library tests that do not build are `test_matmul_custom_throttle`, not `groupnorm`. `checks/B4/pushed.py` called every refused program ours, and GCC gets 270 of 436 wrong too | ISS-012, ISS-005 |
| 17:35 | Three faults of the wait checker (B6, repair on `pkg/B6-c`) | Nothing judged behind a call to an unknown address, a recording overrun, recordings left out of `test_ways.py`. The first concerns 26 real programs, 25 without any Tensix instruction, and 8 of V4a. `kernels.py` skipped `tt-lab`'s `brisc` silently | ISS-013 |
| 17:42 | GCC and LLVM side by side, and a form for pages (the user) | The comparison is generated from the records. Its first version said 0 wrong random programs, from records of a branch: it was 60. The page of its own was one too many and is gone | [What works](what-works.md), [Standard](STANDARD.md#form-of-a-page) |
