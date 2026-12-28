# Architecture

How the port is built, and how it is checked.

| Part | What it is | More |
|---|---|---|
| The compiler | Vendor extensions of LLVM's RISC-V target, with passes of their own for vector code | [The passes](compiler/README.md) |
| `spec/` | What the port must do, for someone who cannot see GCC's source | [Below](#built-the-specs) |
| `checks/` | The same source built with GCC and with LLVM, and compared | [Below](#built-the-checks), [Testing](testing.md) |
| `evidence/`, `tools/trace/` | Each result as a file, and a script that follows every ID | [Below](#built-traceability) |

What works is on [its own page](what-works.md). [Hardware](hardware.md) explains the terms.

## What a kernel is

A kernel for one Tensix core is up to five RISC-V programs:

| Program | Does |
|---|---|
| Reader, writer | Move data between memory and the network |
| Unpack, math, pack | Drive the coprocessor with Tensix instructions, 32-bit words that sit among the RISC-V instructions |

Vector code in the math program is C++ with Tenstorrent's SFPI library, whose types and operators become compiler builtins. [The passes](compiler/README.md) turn them into Tensix instructions, and [the decisions](decisions/README.md) say why they work that way.

## Built: the specs

Each entry has an ID, a source and a confidence.

| File | Holds | Taken from | Tested by |
|---|---|---|---|
| [`instructions.yaml`](../spec/instructions.yaml) | 137 instructions: fields, registers, lane mask, side effects, cycles | Tenstorrent's instruction list, assembler and documents. [Where they disagree](../spec/instructions-notes.md) | `checks/hazards/encoding.py`, against the assembler |
| [`hazards.md`](../spec/hazards.md) | 67 cases in which the chip does not wait by itself | The instruction documents | The checker finds a planted case for every row. Every row was tried on the card, with GCC's programs ([report](../reports/hw/baseline.md)) |
| [`masks.md`](../spec/masks.md) | 45 rules from `v_if` to mask instructions | GCC's behaviour | [S2's check](../evidence/s2.examples-20261228T151705Z-none-83fec01.json) |
| [`merging.md`](../spec/merging.md) | 26 merge rules and 11 conditions of GCC, and MRG-027, which is LLVM's own | GCC's behaviour | the same |
| [`builtins.yaml`](../spec/builtins.yaml) | 110 builtins, and 18 of SFPI 7.67.0 | GCC's behaviour | the same, and `checks/v3/builtins.py`, which compares the lanes from both compilers |
| [`passes/`](../spec/passes/overview.md) | GCC's 24 passes for Tensix | GCC's behaviour | S2's check |

S2's check compiles 502 small programs with GCC and compares the output with the spec. An agent that had only `masks.md` predicted GCC's output for ten programs that it had not seen, [10 of 10](../evidence/s2.predict-20261228T151709Z-none-83fec01.json). A first try with ten others gave 9, and the document was corrected.

## Built: the checks

[Testing](testing.md) lists every test, how to run it and how it is scored. This is how the larger ones work inside:

| Check | How it works |
|---|---|
| **Compiler for each program,** `checks/cc/riscv-tt-elf-g++` | Takes the place of Tenstorrent's compiler in a copy of its folder. A rules file names the compiler for each kernel and processor. Without a rule the build fails, it never falls back to GCC |
| **V2** (`sfpi.tests`) | GCC runs Tenstorrent's tests as written. For LLVM three things are compared: accepted or refused, the number of each instruction, and the lanes on the simulator. `run.py --list` says why some functions are not run |
| **V3** (`vector.*`, `random.*`) | GCC builds a fixed driver for unpack, math and pack. It runs one test program after another on 32 input vectors, in a single start of the simulator |
| **Hazard checker,** `checks/hazards/check.py` | Disassembles a program and follows branches, loops, calls and replays. It sees one processor's program, not the other threads, and says where it could not follow |
| **Mask model,** `checks/masks/model.py` | What each condition does to the lanes, as `spec/masks.md` says it and not as GCC does it |
| **Rows of `spec/hazards.md`,** `checks/hw/hazards/run.py` | Runs each one on the card with and without its wait |
| **V6 on the card** (`card.recursive_tbd`) | Judges speed by the cycles that the device counts, and only if GCC's own runs lie within 2 % of each other |

The hazard checker has two verdicts:

| Verdict | Means |
|---|---|
| Certain | The two instruction words alone break a row |
| Possible | Nothing orders the two, but harm also depends on settings, timing or another thread, or nobody has shown that the program can take that way |

### Against a check that passes without showing anything

| Danger | Defence |
|---|---|
| The kernel was built by the other compiler | `checks/lib/binaries.py` reads the compiler's name from each binary |
| A program reads an undefined register | V3 fills the vector registers with random words before each program |
| A program leaves lanes off | V3 checks after each program that all are on |
| Two equal wrong answers | The hand-written programs also have their meaning in Python |
| A test that agrees on nothing (FND-021) | V2 plants 96 differences in every run and fails if one goes unseen |

### What the checks do not show

| Limit | Known from |
|---|---|
| The simulator does not show missing waits, and does not run `SFPLOADMACRO`. Its timing is not the chip's | FND-005, FND-006 |
| Lanes do not show a write to the wrong configuration register | FND-031 |
| A wait in one thread's program can harm another thread. Only the card showed it | FND-043 |
| Random programs show only what they contain | [What the generator never makes](../reports/T1.md) |

### Runs on the card

`checks/hw/card` runs a job, watches its progress, and resets the card if the job stalls. A program built by LLVM first passes a gate, `checks/hw/gate.sh`:

- The hazard checker reads the finished file. A finding stops the program, unless GCC's build of the same kernel has it too or a rule of the integrator allows it
- The rules stand at the top of `checks/hw/gate_compare.py`. One is for pairs that were measured on the card
- **A pass means "no worse than GCC's build or not seen to fail", not "safe"**

Results: [the baseline](../reports/hw/baseline.md) with GCC on both sides, which shows that the checks work there and that results repeat, and [LLVM](../reports/hw/llvm.md).

## Built: traceability

    source of the fact -> spec entry -> code -> check -> recorded result

| Step | Where |
|---|---|
| Every spec entry, decision, finding and requirement has a permanent ID | [Standard](STANDARD.md#ids) |
| Code names it (`Spec:`), a check names what it covers (`Covers:`) | In comments |
| `tools/trace/trace.py` follows the links and fails when one is broken | [Status](status.md), which it writes |
| `tools/trace/evidence.py` records each run. A wrong result is withdrawn and stays on record | [Evidence](../evidence/README.md) |

It cannot show that a source really supports an entry, or that a number in a document is right. Those need a reader.

## The other folders

| Path | Holds |
|---|---|
| `dev.sh`, `container/`, `pins.env` | The container, and the exact version of every tool |
| `reports/` | What each work package delivered, and its open points |
| `packages/`, `progress/` | Briefs and progress of the work packages. Internal |
| `spike/` | The first experiment with unmodified clang (FND-008) |
