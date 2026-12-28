# The compiler's passes

What the port adds to LLVM's code generation, in the order in which it runs. The larger passes have a page of their own.

| | |
|---|---|
| Files | `llvm/lib/Target/RISCV/` of the LLVM tree. [`patches/`](../../patches) holds the port as patches on [the commit that LLVM starts from](../decisions/ADR-001-riscv-target.md) |
| State | The pages were compared with the code at LLVM 2327fc593. Where they differ, the code is right and the page is a fault |
| Not merged yet, and will change this page | Unrolling at `-O3` only of loops with instructions on vectors (`pkg/C1`, ISS-005) |

## The idea

| Fact about the chip | What the port does |
|---|---|
| A vector instruction writes only the lanes whose bit in the lane mask is on | Each one *reads* the mask, each step of a condition *writes* it, and LLVM keeps them in order by itself ([ADR-003](../decisions/ADR-003-mask-register.md)) |
| The old content of a register can matter in the lanes that are off | It is an operand of the instruction, not a side effect |
| There are eight vector registers and no way to put one in memory | A program that needs more is a compile error ([ADR-007](../decisions/ADR-007-no-spilling.md)) |
| The chip needs waits | They come last, when nothing moves any more |
| A merged multiply and add rounds once, two instructions round twice | Instructions are merged where GCC merges them, in its order ([Combine](combine.md)) |

## Order

