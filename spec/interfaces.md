# Interfaces between the packages

How the vector unit, its lane mask and its registers appear in LLVM, and where each later package plugs in.
Written for the agents of B1 to B6, C1 to C3 and J2, and for a reviewer who knows LLVM.

| About this page | |
|---|---|
| Who owns which file | [`ownership.md`](ownership.md) |
| Facts about the chip and about GCC | cited by ID (`MSK-`, `PAS-`, `INS-`, `BLT-`, `ADR-`) |
| Statements about LLVM without the port | hold for commit `db883809348f` |
| Statements about what the port adds | hold for commit `2327fc593` of branch `tensix` |
| Choices | each names the LLVM practice it follows or departs from |
| Section numbers | do not change |
| *Masked* | the instruction writes only the lanes that are on (MSK-001) |
| *Old value* | what the lanes that are off keep |

## 1. Layers

| Layer | A vector is | The lane mask is | An old value is |
|---|---|---|---|
| C++ | `__xtt_vector`, `__xtt_vector2`, `4`, `8`: opaque builtin types | implicit | the `old` operand of an `_lv` builtin |
| LLVM IR | `<32 x i32>` in intrinsics; `<32 x float>` allowed elsewhere, bitcast is free | memory location `target_mem0` | the `passthru` operand. `poison` = none |
| Machine code before and after register allocation | register class `SFPR` | reserved register `$lanemask` | a use tied to the result. `undef` = none |
| Assembly | `L0` to `L7` | implicit | not visible |

## 2. The lane mask

### Machine code

| Register | Stands for |
|---|---|
| `$lanemask` | the mask |
| `$maskstack` | the 8 saved masks |
| `$sfpcfg` | what `SFPCONFIG` writes, and the random number generator |

All three are physical registers that are reserved, never allocated, and not constant.

| An instruction | carries |
|---|---|
| obeys the mask | `implicit $lanemask` |
| changes the mask | `implicit-def $lanemask, implicit $lanemask` |
| pushes or pops | the same for `$maskstack` |
| ignores the mask (`SFPMOV` mode 2) | none of these |

### LLVM IR

| Memory location | Stands for |
|---|---|
| `target_mem0` | the mask |
| `target_mem1` | everything else in the Tensix core that a program can observe: Dst, counters, configuration, L registers read by number |

No IR pass knows a mask, but all of them know that a read may not cross a write to the same location.

### LLVM practice

| Practice | Here |
|---|---|
| AMDGPU's `EXEC`, and RISC-V's own `VL`, `VTYPE`, `FRM` and `VXRM` | the same kind of register |
| RISC-V V passes its mask as an operand in `V0` | Not done: that fits a chip where a mask is an ordinary value. Here no instruction can name the one mask, only its own stack can save it, so a virtual register for it could not be copied or spilled |
| AArch64 has memory locations for `ZT0` and `ZA` | the same |
| AMDGPU keeps `EXEC` out of the IR, because there the compiler derives it from the control flow | Not done. Here the program changes the mask itself, in straight-line code |

### Memory effects of the intrinsics

| Class of intrinsic | Memory effect | Examples |
|---|---|---|
| masked value | reads mem0, reads and writes `inaccessiblemem` (ADR-016) | `sfpmul`, `sfploadi`, `sfpassign.lv` |
| changes the mask | reads and writes mem0 | `sfpsetcc`, `sfppushc`, `sfpiadd.v.cc`, `sfpxcmp` |
| `side_effects: true` in `builtins.yaml` | reads mem0, reads and writes mem1 and `inaccessiblemem` | `sfpload`, `sfpstore`, `ttincrwc` |
| depends on configuration, random numbers or a register by number | the same | `sfpreadconfig`, `sfpstochrnd`, `sfpcast`, `sfpreadlreg` |
| can do anything to the core | reads and writes all three | `ttinsn`, `ttreplay`, `sfpwriteconfig.v` (register 15 turns lanes off) |

| Rule | Why | Shown by |
|---|---|---|
| None touches C++ memory, as in GCC | Scalar optimisation is not disturbed | |
| A masked value that nobody uses is deleted during code generation, not by the IR optimiser. A mask change never is | | |
| An intrinsic that depends on configuration counts as writing it, though most only read. The price: an unused one is not deleted | If it only read, LLVM would join two of them across a `volatile` store. MemorySSA does not see that the store may change `inaccessiblemem` | `volatile-order.ll`, with `early-cse<memssa>` |
| In TableGen a value intrinsic needs `IntrReadMem` beside `IntrRead<[X]>` | `IntrRead<[X]>` alone still allows every write | `memory-effects.ll` |

### Masked values are not joined, sunk or hoisted

The optimiser makes none of these moves (ADR-016), and GCC makes none either (MRG-120).

| Topic | Fact |
|---|---|
| Why | Whether a multiply and an add merge depends on their block and on the number of uses (MRG-101, MRG-103), and merging changes the rounding |
| In IR | Writing `inaccessiblemem` stops them (`not-joined.ll`) |
| In machine code | `shouldHoist` keeps vector instructions in their loop, because a value in front of it would need a register all the time |
| A pass of ours that needs the number of real uses | first deletes what nobody uses |

