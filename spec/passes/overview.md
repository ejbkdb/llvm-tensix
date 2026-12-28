# GCC's passes for Tensix, their order and their switches

What SFPI 7.94.0 (GCC 15.1.0, commit `386042cb60bc`) runs for `-mcpu=tt-bh-tensix`. One page per pass.

| About these pages | |
|---|---|
| IDs, sources and confidence | as in [`masks.md`](../masks.md) |
| Source files | in `gcc/config/riscv/tt/` |
| Examples | `./dev.sh S2 check` runs every one again |
| First line of an example | names it and gives extra flags. `/off` is the same program without the pass |
| `out=tree:a-b` | shows GCC's intermediate code: lines with `-` are there after pass a and gone after pass b, lines with `+` are new |
| Names in intermediate code | Builtins stand there without `__builtin_rvtt_`, `ib` is `instrn_buffer`, `0B` is a null pointer |
| The older compiler that builds Inkling | [SFPI 7.67.0](sfpi-7.67.md) |

## PAS-order Order

| # | GCC's name | Page | Purpose |
|---|---|---|---|
| | *inlining, early cleaning* | | |
| T1 | `rvtt_check_early` | [check_early](check_early.md) | errors: modes, values never set, calls |
| T2 | `rvtt_immvar_expand` | [immvar_expand](immvar_expand.md) | one builtin for one instruction |
| T3 | `rvtt_synth_split` | [synth_split](synth_split.md) | instructions built at run time |
| | *general optimisers, with loop unrolling* | | |
| T4 | `rvtt_iptr_anull` | [iptr_anull](iptr_anull.md) | in the middle of these: immediates that became constant |
| | *rest of the general optimisers* | | |
| T5 | `rvtt_check_late` | [check_late](check_late.md) | errors: ranges, memory |
| T6 | `rvtt_immload_shorten` | [immload_shorten](immload_shorten.md) | shorter constant loads |
| T7 | `rvtt_noval_elide` | [noval_elide](noval_elide.md) | variables without a value |
| T8 | `rvtt_synth_cse` | [synth_cse](synth_cse.md) | joined run-time instructions |
| T9 | `rvtt_dce` | [dce](dce.md) | dead vector code; GCC's own dead code pass follows |
| T10 | `rvtt_synth_renumber` | [synth_renumber](synth_renumber.md) | own opcode for each |
| T11 | `rvtt_vif` | [vif](vif.md) | conditions to mask instructions |
| T12 | `rvtt_immload_combine` | [immload_combine](immload_combine.md) | constants into instructions |
| T13 | `rvtt_live` | [live](live.md) | old lane values |
| T14 | `rvtt_cc` | [cc](cc.md) | fewer pushes and pops |
| T15 | `rvtt_combine` | [combine](combine.md) | merging, see [`merging.md`](../merging.md) |
| T16 | `rvtt_schedule` | [schedule](schedule.md) | stored value instead of a load |
| T17 | `rvtt_unspec_prop` | [unspec_prop](unspec_prop.md) | constant registers near their users |
| | *expansion to RTL* | | |
| R1 | `rvtt_unspec_prop` | [rtl-unspec_prop](rtl-unspec_prop.md) | constant registers as operands |
| R2 | `rvtt_fix_ebreak` | [fix_ebreak](fix_ebreak.md) | `nop` after `ebreak` |
| R3 | `rvtt_rmext` | [rmext](rmext.md) | scalar extensions |
| | *first scheduler, register allocation* | | |
| R4 | `rvtt_synth_opcode` | [synth_opcode](synth_opcode.md) | opcode of run-time instructions |
| R5 | `rvtt_schedule` | [rtl-schedule](rtl-schedule.md) | `SFPNOP` |
| | *second scheduler* | | |
| R6 | `rvtt_replay` | [replay](replay.md) | record and play |
| R7 | `rvtt_hll` | [hll](hll.md) | slow scalar loads, off by default |

T are tree passes, R are RTL passes. GCC has three more that do nothing on Blackhole: `rvtt_attrib` and `rvtt_fix_raw` (Wormhole) and
`rvtt_fix_rocc` (Quasar).

| Order that matters for the result | Why |
|---|---|
| T12 after T11 | |
| T13 before T15 | merging looks at old lane values |
| R5 before the second scheduler | that one does not pull an `SFPNOP` away |

*Source:* GCC file `rvtt-passes.def`; GCC's `-fdump-passes`. *Confidence:* measured. The three reasons are inferred. Example: none, each page has its own.

## PAS-disable Turning off one pass

`-fdisable-tree-<name>` for T passes and `-fdisable-rtl-<name>` for R passes, with GCC's name from the table. `rvtt_schedule` and `rvtt_unspec_prop`
exist twice, so tree and RTL must match. GCC prints a note, `disable pass`, for each. Use `-O2`, `-O3` or `-Os`. `-fdump-tree-<name>`
writes the code after a T pass to a file.

