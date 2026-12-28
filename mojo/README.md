# Mojo with this project's LLVM

Mojo can be built from source with a changed LLVM. This folder holds the build, a probe patch and the check that proves it.
Measurements and evidence are in [`../reports/J1.md`](../reports/J1.md).

| File | What it does |
|---|---|
| `build.sh base` / `build.sh patched` | Builds Mojo in a container, without or with every file in `patches/` added to its LLVM patch list |
| `check.sh base` / `check.sh patched` | Runs the built Mojo and looks for the three marks of the probe patch. `base` is the control: they must be absent |
| `in-container.sh` | The part of `build.sh` that runs inside the container |
| `patches/` | LLVM patches given to Mojo. Today only the probe. J2 puts the exported port here |
| `test/vec.mojo` | `a * b + c` on `SIMD[DType.float32, 32]` |

`CLEAN=1 mojo/check.sh patched` builds from an empty output folder with no build cache, then checks the result. Only downloads are reused.
Any Bazel command can follow the variant, for example `mojo/build.sh patched test //Mojo/test/mojo-tool/...`.

## Versions

| | |
|---|---|
| Mojo | https://github.com/modular/modular, commit `30aec897270c00b3b7bc170343e2c6c69153fc2e` |
| LLVM in Mojo | `db883809348f472bc5f16f29015581e4e2978af1`, plus Modular's own patches |
| LLVM in this project | the same commit, `LLVM_COMMIT` in [`../pins.env`](../pins.env) |

File and line references below are at these two commits. Mojo paths start at the root of its repository, LLVM paths with `llvm/`.

## Does Mojo's LLVM include RISC-V?

Yes, by default, and Mojo compiles for it without a plugin.

- `bazel/public-patches/llvm_project.bzl:38`: `BACKENDS` lists `AArch64`, `RISCV` and `X86`.
- `Mojo/lib/Target/Host/HostTraits.h:31`: Mojo's built-in CPU backend accepts every RISC-V target name.
- `mojo build --print-supported-targets` lists `riscv32` and `riscv64`. `check.sh` tests this.
- The LLVM commit is at `bazel/public-patches/llvm_source.bzl:5`. Modular's own patches (`PATCHES`, line 10, and `extra_patches`,
  `bazel/public-patches/llvm.MODULE.bazel:15`) change no file under `llvm/lib/Target/RISCV`.

## Where can a target add a pass at the start of Mojo's pipeline?

**Use LLVM's own hook. It needs no change to Mojo.** In `RISCVTargetMachine::registerPassBuilderCallbacks`,
`llvm/lib/Target/RISCV/RISCVCodeGenPassBuilder.cpp:341`, call `PB.registerPipelineStartEPCallback(...)`.

Why it works in Mojo:

1. `Mojo/lib/Compiler/ObjectCompiler/ObjectCompiler.cpp:249` creates LLVM's `PassBuilder` with the target machine.
2. `llvm/lib/Passes/PassBuilder.cpp:591` then calls the target's `registerPassBuilderCallbacks`.
3. Mojo builds its own pipeline, not LLVM's standard one, but it still calls the start hook:
   `Mojo/lib/Compiler/ObjectCompiler/LLVMPassesPipeline.cpp:383` when optimising, and line 547 at `-O0`.

The same code runs in clang, so one pass serves C++ and Mojo. The probe patch does exactly this, and `check.sh` shows the pass
finding one multiply and one add on `<32 x float>`, not yet changed by any LLVM pass that alters arithmetic.

The pass must inherit `RequiredPassInfoMixin`. LLVM may skip an optional pass, and a skipped pinning pass gives wrong code.

There are two more places, both in Mojo. They need a compiler plugin or a change to Mojo:

| Place | Runs |
|---|---|
| `TargetBackend::addPipelineStartPasses`, `Mojo/include/Mojo/Compiler/Target/TargetBackend.h:292`, called at `LLVMPassesPipeline.cpp:377` and `:545` | Just before the LLVM hook. When optimising, only `InferFunctionAttrsPass` (line 381) lies between them |
| `TargetBackend::buildLLVMPipeline`, `TargetBackend.h:284` | Instead of Mojo's whole LLVM pipeline. This also skips the LLVM hook unless the target calls it |

### What Mojo has already done to the code by then

Mojo optimises in its own form (MLIR) before LLVM sees anything, so "start of the pipeline" is not "as written":

- **Constants are already calculated on the host.** `Mojo/lib/POPDialect/POPOpsFolders.cpp:182` (add), `:204` (subtract), `:222`
  (multiply) and `:435` (multiply-add) fold constant floats with ordinary IEEE rounding. The chip rounds differently.
- **Equal expressions are merged and code is simplified**, several times: `Mojo/lib/Compiler/Pipeline/Pipeline.cpp:200` to `:209`,
  and `:240` to `:275`.
- **Every float add, subtract and multiply allows merging into a multiply-add** (LLVM's `contract` flag):
  `Mojo/include/Mojo/POPDialect/POPOps.td:234`, `:262` and `:296`. `-fp-mode contract=off` turns it off
  (`Mojo/include/Mojo/ToolCommon/CompilationOptions.h:40`, applied at `Pipeline.cpp:157`). The probe confirms it: `contract=2`.
- **C++ bitcode libraries are already linked in**, so the pass also sees them (`ObjectCompiler.cpp:1280`, before optimisation).

Tensix operations written as calls or intrinsics are not touched by the float folding above. Plain arithmetic is.