### Two intrinsics where the mode decides

`SFPIADD`, `SFPEXEXP`, `SFPLZ`, `SFPGT` and `SFPLE` change the mask in some modes only (`sets_mask` in `builtins.yaml`, never `gcc_sets_mask`).
Memory effects belong to the intrinsic, not to its operand, so each has two. The mode operand is the same number in both.

| Intrinsic, for example | Modes it takes |
|---|---|
| `llvm.riscv.tt.sfplz.cc` | every mode |
| `llvm.riscv.tt.sfplz` | only those that leave the mask alone. Selection refuses the rest, so a mistake is an error, not wrong code |

| Step | What it does | Why |
|---|---|---|
| Clang | always emits `.cc` | In SFPI the mode is often a parameter of a function that is not inlined yet |
| InstCombine | replaces it as soon as the mode is a constant that does not touch the mask (`RISCVTensix::getIntrinsicWithoutCC`) | The mode is known by then |

Why there are two at all: marking every one of these instructions as a mask change would be right too, but would stop every integer addition from being moved or deleted.

## 3. Registers

| Class | Registers | Use |
|---|---|---|
| `SFPR` | L0 to L7 | values. The only allocatable ones |
| `SFPRC` | L0 to L15 | sources that may be a constant register |
| `SFPRD` | L0 to L11 | first operand of `SFPSWAP`, `SFPGT`, `SFPLE` |
| `SFPRL0` to `SFPRL6` | one each | the source of `SFPCONFIG`, the table and the argument of a lookup (section 8) |
| `SFPRG4` | L0 to L3 as one | `SFPSHFT2` copies |
| `SFPRG8` | L0 to L7 as one | `SFPTRANSP` |

All hold `v32i32` and `v32f32`. L8 to L15 are reserved.

| Registers | Written by | Used directly as an operand |
|---|---|---|
| L8, L9, L10, L15 | They never change, so `isConstantPhysReg` is true for them | everywhere the operand's class has them |
| L11 to L14 | `SFPCONFIG` | where nothing that can write them comes between the read and the use on any path: `SFPCONFIG`, a call, inline assembly, a played or macro instruction, a volatile store |

**Constant registers in operands.** Selection reads one with a copy to a value of class `SFPR`, and the coalescer does not join that with a register outside the class.
So `useConstantRegisters` (`RISCVTensixISelLowering.cpp`) puts the register straight into each operand whose class has it.

Every other use gets a move of its own, so PAS-unspec_prop needs no pass of its own.

### No register survives an ordinary call

| Topic | Fact |
|---|---|
| GCC | assumes that all survive, and nobody saves them (MSK-062) |
| LLVM | L0 to L7 are clobbered by a call. A value that lives across one is a spill, and that is an error (section 7) |
| Exception | section 12 |

### The two vector types are no type of memory

They are legal types, because a register holds them, but the core has no load or store for them.

| Hook | What it does |
|---|---|
| `canMergeStoresTo` | forbids joining neighbouring stores to one of them |
| `getPreferredVectorAction` | takes short vectors apart instead of widening them |

Code of the core comes out the same with and without the coprocessor (`scalar-code.ll`). Before that, clearing 128 bytes stopped the compiler.
Whoever adds an action for these types checks that test.

## 4. Old lane values

### One tied operand

Every masked machine instruction with a result has exactly one use tied to it. *Lanes that are off keep that operand.*

    %r:sfpr = SFPMUL_CG %old:sfpr(tied-def 0), %a:sfprc, %b:sfprc, 0, implicit $lanemask

    %r:sfpr = SFPMUL_CG undef %r:sfpr(tied-def 0), ...            ; nobody needs the lanes that are off

This is RISC-V V's `passthru`, with `poison` in IR and `undef` in machine code for "none".
So a builtin and its `_lv` twin are **one** intrinsic and one machine instruction, not two. A pass that keeps or drops an old value replaces one operand.

### In IR a value is right in all lanes, not only in those that are on

An old value hands on exactly the lanes that are off, and a phi or a copy hands on all of them.

| A value, a constant above all, that is used as | has to be loaded |
|---|---|
| an old value, or an input of a phi | where every lane is on that a later use can read |
| an ordinary source | where it is used is enough. It is right only for this kind |

This holds for whatever makes the value. `RISCVTensixLanes.cpp` relies on it: its argument for dropping an old value starts from it.

### Instructions that overwrite a source

| Source | Instructions |
|---|---|
| MSK-046 | `SFPXOR`, `SFPIADD` of two vectors, `SFPSHFT` by a vector, `SFPMULI`, `SFPADDI`, vector forms of `SFPSETEXP`, `SFPSETMAN`, `SFPSETSGN` |
| also | `SFPGT` and `SFPLE` with a result, and `SFPLOADI` modes 8 and 10 |

