# Who owns which file

Each file has one owner. Only the owner edits it.

| About this page | |
|---|---|
| Everyone else | asks through the "Requests" part of a report |
| Design and reasons | [`interfaces.md`](interfaces.md) |
| Paths | in LLVM unless they start with `repo:` |
| `R/`, `T/` | `llvm/lib/Target/RISCV/`, `llvm/test/CodeGen/RISCV/tensix/` |
| New files | may be added by a package inside its own test folder, or in `R/` with the prefix that its row gives |
| A new `.cpp` | needs a line in `R/CMakeLists.txt`: that is a request |

## Shared, frozen after K1

Owner: K1 until its merge, then the integrator.

| Files | What |
|---|---|
| `R/RISCVFeatures.td`, `R/RISCVProcessors.td`, `R/RISCVRegisterInfo.{td,cpp,h}`, `R/RISCVCallingConv.*` | extensions, CPUs, registers |
| `R/RISCVInstrInfoXTTensix.td`, `R/RISCVInstrInfoXTTensixGen.td` | instructions, codegen forms, tables. The second is generated |
| `llvm/include/llvm/IR/IntrinsicsRISCV.td`, `IntrinsicsRISCVXTTensix.td` | intrinsics. The second is generated |
| `R/RISCVISelDAGToDAG.{cpp,h}`, `R/RISCVTensixISelDAGToDAG.cpp` | selection of intrinsics |
| `R/RISCVInstrInfo.{td,cpp,h}`, `R/RISCVISelLowering.{cpp,h}` | one-line calls into the packages' files |
| `R/RISCV.h`, `R/RISCVTensix.h`, `R/RISCVPassRegistry.def`, `R/RISCVTargetMachine.cpp`, `R/RISCVCodeGenPassBuilder.cpp`, `R/CMakeLists.txt` | declarations and pass slots |
| every other file of LLVM, clang and lld that exists before K1 and is not named below | |
| `T/skeleton/`, `llvm/test/MC/RISCV/xtttensixbh/generated/` | K1's tests |
| `repo:spec/interfaces.md`, `repo:spec/ownership.md`, `repo:checks/K1/` | |

## Phase 3

| Package | Files | For item of its brief |
|---|---|---|
| B1 | `R/AsmParser/*`, `R/Disassembler/*`, `R/MCTargetDesc/RISCVInstPrinter.*` | 1, 2, 3 |
| B1 | `llvm/test/MC/RISCV/xtttensixbh/*` except `generated/` | tests |
| B2 | `R/RISCVSchedTTBabyRISCV.td` | 1, 9: latencies and tuning |
| B2 | `R/RISCVTensixEbreak.cpp`, `R/RISCVTensixExtend.cpp` | 2 |
| B2 | `R/RISCVTensixRuntimeWords.cpp` | 3 |
| B2 | `R/MCTargetDesc/RISCVAsmBackend.*` | 4, 7: no 2-byte padding on `tt-bh` |
| B2 | `clang/lib/Driver/ToolChains/BareMetal.*`, `clang/lib/Driver/ToolChains/Arch/RISCV.*`, `lld/ELF/Arch/RISCV.cpp` | 4, 6, 7, 8 |
| B2 | `repo:tools/link/`, `T/scalar/`, `clang/test/Driver/riscv-tensix-link*` | 4 to 7, tests |
| B3 | `R/RISCVTensixISelLowering.cpp` | 1: types, arithmetic, constants, memory. `select` with a scalar condition (interfaces 8) and 5, groups, are done by K1 |
| B3 | `R/RISCVTensixPin.cpp` | 2, and constants that do not fit an instruction (interfaces 9). For `sfpsetman_i` GCC is wrong (FND-035): see below |
| B3 | `R/RISCVTensixInstrInfo.cpp` | 3: copies, spill error, instructions made after register allocation |
| B3 | `R/RISCVTensixScheduler.cpp` | 4 |
| B3 | `R/RISCVTensixMulAdd.cpp`, `T/vector/` | 6, tests |
| B4 | `R/RISCVTensixConditions.cpp` | 1, 3 |
| B4 | `R/RISCVTensixLanes.cpp`, `T/mask/` | 2, 3, 4 |
| B5 | `clang/include/clang/Basic/BuiltinsRISCVXTTensix.td` | 1: list of builtins. K1 generates it once, then it is B5's |
| B5 | `clang/include/clang/Basic/RISCVTensixTypes.def` | 2 |
| B5 | `clang/lib/Sema/SemaRISCVTensix.cpp` | 1, 2: checks and errors |
| B5 | `clang/lib/CodeGen/TargetBuiltins/RISCVTensix.cpp` | 1, 2: code generation |
| B5 | `clang/include/clang/Basic/DiagnosticSemaKinds.td` | texts of its errors. No other package adds any |
| B5 | `R/RISCVTensixUnset.cpp`, `T/unset/` | 5: vectors that were never set, reported after inlining |
| B5 | `repo:sfpi-patches/`, `clang/test/*/RISCV/tensix-*`, `clang/test/*/riscv-tensix-*` except `riscv-tensix-link*` | 3, 4, tests |
| B5 | `llvm/lib/Target/RISCV/RISCVTensixSplitWords.cpp`, `llvm/test/CodeGen/RISCV/tensix/words/` | words that are chosen at run time |
| B6 | `R/RISCVTensixHazards.cpp`, `T/hazards/` | 1, 2, 3 |

## Phase 4

| Package | Files | For item of its brief |
|---|---|---|
| C1 | `R/RISCVTensixCombine.cpp`, `R/RISCVTensixMulAdd.cpp`, `T/combine/`, `T/vector/muladd*` | 1 to 5, 7 |
| C1 | `R/RISCVTensixLoadLatency.cpp`, `T/scalar/load-latency.ll`, `adjustSchedDependency` in `R/RISCVSubtarget.{h,cpp}` | how long a load takes (PAS-cpu_2), allowed by the integrator on 2026-12-28. C2 goes on with it |
| C2 | `R/RISCVTensixReplay.cpp` | 1 |
| C2 | `R/RISCVTensixConstants.cpp` | 2 |
| C2 | `R/RISCVTensixMaskCleanup.cpp` | 3 |
| C2 | `R/RISCVTensixLoadReuse.cpp` | load after store reuse (PAS-schedule) |
| C2 | `repo:tools/size/`, `T/size/` | 4, tests |
| C3 | `repo:checks/v4/results/`, `repo:checks/v5/results/` | 1, 2, 3 |

**B3 and `sfpsetman_i`** (FND-035): use the immediate only if the low 11 bits of the mantissa K are zero. Every other constant goes through a register and `sfpsetman_v`.

J2 owns `repo:mojo/` and no compiler file.

C3 also looks out for real kernels that keep a vector value live across an ordinary call. LLVM refuses them, GCC does not (interfaces 3).

## Two borders

- **B3 and C1, multiply-add.** B3 wrote `RISCVTensixMulAdd.cpp`. Since 2026-12-27, when C1 started, it is C1's. It exports `bool RISCVTensix::mergeMulAdd(Instruction &)`. C1 calls it from its own pass.
- **B3 and K1, copies and lowering.** K1 fills `RISCVTensixInstrInfo.cpp` and `RISCVTensixISelLowering.cpp` with what the two end-to-end programs need. B3 may
  replace all of it. The function names in `RISCVTensix.h` stay.
