# User guide

How to compile a kernel and run it on the simulator, what to avoid, and what the compiler's messages mean.

| Before you start | |
|---|---|
| Compiler | LLVM 2327fc593. **Do not use one from before 277ea0b73:** it takes L11 for -1.0 (FND-058). Older ones have more silent faults: "Commits concerned" in the [findings](findings.md) |
| Where to run | **Only on the simulator,** which does not show a missing wait. 2327fc593 has not run on a card |
| Known silent fault | A register that a program shares with raw code can lose its value: [forms to avoid](#registers-that-raw-code-shares-with-sfpi) |
| Machine | Set it up once: [below](#setting-up-a-machine). **It needs parts that are not public** |

## Setting up a machine

Do this in the folder of the repository, before the first `./dev.sh`. The commands were tried with local copies in place of the network.

| What | For | From | Public |
|---|---|---|---|
| Linux on x86-64, Docker, git, Python 3 with PyYAML | Everything | Your distribution | yes |
| 32 GB of free memory, 15 GB of disk without the images | `./dev.sh K1 llvm` takes 24 GB, and waits until 8 GB more are free | | |
| LLVM, commit `db883809348f` | The compiler | [llvm-project](https://github.com/llvm/llvm-project) | yes |
| `tensix-llvm.bundle`, under 2 MB: the port's LLVM branches with tests and unmerged repairs | The compiler | The owner of this project, as one file. It is not in this repository | **no** |
| Docker image `tt-llvm-dev`, 7.7 GB: SFPI 7.94.0, tt-metal as the Python package `ttnn`, the simulator | Everything | The owner. Or build it, [below](#without-the-finished-image) | **no** |
| `work/ref/models`, 2.3 GB: tt-metal and compilers of the models | `dev.sh` starts only with this folder | As the image | **no** |
| `work/ref/isa-docs`, `work/ref/sfpi-src` | The same | [tt-isa-documentation](https://github.com/tenstorrent/tt-isa-documentation), [sfpi](https://github.com/tenstorrent/sfpi) | yes |
| `work/ref/gcc-src`. Only S2 may read it ([AGENTS.md](../AGENTS.md), rule 6) | `sfpi.tests`, `repo.gcc_text`, building the image | [sfpi-gcc](https://github.com/tenstorrent/sfpi-gcc) | yes |
| Kernels of Inkling, Qwen and `recursive_tbd`, in the folders that `dev.sh` and `pins.env` name | `kernels.build`, `encoding.kernels` and others that build them. Without them `dev.sh` prints a line and goes on | The owner | **no** |

```sh
. ./pins.env
git init work/llvm-project
git -C work/llvm-project fetch --depth 1 https://github.com/llvm/llvm-project.git $LLVM_COMMIT
git -C work/llvm-project fetch /path/to/tensix-llvm.bundle 'refs/heads/*:refs/heads/*'
git -C work/llvm-project checkout tensix

get() {      # folder, address, commit, the parts of it that are needed
  git init work/ref/$1 && git -C work/ref/$1 remote add origin https://github.com/tenstorrent/$2.git
  [ $# = 3 ] || git -C work/ref/$1 sparse-checkout set "${@:4}"
  git -C work/ref/$1 fetch --depth 1 --filter=blob:none origin $3 && git -C work/ref/$1 checkout -q FETCH_HEAD
}
get sfpi-src sfpi 28f0abadd9b0b182b07e91168b9d8d28bd6a9a3e
get isa-docs tt-isa-documentation 4ddee45f821523564a8736b3c59836c3d7c7e7c9 BlackholeA0 TensixTile WormholeB0/TensixTile/TensixCoprocessor
get gcc-src sfpi-gcc 386042cb60bcd152f0a8d2cfeed260ef9c22747f gcc/common/config/riscv gcc/config/riscv gcc/testsuite/g++.target/riscv/tt gcc/testsuite/lib

cp -r /path/to/models work/ref/models
docker load -i /path/to/tt-llvm-dev.tar      # if `docker images` does not show tt-llvm-dev
```

Then build the compiler and run the first test:

```sh
./dev.sh K1 llvm
tools/test.py run vector.hand
```

The first takes about 10 minutes and prints warnings, which are harmless. The second has to print:

```text
        test                        total    right  wrong  refused  unbuilt  neither  not compared    time  issues
pass    vector.hand                    21       21      0        0        0        0             0     4 s
...
PASS: 1 of 1 tests pass, 0 new failures, seed ...
```

`patches/` holds the port as patches too, for LLVM 2327fc593. It has no tests and no unmerged repairs, so it is not enough to go on with the work.

### Without the finished image

`container/setup.sh` builds `tt-llvm-dev` and fills `work/ref/models`. It names everything that is missing before it starts, and it needs the network.

| It needs | From | Public |
|---|---|---|
| The images `tt-dev`, `tt-model/inkling2-mini-tt-p150`, `tt-model/qwen4-35b-a3b-tt-p150`, 5.5 to 6.1 GB each, with the tags in `pins.env` | The owner | **no** |
| `work/dl/libttsim_bh.so`, version v1.16.0 | [ttsim](https://github.com/tenstorrent/ttsim). Nobody has checked whether its public release has the hash in `pins.env` | yes |
| A checkout of tt-metal, in the folder `TT_METAL_CHECKOUT` of `pins.env` | [tt-metal](https://github.com/tenstorrent/tt-metal). `pins.env` names no commit | yes |
| The source of `tt-lab`, in the folder `TTLAB_SOURCE` | The owner | **no** |

## The container

`./dev.sh <package> <command>` runs a command in the container, without a network and without a card. The package names a work folder, here `K1`.

| In a command | Is |
|---|---|
| `$OUT` | A folder for results that stays |
| `$LLVM_BUILD` | LLVM's build folder |
| `EVIDENCE=off` in front | A check writes no file into `evidence/`. Use it for trials |
| `CPUS=`, `MEM=` in front | The limits of the container |

Quote commands that use `$OUT` or `$LLVM_BUILD`, so that your own shell leaves them alone:

```sh
./dev.sh K1 bash -c 'echo $OUT'
```

## 1. The compiler

```sh
./dev.sh K1 llvm
```

This builds clang, `ld.lld` and LLVM's tools into `$LLVM_BUILD/bin`: from nothing about 10 minutes with 24 CPUs. A copy of `bin/` with `lib/clang/` works too, and does not change under you when the sources do.

## 2. A toolchain folder

tt-metal expects Tenstorrent's compiler under a fixed name in a fixed folder. This makes such a folder with clang inside:

```sh
./dev.sh K1 bash -c 'checks/cc/setup $OUT/sfpi-llvm /opt/tenstorrent/sfpi $LLVM_BUILD/bin/clang++ test /opt/venv/lib/python3.10/site-packages/ttnn'
```

| Part of the folder | Why |
|---|---|
| `compiler/bin/riscv-tt-elf-g++` | A script that sends each program to GCC or clang, by the file `rules`. `test` means: kernels to clang, tt-metal's firmware to GCC ([ADR-011](decisions/ADR-011-firmware.md)) |
| `include/` | SFPI's headers with `sfpi-patches/7.94.0.patch`, for places that clang rejects |
| `headers/` | One header of tt-metal, corrected by `tools/link/clang-headers.sh` |
| `helpers/` | Three objects of tt-metal, rebuilt by `tools/link/helpers.sh`. The shipped ones hold only GCC's internal data, which no other linker can read |
| `cc.conf` | The two compilers and the options that clang needs, `-fno-struct-path-tbaa` among them |

The folder must be new, and its path must not change afterwards. To add options to every call of clang, set `CC_LAST_ARGS` when you make it.

**With a build system of your own,** use the two scripts in `tools/link/` directly:

```sh
./dev.sh K1 bash -c 'T=/opt/venv/lib/python3.10/site-packages/ttnn; mkdir $OUT/helpers
  tools/link/helpers.sh $LLVM_BUILD/bin/clang++ /opt/tenstorrent/sfpi $T /ref/models/helpers $OUT/helpers
  tools/link/clang-headers.sh $T $OUT/headers'
```

And name the processor in every compile:

| You pass | You get |
|---|---|
| `-mcpu=tt-bh-tensix` or `-mcpu=tt-bh` | Everything. The driver adds `-fno-struct-path-tbaa` by itself, keeps [loops that copy](#loops-that-copy-or-fill-memory) and sets the limits for inlining |
| No `-mcpu`, for example `-march=rv32im_zicsr` alone, with `-fno-struct-path-tbaa` | Right code for the records of tt-metal, without the other two |
| Neither | **The store of a byte into a structure can be lost, or an old value read, without a message** (FND-052) |

The reason: tt-metal writes bytes of a record and reads it as words. The C++ standard does not define that, but GCC allows it.

## Loops that copy or fill memory

This matters for device memory, such as the register file `Dst` at address `0xFFBD8000`. With `-mcpu` for Blackhole, also at link time:

| Your source | LLVM | SFPI's GCC at `-O2` and `-O3` |
|---|---|---|
| A loop that copies | **Stays a loop** | Can become a call of `memcpy`, which copies up to 32 bytes at the end one by one |
| A loop that fills memory with one value | Becomes a call of `memset`, which writes bytes if there are fewer than 32, and at the end | The same |
| A call of `memcpy` | Stays a call. Do not use it on device memory | The same |
| A loop over a `volatile` pointer | Stays as you wrote it. **Use this for device memory** | The same |

- An unpack or math processor can only access one whole element of `Dst` at a time. For another width the documents promise nothing ([`Dst.md`, "RISCV access to `Dst`"](https://github.com/tenstorrent/tt-isa-documentation))
- A compiler that sees only a pointer cannot know that it leads to a device
- This is from reading the machine code. Nothing was run

## 3. One function, to look at the instructions

```sh
./dev.sh K1 bash -c '. $OUT/sfpi-llvm/cc.conf
  $TEST $TEST_ARGS -mcpu=tt-bh-tensix -O3 -std=c++17 -I$OUT/sfpi-llvm/include -DARCH_BLACKHOLE -c -o $OUT/negate.o docs/examples/vector/negate.cpp
  $LLVM_BUILD/bin/llvm-objdump -d --mcpu=tt-bh-tensix $OUT/negate.o
  python3 checks/hazards/check.py $OUT/negate.o'
```

```text
       0: c0038001     	sfpload	L0, 0x0, 0x0, 0x7
       4: 1c000002     	sfppushc	0x0
       8: 5c000246     	sfpgt	L9, L0, 0x0, 0x1
       c: f0000005     	sfpmov	L0, L0, 0x1
      10: c8038001     	sfpstore	L0, 0x0, 0x0, 0x7
      14: 20000002     	sfppopc	0x0
      18: 00008067     	ret
negate.o: 6 instructions, 0 certain, 0 possible
```

The last line is the checker for missing waits. "Certain" findings are faults. It also says where it could not follow a program.

| | |
|---|---|
| CPUs | `tt-bh-tensix` for unpack, math and pack, `tt-bh` for the reader and the writer |
| Source lines | Add `-g`. It does not change the code |
| A file of your own | Call clang itself, as here. The folder's `riscv-tt-elf-g++` knows a kernel by the options and paths of tt-metal's build, and stops with an error that names any other file |
| Who built a file | `strings <file> \| grep -E 'clang version\|GCC:'` |

## 4. A vector program on the simulator

```sh
./dev.sh K1 bash -c 'python3 checks/v3/run.py docs/examples/vector --cc $LLVM_BUILD/bin/clang++'
```

```text
V3: 1 of 1 programs agree, seed 1, simulator, built by GCC: (tenstorrent/sfpi:7.94.0[1099]) 15.1.0, clang version 24.0.0git
V3 PASS in 1 s (0 s building)
```

It builds each `.cc` file of the folder with GCC and with clang, runs both on 1,024 inputs, and compares every lane. Copy [the example](examples/vector/scale.cc) to start.

`checks/v3/programs/` holds 21 more.

## 5. A whole kernel, built and loaded by tt-metal

[`examples/own-kernel`](examples/own-kernel) has a compute kernel, a Python program that starts it with tt-metal's own reader and writer, and a script that puts the toolchain in place:

```sh
./dev.sh K1 bash -c 'docs/examples/own-kernel/run.sh $LLVM_BUILD/bin/clang++ $OUT/my-kernel'
```

```text
0 of 4096 values differ
brisc: clang version 24.0.0
ncrisc: clang version 24.0.0
trisc0: clang version 24.0.0
trisc1: clang version 24.0.0
trisc2: clang version 24.0.0
```

tt-metal compiled the five programs with clang, loaded them into the simulated chip and ran them, and the result is what the source says. [`run.sh`](examples/own-kernel/run.sh) shows each step.

**For a kernel of your own,** copy the folder `docs/examples/own-kernel` to a new one beside it. Change `compute.cpp`, and in `run.py` the line `want =`, which is the expected result. Then start the copy's `run.sh`.

For another program, three environment variables matter:

| Variable | Set to |
|---|---|
| `TT_METAL_HOME`, `TT_METAL_RUNTIME_ROOT` | A folder like the installed `ttnn`, in which `runtime/sfpi` is the toolchain folder |
| `TT_METAL_CACHE` | A new, empty folder. Otherwise tt-metal may use kernels that another compiler built |

The folder given to `run.sh` must be new. tt-metal's own output is in its file `log`. If a value is wrong, `run.sh` prints how many differ, and FAIL.

## 6. Does a real kernel load?

"Builds", "loads" and "runs" are three claims:

| Claim | Means | Test |
|---|---|---|
| Builds | Compiled and linked with nothing undefined, and it fits its memory | `kernels.build` |
| Loads | tt-metal's code that reads and packs a kernel accepts the file. Nothing is started | the same |
| Runs | A simulator or a card executed it, and the result was compared | `vector.*`, `kernels.metal`, and on the card `card.recursive_tbd` |

[Testing](testing.md) says how to run these tests whole. For a few programs, use their scripts:

```sh
./dev.sh K1 bash -c 'python3 checks/v5/run.py --cc $LLVM_BUILD/bin/clang++ --sets recursive_tbd'
./dev.sh K1 bash -c 'python3 checks/v4/metal.py --cc $LLVM_BUILD/bin/clang++ --only add'
```

The first builds five programs and has tt-metal accept them. The second runs one operation and compares it with GCC's.

## 7. Messages of the compiler

| Message | Means | What to do |
|---|---|---|
| "more vector values are needed at the same time than there are registers (8), and they cannot be stored in memory" | Too many `vFloat` and `vInt` are alive at a time. **If GCC compiles the same program, it is a fault of ours** and we want to know it | Keep fewer, or store some in `Dst` yourself |
| The same, with only one value | It lives across a call of a function that is not inlined ([ISS-004](testing.md#known-issues)) | Mark the function `sfpi_inline`, or store the value in `Dst` in front of the call and load it behind. Both were right on the simulator, in a trial |
| "a call of '...' inside of a v_if, which is not inlined and can change the lanes that are on" | An error | Mark the function `sfpi_inline`, or call it outside of the condition |
| "... needs a vector instruction between it and '...', but inside a recording made by 'ttreplay' the compiler inserts nothing", or the same "through a call" | An error: a wait is missing in [a recording](#a-recording-of-your-own) | Write the whole recording with `TTI_` macros, the waits too |
| "the recording made by 'ttreplay' has '...', which the compiler chose" | A warning: the length that you gave may not fit | The same |
| "argument ... is not used; the instruction is built from argument ..." (`-Wtensix-unused-operand`) | You gave a builtin a ready instruction word. LLVM builds its own from the address and ignores yours. GCC stores yours | Give the address that you mean |
| "Tensix scheduler: ... gets another value than before", an internal error | The compiler found that it would write wrong code, and stopped | A fault of ours |
| "... was ignored because it is not a clang PCH file", and warnings from tt-metal's headers | Clang warns in places where GCC does not | Nothing, they are harmless |

## What the compiler does not see

| Between | Who puts in the wait |
|---|---|
| Two instructions, at least one of them the compiler's | The compiler |
| Two instructions that you write by hand | **You** ([ADR-015](decisions/ADR-015-waits-in-hand-written-code.md)) |
| An instruction of the compiler and code that it cannot read | The compiler assumes the worst for late results. **The five cases below are yours** |
| Behind a call | The compiler follows only late results |

It cannot read assembly, a word with an unknown opcode, a MOP, a replay of what another function recorded, and a store to an address that it does not know.

Five things get **neither a wait nor a message**:

| In the code that the compiler cannot read | What goes wrong | Row of [`spec/hazards.md`](../spec/hazards.md) |
|---|---|---|
| A semaphore is released while vector code before it still runs | Another thread, or a RISC-V processor, goes on before the vector code has finished | HAZ-059 |
| An `SFPLOADMACRO` whose schedule still runs at the end | A later step of it meets one of the next vector instructions in the same part of the unit | HAZ-025 |
| A new seed for the random generator | Random numbers are used less than 800 cycles after it | HAZ-030 |
| Assembly that ends with a `SETC16` which selects a configuration state | Up to three instructions behind it use the wrong state | HAZ-088 |
| A `MOP` that unpacks to `Dst` or writes the configuration, directly in front of vector code | The vector code reads or writes `Dst` too early, or with the old configuration | HAZ-041, HAZ-042, HAZ-047, HAZ-100 |

- For the last one put `TTI_STALLWAIT(p_stall::STALL_SFPU, ...)` with the unit that the `MOP` uses behind it. `checks/hazards` finds it in the finished program
- For a wait of your own behind vector code use `TTI_SFPNOP`, not `TTI_NOP`. A `NOP` belongs to another unit and may not wait at all (FND-051)

### A recording of your own

`lltt::record`, `load_replay_buf` and `TTI_REPLAY` have a length that you count. **Write everything in it with `TTI_` macros, the waits too,** also in a function that you call from it.

| SFPI code in a recording | |
|---|---|
| Its length | Not fixed. A `v_if` takes six instructions with LLVM and five with GCC |
| LLVM | Warns, and gives an error where it would have to add a wait |
| GCC | Adds its waits and says nothing, so the recording ends too early (FND-063; PAS-replay_8 in [`spec/passes/replay.md`](../spec/passes/replay.md)) |

### Registers that raw code shares with SFPI

The compiler gives L0 to L7 to your `vFloat` and `vInt`. It does not see what a `TTI_` word or assembly does with them. `l_reg[...]` tells it. For a stretch of raw code with no SFPI operation in it:

| You want | Write | What you may rely on |
|---|---|---|
| Raw code reads a value of yours | `l_reg[LRegs::LReg3] = x;` in front of it | L3 holds `x` until the raw code changes it, or until the next SFPI operation with a vector as its result. A store, a comparison and `dst_reg++` have none. Loading a constant does not count |
| A value that raw code made | `vFloat y = l_reg[LRegs::LReg2];` directly behind it | L2 is kept free for the raw code, from its first word to its last |
| Raw code uses L5 for itself | `l_reg[LRegs::LReg5].in_use();` behind it | The same. **Without any of the three, the raw code can overwrite a value of yours,** with GCC too |

- **Your variable stays yours.** If raw code changes L3 after `l_reg[LRegs::LReg3] = x`, `x` is what it was. To get the new value, read the register. GCC may give the new value for `x`
- **A read that nobody uses keeps nothing.** Use `in_use()` for that
- **A lookup leaves nothing that you may rely on** in L0 to L7. If a table must be there at the end of a function, write it back at the end, as tt-metal's own functions do
- **A function that is not inlined** does not know what its caller holds in L0 to L7, and can load a constant over it, without a message. GCC does the same. Mark it `sfpi_inline`
- **Behind an `SFPLOADMACRO`** the waits for its schedule are yours, as long as only raw code follows

The exact rules, with their reasons, are "Raw code and fixed registers" in [`spec/interfaces.md`](../spec/interfaces.md), section 8.

**2327fc593 breaks them in three forms, without a message.** Avoid these until the repair is merged:

| Do not write | What happens | Write |
|---|---|---|
| Raw code sets L0, then an SFPI operation, then `l_reg[LRegs::LReg0].in_use();` and raw code that reads L0 | L0 holds something else. With GCC too | `vFloat kept = l_reg[LRegs::LReg0];` directly behind the first raw code, and `l_reg[LRegs::LReg0] = kept;` in front of the second |
| `vFloat c = 3.0f; l_reg[LRegs::LReg0].in_use();`, with `c` used behind it | The constant is loaded into L0 and destroys what raw code left there. GCC is right | Set `c` behind the raw code that needs L0 |
| A C++ `if` or loop inside of a stretch of raw code that keeps values in L0 to L7 | A value of the compiler can go through such a register | Keep the branch outside, or read the registers in front of it and write them again behind it |

The forms of the last column are right on the simulator with both compilers, in a trial.

**`ROW_MASK` must be 0 when a function starts or returns.** Nothing checks it. The compiler takes it for granted, as GCC does.

## Faults of SFPI's GCC

Some code gives **a wrong result and no message** with GCC. [What works](what-works.md#where-gcc-gives-a-wrong-result-without-a-message) lists the forms, the releases of SFPI and what to write instead.

They concern you if you build with SFPI, and also if a result of LLVM differs from GCC's: GCC is not always the right one.

- LLVM 2327fc593 has none of them
- Workarounds that are right on the card: those for [FND-057](../evidence/v3-20261228T092047Z-card-3f42250.json) and [FND-053](../evidence/gcc_increment-20261228T051957Z-card-cab9b81.json). The others were tried on the simulator at most
- None of these faults was found in a real program that we build, with the limits that each [finding](findings.md) names. **Nobody has searched for FND-041, FND-042, FND-048 and FND-059**
- The programs that show them are in `docs/repro/gcc-faults/`, and for `ROW_MASK` in `checks/B4/rows/` and `checks/hw/rowmask/`

## The card

**Do not run your own LLVM-built kernels on a card yet.** Neither the simulator nor the checker can rule out a fault like FND-043, which was right on the simulator and wrong on the card.

[What has run there](what-works.md#shown-without-a-comparison) went through a gate, `checks/hw/gate.sh`, that compares every program with GCC's before it may start.