The register can be tied only once, and the tied use is the overwritten source. If the old value is another one, selection puts a masked move first:

    %t = SFPMOV_CG %old(tied), %a, 0, implicit $lanemask           ; a where on, old where off
    %r = SFPXOR_CG %t(tied), %b, implicit $lanemask

Both are made during instruction selection and share the chain. Without it two equal moves became one, although the mask changed
between them (`overwritten-source.ll`).

### Codegen forms

The assembler's instruction `SFPMUL` has no operand for an old value. The compiler uses `SFPMUL_CG`: the same encoding,
`isCodeGenOnly`, with the tied operand and exact implicit registers.

| LLVM practice | Here |
|---|---|
| X86's `_Int` instructions | built the same way |
| RISC-V V's pseudo instructions that are lowered late | Not needed. RISC-V V has to, because one instruction stands for many LMUL and SEW combinations. We have none, so nothing needs to be expanded |

So the passes after register allocation (B6, C2) still see which registers and which mask each instruction reads.

| Special case | What happens |
|---|---|
| A lookup (`sfplut`, `sfplutfp32.3r`, `.6r`) | It has an old value too, always the first operand. SFPI has no `_lv` builtin for them, so clang passes `poison`, and B4 may fill it in |
| A comparison whose result nobody uses (`sfpgt.cc`, `sfple.cc`) | It becomes the assembler's instruction without a result, and takes no register |

### What the passes can look up

In `RISCVTensix.h`. The last three know the assembler's instructions, `getTensixBaseInstr` leads there from a codegen form.

| Function | Gives |
|---|---|
| `getTensixIntrinsicInfo(id)` | instruction, range of the immediate, allowed modes, place of the pointer, old value and overwritten source |
| `getTensixRuntimeInfo(pseudo)` | instruction, and place and width of the immediate in the word |
| `getTensixInstrInfo(instr)` | unit, whether the result comes a cycle late, fields for `SFPLOADMACRO` and hazards |
| `getTensixAccesses(instr)` | which registers it reads and writes, by operand and mode |

## 5. Copies are always all-lanes

`COPY` means all 32 lanes, everywhere. Four things guarantee it.

| # | What | Guarantee |
|---|---|---|
| 1 | `copyPhysReg` | It is the only place where LLVM turns a `COPY` into an instruction. For `SFPR` it emits `SFPMOV_ALL`: `SFPMOV` with mode 2 fixed in the encoding, no mode operand to get wrong, and no `implicit $lanemask` |
| 2 | `isCopyInstrImpl` | It reports only `SFPMOV_ALL` as a copy (`isMoveReg`). Were it to report mode 0, copy propagation could drop a merge |
| 3 | The two-address pass | Its copies for tied operands are `COPY` too. They bring the old value into the result register in all lanes, which is what MSK-047 asks for |
| 4 | A masked move | It is never written as `COPY`. It is `SFPMOV_CG` with an old value |

## 6. Masked instructions stay where they are

### Not moved across a mask change

| Level | What prevents it |
|---|---|
| IR | `target_mem0` (section 2) |
| Selection | the chain: these intrinsics read memory, so they become `INTRINSIC_W_CHAIN`, and every mask change depends on all reads before it |
| Machine code | `$lanemask`. MachineLICM, MachineSink, and MachineCSE unless nothing writes the register in between, refuse a use of a physical register that is not constant. The two schedulers make it a dependency |

**A register that nothing in the function defines counts as constant** (`MachineRegisterInfo::isConstantPhysReg`). That function looks at explicit and
implicit operands only, not at the register mask of a call. So everything that can change the mask must say so in an operand:

| Instruction | On `tt-bh-tensix` it carries |
|---|---|
| `INLINEASM`, `INLINEASM_BR`, every one | uses and defs of `$lanemask`, `$maskstack`, `$sfpcfg` |
| ordinary call | the same |
| `ttinsn`, `ttreplay` | the same, by definition, and `hasSideEffects` |
| library call made by the compiler | nothing (section 12) |

The first two are added in `finalizeLowering`, which runs directly after selection, before any machine pass. LLVM has the same problem with rounding mode
registers and adds them to inline assembly and calls in `InstrEmitter`.

In a function where none of these occurs, the mask is all lanes from start to end, and treating it as constant is right.

### Inline assembly

| Assembly | In IR |
|---|---|
| `volatile`, or without outputs | may touch all memory, target memory included, with or without a `memory` clobber |
| with outputs and without `volatile` | a pure function of its inputs, in C as in GCC. Tensix instructions in one are a fault of the program |

| L registers that assembly uses | |
|---|---|
| What we promise | what GCC does, measured: a value of the compiler may be in any of L0 to L7 while the assembly runs, and the compiler does not look into the text |
| Assembly that writes L registers | must list them as clobbers, `asm volatile("..." ::: "L0")`. GCC then keeps values out of them, and so do we |
| Without the clobber | the value is lost, in GCC too |
| `ttinsn` | has no clobbers and gives no protection |
| To hand a value over | use `sfpreadlreg` and `sfpwritelreg` (`l_reg[]` in SFPI) |