```cpp PAS-disable -fdisable-tree-rvtt_combine -fdisable-tree-rvtt_live -fdisable-tree-rvtt_cc
vFloat a = dst_reg[0], r = 0.0f;
v_if (a < 0.0f) { r = a * a + 1.0f; } v_endif;
dst_reg[1] = r;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPPUSHC 0
SFPGT L9, L0, 0, 1
SFPMUL L0, L0, L0, 0
SFPADD L0, L0, L10, 0
SFPMOV L1, L9, 2
SFPMOV L1, L0, 0 # LV:L1
SFPPOPC 0
SFPSTORE L1, 2, 0, 7
```

What happens without each pass. We compiled 43 programs (the 20 of check V3 and 23 of `checks/S2/sim`) with the pass off and compared the results
on the simulator with those of plain GCC:

| Pass off | Programs | |
|---|---|---|
| T2, T11 | do not build | needed for conditions and constants |
| T3, R4 | the 43 build no instruction at run time. `checks/S2/sim/run_time.cc`, which does, crashes GCC without T3 and runs word 0 without R4. It agrees without T4, T8, T10 | needed for run-time values |
| R1 | 41 agree, 2 do not build | groups of vectors |
| T13 | 41 agree, 2 run out of registers | |
| T14 | 41 agree, 2 overflow the mask stack | |
| T6, T15 | several differ | rules that change bits, `merging.md` |
| T1, T3, T4, T5, T7, T8, T9, T10, T12, T16, T17, R2, R3, R5, R6 | all 43 agree | the simulator does not model the waits of R5 |

So a stage of LLVM can be compared with GCC with all later passes off, in this order: conditions (all of T12 to T16, R5, R6 off), then T12, T13,
T14, T15, T16, R6. Passes T2, T3, T11, R1 and R4 stay on always.

*Source:* our runs, seed 1; the example. *Confidence:* measured.

## PAS-switches Switches of the Tensix port

| Switch | Default | Effect | What remains when off |
|---|---|---|---|
| `-mtt-tensix-optimize-cc` | on | T14 | `SFPPUSHC` and `SFPPOPC` at every level |
| `-mtt-tensix-optimize-combine` | on | **none**. GCC never reads it. | everything, multiply-add too. Use `-fdisable-tree-rvtt_combine` |
| `-mtt-tensix-optimize-dce` | on | T9 | GCC's own dead code pass, which leaves vector builtins alone |
| `-mtt-tensix-optimize-replay` | on | R6 | recordings that the program makes itself |
| `-mtt-tensix-replay-buffer-size=n` | 32 | R6 uses slots 0 to n-1, n from 1 to 32 | |
| `-mtt-fix-whbhebreak` | on for `tt-bh` and `tt-bh-tensix` | R2 | tt-metal turns it off for assertions |
| `-mtt-optimize-extend` | on above `-O0` | R3 | |
| `-mtt-optimize-hll` | off | R7 | GCC's schedulers, which know the same latencies |
| `-mtt-fix-whraw`, `-mtt-fix-whfence`, `-mtt-fix-qsrreplay`, `-mtt-fix-qsrrocc` | off on Blackhole | other chips | |

The negative form is `-mno-tt-...`. There is no switch for T13, T15 or T16.

```cpp PAS-switches -mno-tt-tensix-optimize-cc -mno-tt-tensix-optimize-combine -mno-tt-tensix-optimize-dce -mno-tt-tensix-optimize-replay
vFloat a = dst_reg[0], r = 0.0f, dead = a * 3.0f;
v_if (a < 0.0f) { r = a * a + 1.0f; } v_endif;
dst_reg[1] = r;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPMOV L1, L0, 2
SFPMULI L1, 16448, 0
SFPPUSHC 0
SFPGT L9, L0, 0, 1
SFPMOV L1, L9, 2
SFPMAD L1, L0, L0, L10, 0 # LV:L1
SFPPOPC 0
SFPSTORE L1, 2, 0, 7
```

*Source:* GCC files `../riscv.opt`, `../riscv.cc`; the example. *Confidence:* measured.

## PAS-live_on What turns `rvtt_live` and `rvtt_cc` on

T11 does. It runs for every function and notes whether all conditions could be lowered. If so, and also if there are none, T13 and T14 run.
`-fdump-passes` shows them as off for every program, because it prints its list before T11 has run for the first time.

```cpp PAS-live_on out=tree:rvtt_immload_combine-rvtt_live
vInt a = dst_reg[0], s = 1;
s = a + 2;
dst_reg[2] = s;
```
```text
- _5 = sfploadi (0B, 1, 0, 0, 2);
- _2 = sfpassign_lv (_5, _4);
- sfpstore (0B, _2, 4, 0, 0, 4, 7);
+ sfploadi (0B, 1, 0, 0, 2);
+ sfpstore (0B, _4, 4, 0, 0, 4, 7);
```