| | When | Pass | Runs at `-O0` | State |
|---|---|---|---|---|
| 0 | Start of the optimiser | `RISCVTensixUnset.cpp` finds vectors, and addresses of accesses, that were never set, also through inlined functions. It changes nothing, and runs only if clang left a note that the module may have one (PAS-check_early_2) | yes | in use |
| 1 | Start of the optimiser | [Pin](pin.md), first run | yes | in use |
| | | LLVM's own optimiser. It leaves vector operations where they are ([ADR-016](../decisions/ADR-016-optimiser-leaves-vector-code.md)) | | |
| 2 | Start of code generation | [Pin](pin.md), second run | yes | in use |
| 3 | | [Conditions](conditions.md) | yes | in use |
| 4 | | [Constants](#passes-that-do-nothing-yet) | no | **empty** |
| 5 | | [Lanes](lanes.md) | yes | in use |
| 6 | | [MaskCleanup](#passes-that-do-nothing-yet) | no | **empty** |
| 7 | | [MulAdd](#passes-that-do-nothing-yet) | no | **empty**, its work is in Combine |
| 8 | | [Combine](combine.md) | no | in use |
| 9 | | [LoadReuse](#passes-that-do-nothing-yet) | no | **empty** |
| | | LLVM's instruction selection | | |
| 10 | End of the machine code optimisation | [Extend](#small-passes) | no | in use |
| 11 | Before register allocation | [Scheduler](scheduler.md) | no | in use |
| | | LLVM's register allocation | | |
| 12 | After register allocation | [RuntimeWords](#small-passes) | yes | in use |
| 13 | Near the end | [Ebreak](#small-passes) | yes | in use |
| 14 | | [Hazards](hazards.md) | yes | in use, silent in five places |
| 15 | | [Replay](#passes-that-do-nothing-yet) | no | **empty** |

| About the order | |
|---|---|
| Set in | `RISCVTargetMachine.cpp`, and once more in `RISCVCodeGenPassBuilder.cpp` for LLVM's new pass manager |
| **Only the first is usable** | With `llc -enable-new-pm` the second run of Pin does not know that it is the last, and a program with a vector constant stops with "Cannot select". clang and `llc` use the first unless told otherwise |
| CPUs | Extend and Ebreak serve `tt-bh` and `tt-bh-tensix`. All others do nothing without the coprocessor (`xtttensixbh`, part of `tt-bh-tensix`) |
| Behind pass 15 | A few passes of LLVM's own, for branches, shorter instructions and shared code. The one that takes repeated code out into functions refuses Tensix instructions (`RISCVInstrInfo.cpp`, MSK-002) |

## Small passes

| | Extend | RuntimeWords | Ebreak |
|---|---|---|---|
| File | `RISCVTensixExtend.cpp` | `RISCVTensixRuntimeWords.cpp` | `RISCVTensixEbreak.cpp` |
| Does | In a loop that compares two 16-bit numbers, extends the one that does not change before the loop | Finishes an instruction word whose immediate is known only when the program runs: adds the numbers of the registers and the store that pushes it | Puts eight `nop` after inline assembly whose whole text is `ebreak` |
| Why | Kernels wait for a circular buffer in such a loop. One cycle less in each turn, by count, not timed on the card | The program has to build the 32-bit word itself. Selection has already moved the immediate to its place | A fault of the RISC-V core, which GCC works around too |
| Relies on | The bit instructions of Blackhole (`zext.h`) | Registers being final | The feature `tt-fix-whbhebreak` |
| May not | Touch a loop in which both numbers change | Hide what the store does. It carries the vector registers and state as operands, so that [Hazards](hazards.md) sees them | |
| Leaves out | GCC's pass of this name *removes* extensions. LLVM leaves almost none, for the reasons in the file | A saving of GCC's, which uses one word for several instructions | Other text around the `ebreak`, and `__builtin_trap()`, as GCC does |
| IDs | PAS-rmext, PAS-rmext_2, PAS-rmext_3 | PAS-synth_split, PAS-synth_opcode | PAS-fix_ebreak |
| Tests | `scalar/extend.ll`, `scalar/extend-loop.ll` | `scalar/runtime-words.ll`, `runtime-words-operands.ll`, `runtime-words-null.ll`; `hazards/run-time-words.ll` | `scalar/ebreak.ll` |

## Passes that do nothing yet

**A program is right without them. It is larger and slower than it could be.** The first four are C2's.

| Pass | Meant to | IDs |
|---|---|---|
| `RISCVTensixConstants.cpp` | Choose the shortest way to load a constant, and share constants | PAS-immload_combine, PAS-immload_shorten |
| `RISCVTensixMaskCleanup.cpp` | Remove steps of the mask that have no effect | PAS-cc |
| `RISCVTensixLoadReuse.cpp` | Use a loaded or stored value of `Dst` again. A call, assembly, `ttinsn` and a store to the instruction buffer must end the search, which GCC forgets ([FND-055](../findings.md)) | PAS-schedule |
| `RISCVTensixReplay.cpp` | Play repeated instructions from the chip's buffer | PAS-replay |
| `RISCVTensixMulAdd.cpp` | Nothing any more. Its work moved to [Combine](combine.md). The slot goes when the frozen files change ([report](../../reports/C1.md), request 7) | MRG-106 |

## What belongs to no pass

| Where | What | Rule |
|---|---|---|
| `RISCVTensixInstrInfo.cpp`, `copyPhysReg` | A copy that the compiler makes takes all lanes | [ADR-005](../decisions/ADR-005-all-lanes-copies.md), MSK-047 |
| the same, `reportSpill` | "more vector values are needed", with function and line | ADR-007 |
| `RISCVInstrInfo.cpp`, `shouldHoist`, `shouldCSE` | Vector values are not taken out of loops and equal ones are not joined, because either can use up a register | ADR-007, ADR-016 |
| `RISCVTensixISelLowering.cpp`, `RISCVTensixISelDAGToDAG.cpp` | Selection of the instructions | [`spec/interfaces.md`](../../spec/interfaces.md) |
| `RISCVTensixISelLowering.cpp`, `useConstantRegisters` | L8 to L15 are read directly by the instruction, without a copy that costs one of the eight registers. L11 to L14 only where nothing in between can have written them: no `SFPCONFIG`, call, assembly or volatile store | ADR-015, MSK-062 |
| `RISCVTargetTransformInfo.h`, `shouldFormMemcpyFromLoop` | No loop becomes a call of `memcpy`, because the memory can be a device ([user guide](../user-guide.md#loops-that-copy-or-fill-memory)). Loops that fill memory still become `memset` | none |
| `RISCVTensixLoadLatency.cpp`, called by `RISCVSubtarget::adjustSchedDependency` | A load takes 2 cycles from the core's own memory, 8 from L1. The scheduler puts other instructions between it and its use. Both CPUs | PAS-cpu_2 |
| `RISCVProcessors.td`, `IsJumpExpensive` | Conditions of several loaded values are calculated without branches, so that the loads can overlap ([report](../../reports/B2.md), part 5) | none |
| clang's driver, `BareMetal.cpp` | `-no-struct-path-tbaa` with `-mcpu=tt-bh` and `tt-bh-tensix`: a byte can belong to any object, as in GCC | [FND-052](../findings.md) |

## Switches

| Switch, after `-mllvm` in clang | Default | Effect |
|---|---|---|
| `-riscv-tt-insert-waits` | on | The Hazards pass. Off is for tests: such a program can compute wrong values on the card |
| `-riscv-tt-keep-hidden-uses` | on | The [scheduler](scheduler.md) moves no write of a vector across raw code. Off is for tests: it makes faults for the check at the scheduler's end |
| `-riscv-tt-unroll-threshold` | 50 | Size up to which loops are unrolled |
| `-riscv-tt-inline-threshold`, `-riscv-tt-inlinehint-threshold` | 15, 20 | Limits for inlining, only in programs without the coprocessor. The second is for functions marked `inline` |
| `-riscv-tt-inlinehint-loop-threshold` | 225 | The same for functions marked `inline` that are called in a loop, unless the caller is optimised for size |
| `-riscv-tt-unroll-tensix` | `by-level` | See the next part. The other values are `llvm` and `no-growth` |

- The limits for inlining do not hold for programs with the coprocessor, because several mask rules need inlined helper functions
- The limit of 225 stays: with 150 `recursive_tbd` needed 1.4 % more cycles with LLVM's reader ([log](../log.md))

## Loops with vector code

Instructions of two rounds that stand in one block merge with each other ([Combine](combine.md)), so another number of rounds gives other bits. GCC does much the same as this:

| Loop with Tensix instructions | Unrolled |
|---|---|
| Below `-O3` | Only if the code does not grow. [19 of 10,000 random programs still merged differently from GCC](../../reports/C1.md), 92 without the rule (second round, trials without a record) |
| At `-O3` | Up to LLVM's limits |
| With an operand that must be a constant | Always |

The level is that of the **function**. A source can set it with the attribute `optimize`, with `#pragma GCC optimize("O2")` for all functions behind it, and with `push_options`, `pop_options` and `reset_options`.

Only a level *below* the one of the command line has an effect, and only on unrolling and on size (`Os`).

## GCC's passes and these

[`spec/passes/`](../../spec/passes/overview.md) describes what GCC does, each step with an ID that starts with `PAS-`. The pages here name those that a pass covers. [ADR-009](../decisions/ADR-009-passes.md) says which of GCC's are left out.