**The directive `.ttinsn`** takes any 32-bit word that can be a Tensix instruction, also as a negative number, because GCC prints it as a C `int`.

| For `-mcpu=tt-bh`, which has no other Tensix instruction | `.ttinsn` is |
|---|---|
| LLVM | accepted (`ttinsn-without-extension.s`): the firmware of the fast Qwen engine is built that way |
| SFPI 7.67.0 and 7.76.0 | accepted |
| SFPI 7.94.0 | refused |

### Order against ordinary memory

Kernels write configuration through `volatile` pointers and then issue instructions. One rule for each level keeps a `volatile`
access and a `side_effects: true` operation in program order, both ways:

| Level | Rule |
|---|---|
| IR | No pass moves a call that writes memory across a `volatile` access |
| Selection | A `volatile` access and an intrinsic that writes memory are both on the root chain |
| Machine code | `hasSideEffects = 1` and a `volatile` memory operand both make an instruction a barrier for the scheduler and for all motion |

- In IR, intrinsics with that effect, and those whose result depends on configuration, write `target_mem1` and `inaccessiblemem`, the location that LLVM allows a `volatile` access to touch.
- An ordinary load or store may still pass them.
- Instructions that read configuration have `hasSideEffects = 1` for this reason alone.

### Selection and recomputing

| Topic | Rule | Why |
|---|---|---|
| Never recomputed (ADR-006) | No masked instruction has `isReMaterializable` | Even if someone sets it, `isReMaterializableImpl` refuses an instruction that reads a register that is not constant. RISC-V V overrides that function for its splats. We do not |
| Selection | These intrinsics are selected in C++ from a TableGen table (`RISCVTensixIntrinsicsTable`), as RISC-V V does for its loads, stores and `vsetvli` | TableGen patterns demand `mayLoad = 1` on an instruction whose intrinsic reads memory. With it, dead vector code would stay and the scheduler would see a barrier at every instruction |
| Flags of the machine instructions | `mayLoad = mayStore = 0`. The class `side_effects: true` has `hasSideEffects = 1` | |

### What every pass may rely on, and must keep

**To create a masked instruction,** place it where the mask is the one you mean, and give it an old value or `undef` knowingly.
Moving one needs proof that no instruction between has `modifiesRegister($lanemask)`.

Depth = saved masks on the stack. For each block from which the function can still return:

1. every path from the entry to it has the same depth there, and
2. every path from the entry to a return pushes and pops equally often and never pops an empty stack.

A push may have several pops, one on each path: jump threading and tail duplication copy a `v_endif` (MSK-068). That is legal. Follow the control flow; never look for *the* pop
of a push. The mask intrinsics are not `noduplicate` or `convergent`, because loops must unroll (MSK-013).

We looked for LLVM passes that could break this:

| Pass | Why it is safe |
|---|---|
| Jump threading, tail duplication, unrolling, unswitching, rotation, inlining | They copy or connect blocks. Each path keeps its steps in order |
| Tail merging (`BranchFolding`), sinking in `SimplifyCFG`, merging of equal blocks | They join equal ends of blocks with the same successor. Each step changes the depth by a fixed amount, so equal depth after it means equal depth before it |
| Hoisting out of both sides of a branch | Both sides start at the same depth |
| Tail merging of blocks that never return | **Not safe**: a call of `abort` at depth 0 and one at depth 2 may become one block. Hence "can still return" above. Such a block needs no pop |
| Machine outliner, on by default for functions built for minimum size | **Would break it**: a run with a push and no pop would become a function. K1 makes every Tensix instruction illegal to outline |

By reading and reasoning, not by a proof. B4 checks both rules in its own pass and reports a violation as an internal error.

## 7. Nothing spills silently

| Where | What happens |
|---|---|
| `storeRegToStackSlot` and `loadRegFromStackSlot`, all classes of section 3 | They report an error through the `LLVMContext`, then leave `KILL` and `IMPLICIT_DEF`, so that compilation ends normally and fails. AMDGPU reports copies it cannot make in the same way (`reportIllegalCopy`) |
| Spill instruction | There is none that a later pass could emit by accident |
| Vectors in memory at IR level | No `load`, `store` or stack access of the vector types is legal, and selection stops |

B3 turns both errors into a message with function and line (ADR-007).

## 8. Groups of 2, 4 and 8

### IR

A group is a struct of vectors, `{ <32 x i32>, <32 x i32> }`. `sfpselect` is `extractvalue`, `sfpconcat2` is `insertvalue`. No intrinsic exists for them,
and LLVM takes a pair apart by itself (PAS-immvar_expand_3).

| Other form | Who | Here |
|---|---|---|
| struct of vectors | AArch64, for `ld2` and SVE tuples | the same |
| `target("riscv.vector.tuple")` | RISC-V V, which moved to it from structs, because scalable vectors in structs cannot be stored | not needed, ours are never stored |
| `<64 x i32>` | | not taken: every optimiser that sees shuffles would be free to mix the halves |