*Source:* GCC files `gimple-rvtt-pred.cc`, `gimple-rvtt-live.cc`, `gimple-rvtt-cc.cc`; the example, a program without conditions in which T13 removes an old value. *Confidence:* measured.

## PAS-general General switches that change vector code

| Switch | Effect |
|---|---|
| `-O0` | Vector code does not build. |
| `-O1`, `-Os`, `-O2`, `-O3` | All Tensix passes run at each. They see different code because of inlining and unrolling. Long `v_elseif` chains crash below `-O3` (MSK-064). |
| `-fsigned-zeros`, `-ffinite-math-only` | Decide rules MRG-004, -009 and -010. tt-metal uses `-ffast-math -fno-finite-math-only -fsigned-zeros -fno-associative-math`, so they are off. |
| `-ffp-contract=off` | No effect on vector code (MRG-110). |
| `-fno-schedule-insns`, `-fno-schedule-insns2` | Vector instructions stay in source order. |

tt-metal compiles compute kernels with `-O3` and the rest with `-Os`.

```cpp PAS-general -O0 out=err
vInt a = dst_reg[0];
dst_reg[1] = a;
```
```text
sfpi_funcs.h: error: cannot return sfpu type (missing 'sfpi_inline'?)
```

*Source:* our runs; tt-metal's build files; the example. *Confidence:* measured.

## PAS-cpu The two processor names

| | `-mcpu=tt-bh` | `-mcpu=tt-bh-tensix` |
|---|---|---|
| Is | `rv32im_zaamo_zba_zbb_xttzbkb`, for the data movement cores | the same with `xtttensixbh`, the vector unit |
| Passes | R2, R3 and R7 | all |
| Defines, as 1000000 | `__riscv_xttzbkb` | also `__riscv_xtttensixbh` |
| Tensix builtins | none | yes |
| ABI | `ilp32` | `ilp32` |

GCC's scheduler assumes one instruction per cycle, and these latencies. They are GCC's assumption, not what the chip takes: for that, and for LLVM's numbers, see PAS-cpu_2. The pass PAS-hll has a number of its own.

| Instruction | Cycles |
|---|---|
| Load through a `rvtt_l1_ptr` pointer | 12 |
| Load through `rvtt_reg_ptr` | 4 |
| Other loads | 2 |
| Multiplication | 2 |
| Division | 20 |

```cpp PAS-cpu
#if __riscv_xtttensixbh != 1000000 || __riscv_xttzbkb != 1000000
#error
#endif
unsigned f(unsigned a, unsigned b) { return a * b; }
```
```asm
mul a0,a0,a1
```

*Source:* GCC files `../riscv-cores.def`, `rvtt-tune.md`, `../riscv.cc`; `-dM`; the example. *Confidence:* measured, the latencies documented in GCC's tables.

## PAS-cpu_2 How long a load takes in LLVM

Not GCC's rule. GCC takes 12 cycles for a load through a `rvtt_l1_ptr` pointer and 2 for one without that mark (PAS-cpu), and most pointers of a program lose the mark
or never had it.

LLVM looks at what the load can reach, and what is not known to be somewhere else counts as L1:

| What the load can reach | Cycles that LLVM takes | Cycles that the document gives |
|---|---|---|
| Stack, constants, global variables without a section of their own, `0xFFB00000` to `0xFFB01FFF` | 2 | 2 |
| PCBufs, TTSync, semaphores, mailboxes: `0xFFE80000` to `0xFFEAFFFF`, `0xFFEC0000` to `0xFFEC3FFF` | 3 | at least 3 |
| Registers of the scalar unit, configuration of the coprocessor, TDMA-RISC: `0xFFE00000` to `0xFFE00FFF`, `0xFFEF0000` to `0xFFEFFFFF`, `0xFFB11000` to `0xFFB11FFF` | 4 | at least 4 |
| Tile control and status, interrupts, NoC 0, NoC 1, NoC overlay: `0xFFB12000` to `0xFFB13FFF`, `0xFFB20000` to `0xFFB7FFFF` | 7 | at least 7 |
| L1, and every pointer of which nothing is known | 8 | at least 8, or 2 if the 64 bytes of cache in front of it hold the word |
| Atomic instructions, which work in L1 only | 12 | at least 12 |

A register of the chip counts as one only if its address, or the start of its region, is a number in the program.

The document gives least values, and LLVM takes those: how long an access waits for others is not known when a program is built.

Only the distance between a load and its use changes. The order of loads and stores, and so of `volatile` accesses, does not.

Example: none. The examples of this folder show GCC's output, and this rule is LLVM's alone. Its test is `scalar/load-latency.ll`.

That L1 needs more than the 2 of before is measured: with 8, the reader of `recursive_tbd` takes 5.265 million cycles a frame, with 2 it takes 5.351
(HW, one run each, a trial on LLVM 9231e7c36).

*Source:* `BabyRISCV/README.md` of the instruction documents, table of load latencies and address map for Blackhole. *Confidence:* documented; that 8 is the best number, inferred.