### Machine code

A swap ties two independent registers and needs no group:

    %x, %y = SFPSWAP_CG %a(tied-def 0), %b(tied-def 1), 0, implicit $lanemask

Instructions that change several fixed registers use one virtual register of a group class, built with `REG_SEQUENCE` and taken apart with sub-register
copies (`tt_l0` to `tt_l7`). The coalescer places the parts and the allocator treats the group as one.

    %g:sfprg8 = REG_SEQUENCE %a, tt_l0, ..., %h, tt_l7
    %t:sfprg8 = SFPTRANSP_CG %g(tied-def 0), implicit $lanemask

| LLVM practice | Here |
|---|---|
| RISC-V V, AArch64 and AMDGPU handle tuples this way | the same |
| X86 copies to physical registers for division | Not taken. With all 8 registers in use, LLVM cannot coalesce into physical registers, so each copy that does not fall into place costs a register that does not exist |

Instructions that only read fixed registers, the table lookups and `SFPCONFIG`, have one operand for each, of a class with one register. A group would not do: two
lookups in one table would need two groups with the same values, both in L0 to L3.

Each operand has a move in front of the instruction:

    %t0:sfprl0 = SFPMOV_ALL %a
    ...
    %r:sfpr = SFPLUT_CG undef %r(tied-def 0), %t0:sfprl0, %t1:sfprl1, %t2:sfprl2, %x:sfprl3, 4, implicit $lanemask

| The move | |
|---|---|
| Why it is no `COPY` | The coalescer would remove it and tie `%a` to L0 for its whole life, whether that fits or not |
| Who removes it | the register assignment of `RISCVTensixScheduler.cpp`, if `%a` can be in L0 all its life |
| A new instruction with an operand in a fixed register | gets this by giving the operand such a class |

Lanes that are off keep the inputs in place, which is what the hardware does. The result of a lookup can be any register, also with an old value. GCC always takes L3 for `SFPLUT`.

### Raw code and fixed registers

Decided by the integrator on 2026-12-28. T1 asked, with counts from real kernels in `reports/T1.md`, part 5.

| Term | Meaning |
|---|---|
| Run | a stretch of pushed words, assembly, MOPs, replays that play, and calls that the compiler cannot see into, with no SFPI operation of the program between them |
| What does not end a run | `sfpreadlreg`, `sfpwritelreg` and what touches no vector register (`ttincrwc`, `SFPNOP`) |
| Branches and loops | A run can go over them; then this holds on every way |
| A `REPLAY` that records | It uses no register itself. The compiler puts nothing of its own between it and the last instruction that it takes, or the recording holds that in place of one of the program's words |
| Such an instruction, found there in the end | is an error (B6's pass) |
| A called function that is not inlined | does not know what its caller holds, and a constant that it loads can go into a held register. GCC does the same, and neither warns. Write such code `always_inline` (B5, ISS-004) |

How long a register is held:

| # | Rule | Holds from | Holds until | What ends it | What does not end it | Example |
|---|---|---|---|---|---|---|
| 1 | `sfpwritelreg(v, n)`: Ln holds `v`. No instruction that the compiler chooses or moves writes Ln in there, also none that stands in front of the write | the write | the first thing that ends it. If none follows, the end of the function | Raw code that changes Ln. An operation of the program that stands behind the write in the source and has a vector as its result | Operations without a vector as their result, and loading a constant: see below | `in_use()` is such a write. V2's `sfpi/clobber` tests it: a constant loaded in front of `in_use()` and stored behind it |
| 2 | `sfpreadlreg(n)` in or behind a run holds Ln for the raw code. The compiler keeps no value of its own in Ln over these words and moves nothing that uses Ln in between them | on each way back from the read: the last `sfpwritelreg` of n, or the first word of the run | the end of the run, over all words behind the read | | | `_trunc_body_` of tt-llk needs it: eight words write L1 to L3, and the two `in_use()` stand behind the last |
| 3 | `sfpreadlreg(n)` also holds Ln over other SFPI operations | on each way back from the read: the last `sfpwritelreg` of n, raw code, unseen call or start of the function | the read | Without such a read, promise 1 ends at the next operation of the program that has a vector as its result | Other SFPI operations | Raw code loads a table into L0 to L2, lookups follow, and `sfpreadlreg(2)` behind them finds the table |

What does not end rule 1:

| Does not end it | Why |
|---|---|
| Stores, comparisons, what changes the mask, `dst_reg++`, `vConstFloatPrgm0 = c` | They have no vector as their result. The last one needs L0 for a moment, and still does not end it |
| Loading a constant, also where LLVM IR has an operation of its own for it, as in a store or a comparison with a constant | What counts is the operation that makes a vector of it |

What else holds:

| # | Rule | Example, or what follows |
|---|---|---|
| 4 | `v` stays the program's value: raw code that changes Ln changes what `sfpreadlreg(n)` gives, never `v` | GCC gives what the raw code wrote |
| 5 | Raw code that writes Ln needs a reservation of Ln at its run: `sfpwritelreg` in front of it or `sfpreadlreg` behind it | Without one a value of the compiler can be lost, with GCC too |
| 6 | The compiler does not know what a macro schedules. It moves nothing of its own in between an `SFPLOADMACRO` and the raw code behind it | The `SFPNOP`s that the schedule needs in there are the program's. Those in front of the compiler's own next vector instruction are the compiler's (HAZ-025) |

What is no reservation for rule 5:

| Form | Why not |
|---|---|
| A write behind the words, also if a read follows: `TTI_SFPLOADI(7, ...); sfpwritelreg(v1, 7); t = sfpreadlreg(7);` | v1 can be in L7 already, and the word overwrites it |
| A `sfpreadlreg` whose result nobody uses | It has no effect, so it can go (BLT-sfpreadlreg), and GCC loses the value there too. For that SFPI has `in_use()`, which writes the register back |

**A kernel may not rely on what a lookup leaves in L0 to L7.** A value that `sfpwritelreg` puts into a register is there only as long as said above.

| Topic | Fact |
|---|---|
| To have it there at the end | the kernel writes it at the end. tt-metal's own functions do that: they write the table back after the loop |
| GCC | often leaves the table in L0 because `SFPLUT` always writes L3, but that is chance (BLT-sfpwritelreg: "keeps it there up to this point") |

### Clang's types

The four types are builtin types with a size, like PowerPC's `__vector_pair`: `__xtt_vector` has 128 bytes and alignment 64, as in GCC.

| Topic | Fact |
|---|---|
| What that allows | They can be class members, array elements, references and arguments, so SFPI's `vFloat` can hold one. RISC-V V's types have no size and cannot |
| Memory that this creates | is gone once SROA has run, because the class lives only in inlined functions |

What a distinct type gives over a `vector_size` typedef, which the SFPI headers use for tools that do not know Tensix:

| Topic | Distinct type | `vector_size` typedef |
|---|---|---|
| A pair | a struct of two vectors in IR (above) | `<64 x i32>`, and needs shuffles |
| `a + b`, `a[3]`, casts and `{1, 2, 3}` on the raw type | errors | clang accepts them and makes generic code. GCC 15 crashes on `a + b` |
| Overloads and templates | see it as a type of its own, as in GCC, which mangles it as `U12__xtt_vectorDv32_j`. We use that name | |

### Vector `select` with a scalar condition

| Topic | Fact |
|---|---|
| Where it comes from | The optimiser can turn `c ? a : b` and small branches into `select i1 %c, <32 x i32> %a, <32 x i32> %b` |
| What it becomes | a branch with a `PHI`, as for floating point in RISC-V (`Select_SFPR_Using_CC_GPR`, done). GCC gives a branch as well. Never through the lane mask |
| A `PHI` of vectors | needs nothing: it becomes all-lanes copies (section 5) |

## 9. Immediates known only at run time

An intrinsic with `run_time: word` has the pointer as first operand and takes any `i32` as immediate.

| The immediate is | Instruction | What selection does |
|---|---|---|
| constant and in range | `SFPSHFT_I_CG` | drops the pointer (PAS-iptr_anull) |
| not constant | `PseudoSFPSHFT_I_RT`. It takes the pointer and the field, and defines a scratch register | computes the field, `(x & mask) << shift`, as ordinary scalar code, so it is optimised and shared |

B2 expands the pseudo after register allocation, when the rest of the word is known: load the word, add, `sw` to the pointer.
`RISCVTensixRuntimeTable` gives the `_CG` instruction, `shift` and `bits`. `PseudoTTINSN_RT` and `PseudoREPLAY_RT` work in the same way.

**The builtin operands `sum` and `id`** are dropped: they are GCC's own bookkeeping (PAS-synth_split).
Clang warns with `-Wtensix-unused-operand` if one of them is not a constant 0, because a program that passes a word of its own there gets the instruction of the immediate.

### Constants that do not fit

GCC loads some of them into a register and uses the vector form (`outside: expand` in `builtins.yaml`). A register has to be found before
allocation, so this happens in IR, in B3's second run of `riscv-tensix-pin`, where constants are known:

| Intrinsic | The constant fits if |
|---|---|
| `sfpiadd.i` | it is in -2048 to 2047 |
| `sfpwriteconfig.i` | it is in 0 to 65535 |
| `sfpsetman.i` | its low 11 bits are 0 (FND-035). The operand is the mantissa K with 23 bits, as in the builtin. Selection writes K >> 11 |

Selection refuses all others. So a missing expansion is an error, not a wrong constant.

## 10. Names of intrinsics and operand order

| Topic | Rule |
|---|---|
| Name | `llvm.riscv.tt.<builtin>`, with `_` written as `.`, and without `_lv` |
| Order of operands | the builtin's: pointer, old value, vectors, immediate, modes |
| Modes, register numbers and other small constants | must be constant when they reach selection, which reports those that are not or are out of range |
| Why they are not `immarg` | In SFPI they often are parameters of inline functions, `sfpselect2`'s number too, and GCC looks at them after inlining |

Exceptions:

| Builtin | In IR |
|---|---|
| `sfpselect2/4/8`, `sfpconcat2` | `extractvalue`, `insertvalue`. A number that is not yet constant is a chain of `select` |
| `sfpreadlreg` | a register number up to 15. Counts as reading and writing `target_mem1` and `inaccessiblemem`, because assembly may have written the register |
| `sfpassign` | the value itself |
| `sfpassign_lv` | `llvm.riscv.tt.sfpassign.lv(old, a)`: `SFPMOV` mode 0, or merged into the instruction that made `a` (MSK-045) |
| `sfpnovalue` | `poison` (MSK-042) |
| `synth_opcode` | accepted, because the headers pass it as an operand that clang drops. A program that really uses its value is an error at that place |
| `sfptransp4` | clang's own name for the transposition with four operands of the older headers. The same instruction as `sfptransp` with the other four undefined |
| `sfpgt`, `sfple` whose result is used | the same mode. Selection adds 8 |
| builtins that only SFPI 7.67.0 has | an intrinsic of their own if no other one does the same (`sfpxvif`, `sfpxcondb`, ...), with GCC's operands |

### Multiply and add: may they be merged?

A multiply and an add may become one only if both calls carry `contract` (ADR-014). The rule is the same for everyone.

| Topic | Fact |
|---|---|
| Types | `sfpmul`, `sfpadd`, `sfpmad`, `sfpmuli` and `sfpaddi` take and return `<32 x float>`, all others `<32 x i32>`. LLVM allows fast-math flags only on floating-point results, so these five calls can carry them |
| Calls from a builtin | Clang sets `contract` on every one of these five, whatever `-ffp-contract` says. SFPI code therefore follows GCC's rules (MRG-110) |
| Plain `fmul`, `fadd` or `fsub` | The pinning pass copies their flags |
| Cloning, inlining | LLVM keeps the flags, and it does not join two calls (section 2). So permission is neither lost nor made up |
| Alternatives not taken | An operand bundle or metadata. Passes drop unknown metadata, and bundles block optimisation |
| `bitcast` between the two calls | A merge may look through it |

The first line of a generated test names the builtins it covers. The tables come from `checks/K1/gen.py`, never by hand.

## 11. Pass slots

Each slot is one file with an empty, registered pass. All slots exist on RV32 only.

| Slots | Return at once if the function's subtarget lacks |
|---|---|
| 10 | the feature `optimize-extend`, or Zbb |
| 13 | the feature `fix-whbhebreak` |
| all others, except 0 | the Tensix coprocessor |

| Slots | Run | Why |
|---|---|---|
| 1, 2, 3, 5, 12, 13, 14 | at every level. They inherit `RequiredPassInfoMixin` | LLVM may skip an optional pass, for example in an `optnone` function, and these are part of the translation |
| 0 | at every level, also in the pipeline of `-O0`, but only for a module with the note `riscv.tensix.unset` | It changes nothing that stays. It reports variables that may be read without a value |
| 4, 6 to 9, 15 | not at `-O0` | They only make code better |
| 10 | not at `-O0` | It only makes the loops shorter that wait for a 16-bit counter |
| 11 | not at `-O0`, where LLVM has no scheduler before register allocation. Returns null for a function without vector values, which gets the usual one | It keeps the order of the program, and only looks for another where the vectors do not fit in eight registers |

Slot 1 is LLVM's `registerPipelineStartEPCallback`, in `registerPassBuilderCallbacks` of the RISC-V target. Mojo runs that hook too, at `-O0` as well (`reports/J1.md`).

IR passes run in this order:

| # | Pass | Package | GCC's pass | Place |
|---|---|---|---|---|
| 0 | `riscv-tensix-unset` | B5 | T1 `check_early` (PAS-check_early_2) | start of the optimiser, before 1. A module pass that inlines a copy, reports and changes nothing. Only for a module where clang leaves the note `riscv.tensix.unset` |
| 1 | `riscv-tensix-pin` | B3 | none (ADR-004), T2 | start of the optimiser, and again at 2 |
| 1b | `riscv-tensix-split-words` | B5 | none | start of code generation, in front of 2, which holds registers around each word in one block; at every level |
| 2 | `riscv-tensix-pin` | B3 | | start of code generation, for arithmetic that is still there and constants that are now known |
| 3 | `riscv-tensix-conditions` | B4 | T11 `vif` | code generation, after unrolling (MSK-013) |
| 4 | `riscv-tensix-constants` | C2 | T6, T12 | after 3 |
| 5 | `riscv-tensix-lanes` | B4 | T13 `live` | before 7 |
| 6 | `riscv-tensix-mask-cleanup` | C2 | T14 `cc` | |
| 7 | `riscv-tensix-muladd` | B3 | T15, MRG-017 and -018 | |
| 8 | `riscv-tensix-combine` | C1 | T15, all other rules | |
| 9 | `riscv-tensix-load-reuse` | C2 | T16 `schedule` | |

| Order | Compared with GCC |
|---|---|
| 3, 4, 5, 6, 7 | GCC's, and it matters (PAS-order) |
| 7 before 8 | Does not reproduce GCC, where one pass tries all rules at each instruction (MRG-106). `RISCVTensixMulAdd.cpp` therefore offers its rule as a function on one instruction. C1 calls it from 8 in GCC's order and asks for 7 to be removed |

| GCC's pass | Here |
|---|---|
| T7, T8, T9, T17 | need no pass: `poison`, GVN, dead code removal and the coalescer do it |
| T1, T5 | clang's and selection's checks |
| T4, T10 | no counterpart |

Machine passes:

| # | Pass | Package | GCC's pass | Place |
|---|---|---|---|---|
| 10 | `riscv-tensix-extend` | B2 | R3 `rmext` | machine SSA |
| 11 | scheduler hook `RISCVTensix::createMachineScheduler`, null for the usual one | B3 | | before register allocation |
| 12 | `riscv-tensix-runtime-words` | B2 | R4 `synth_opcode` | after register allocation, before the second scheduler |
| 13 | `riscv-tensix-ebreak` | B2 | R2 `fix_ebreak` | before emission, after copy propagation |
| 14 | `riscv-tensix-hazards` | B6 | R5 `schedule` | after 13. Nothing may move or remove an instruction after it, except slot 15 |
| 15 | `riscv-tensix-replay` | C2 | R6 `replay` | after 14, so that a recorded run contains its waits; before branch relaxation. It may only replace a run of instructions, waits included, by a replay of the same run |

GCC runs R5 before its second scheduler and relies on that one to leave `SFPNOP` in place. We insert waits last and rely on nothing.

## 12. Calls, attributes and flags

### Calls

| Topic | Rule |
|---|---|
| The mask at a call | A function expects all lanes on and an empty stack, and leaves both so (MSK-002). So the mask is the same before and after any legal call |
| A call inside a condition | is an error, found by B4 (ADR-013) |
| Does the compiler rely on that? | No: an ordinary call has the mask registers as operands (section 6), and nothing masked moves across it, even when the callee breaks the rule in hand-written code |
| Library calls that the compiler makes itself: soft float, 64-bit division, `memcpy`, `memset` | They hold no vector code. Their register mask preserves L0 to L15 and the mask registers. A scalar `float` product inside a vector loop therefore costs no vector register |
| How such a call is known | The callee is an external symbol, not a function of the program |
| Vectors as arguments or results | They are not passed to or returned from a function. GCC refuses that too. Selection reports it (`errors.ll`); B5 can report it earlier, with the place in the source |

### Flags and attributes

| Name | Meaning |
|---|---|
| `-m[no-]tt-*` | Subtarget features, so they survive link-time optimisation and can differ between functions: `tt-tensix-optimize-cc`, `-dce`, `-combine`, `-replay`, `tt-fix-whbhebreak`, `tt-optimize-extend`, `tt-optimize-hll`. A pass reads them from `RISCVSubtarget` |
| `-mtt-tensix-replay-buffer-size=n` | the function attribute `"tt-replay-buffer-size"` |
| `-ftt-nttp`, `-ftt-constinit`, `-ftt-consteval` | give C++17 three things of C++20: template parameters of class type and the two keywords |
| `-ftt-no-dyninit` | an error check: no static object may need code at start |
| `rvtt_l1_ptr`, `rvtt_reg_ptr` | Type attributes on pointers. They change no code by themselves; B2 may use them for latencies (PAS-cpu) |

In GCC the two pointer attributes make a different type, visible in mangled names (`U11rvtt_l1_ptrPi`). In clang they do not.
This matters only where a C++ function with such a parameter is called across a GCC-built and an LLVM-built object.

### The word of an instruction made at run time

| Who | Rule |
|---|---|
| B2's pass | keeps every implicit operand and every vector register of the pseudo on the `sw` that pushes the word, as implicit operands (`$lanemask`, `$maskstack`, `$sfpcfg`, sources, old value, result) |
| B2's pass | builds the constant part of the word in the same block |
| B6 | reads both. A push with an implicit def of `$maskstack` is hand-written (`ttinsn`, `ttreplay`), any other is the compiler's |

### Tests

| Topic | Rule |
|---|---|
| A test that compares instructions and is not about waits | runs `llc` with `-riscv-tt-insert-waits=0`. Otherwise it breaks when B6's pass comes in |
| That switch | is never used for code that runs on the simulator or the card |
| New tests | go into new files. Mojo's build cannot apply a patch that edits an existing file under `llvm/test` or `clang/test` |
| Existing tests | Eleven print complete lists of extensions, features, processors or passes and had to change; an export for Mojo leaves them out |
