# Testing: which tests there are, how to run them, how they are scored, what is known to fail

A test here compares the compiler of this project, LLVM, with an answer: with Tenstorrent's compiler (GCC), or with what a program means.

| | Where |
|---|---|
| Every test, its command and where its numbers come from | [`checks/tests.yaml`](../checks/tests.yaml), and [below](#the-tests) |
| Every known issue | [`checks/issues.yaml`](../checks/issues.yaml), and [below](#known-issues) |
| The command that runs and scores them | [`tools/test.py`](../tools/test.py). Its `doc` writes the two sets of tables below |
| Results | [What works](what-works.md), beside GCC |

## Words

| Word | Means |
|---|---|
| Suite | A group of tests: `quick`, `full`, `self` or `card`. A test can be in more than one |
| Answer key, reference | What a result is compared with. Mostly the program that GCC builds from the same source. For random programs with raw instructions the meaning, worked out by the generator, because GCC is wrong in some of them |
| Seed | The number from which random programs and inputs are made. The same seed gives the same ones, with the same commit of this repository |
| Record | A small file with the result of one run, in [`evidence/`](../evidence/README.md) |
| Refused for registers | LLVM stops with "more vector values are needed at the same time than there are registers" |
| S1's checker | `checks/hazards/check.py`. It reads a finished program and lists each place where the chip needs a wait and none is there |
| The gate | A check in front of the card. It keeps back a program that S1's checker finds worse than GCC's ([architecture](architecture.md#built-the-checks)) |
| V1 to V8 | Older names, still used in requirements, reports and records. [The standard](STANDARD.md#in-checks) says which test is which |
| `REQ-`, `FND-`, `MRG-` and the like | IDs of requirements, findings and rules. [The standard](STANDARD.md#ids) lists the kinds |

B3, C1, HW, T1 and so on are the work packages of this project, and stand for whoever works on one.

## How to run

On the host, in the main checkout, after [setting up the machine](user-guide.md#setting-up-a-machine). Build LLVM first:

```sh
./dev.sh K1 llvm
```

The word behind `dev.sh` is the package whose container is used. In the main checkout every package has the same LLVM, the merged one. Then:

```sh
tools/test.py list                          # all tests with one line each
tools/test.py run quick                     # small samples. For every change
tools/test.py run full                      # everything about the compiler. Before a merge counts as good, and before a compiler goes to the card
tools/test.py run self                      # the tests of the tests and of the specs. When a test or a spec changes
tools/test.py run random.raw --seed 7       # one test, with the seed of an earlier run
tools/test.py run 'random.*' --quick        # a pattern, small samples
```

In a package's worktree the runner takes the LLVM and the container of that package, by the name of the folder. `--pkg` names another one.

Each test gets its own container, and the runner starts tests side by side while there is room:

| | |
|---|---|
| Room | 140 CPUs and 82 GB, made for a machine with 256 CPUs. `--cpus` and `--mem` change it |
| A test that wants more | Gets only that much, and can fail for it. The runner says so. The largest want 72 CPUs and 40 GB (`cpus` and `mem` in the catalogue) |

### Reading the output

A line for each test as it ends, then the new failures, then the known issues that showed. Four lines of a run, as an example and not as the state of today:

```text
        test                        total    right  wrong  refused  unbuilt  neither  not compared    time  issues
pass    vector.hand                    21       21      0        0        0        0             0     3 s
FAIL    random.raw                    305      158      1       46        0      100             0    14 s  ISS-003, ISS-001
FAIL    kernels.waits                   1        0      1        0        0        0             0     0 s  1 NEW
```

`random.raw` failed because of two known issues. `kernels.waits` failed for a reason that no issue describes: **look at NEW first.** A test that has one answer, yes or no, counts as one item.

All output is in `work/out/MAIN/runs/<name>/`, or `work/out/<package>/runs/<name>/` in a worktree. The name is the time, or what `--name` says:

| File | Holds |
|---|---|
| `<test>.txt` | The exact command in the first line, then all it printed. The failing programs are named there |
| `result.txt`, `result.json` | The table, and the same numbers for a program to read |

To look into a failure, run that test alone with the seed of the run. A record of one test holds the test's own seed: the run's plus `add` in `checks/tests.yaml`.

To look at one program, use the command in the first line of its file with the options that `<script> --help` lists.

Each run also writes records, one for each test that has numbers and one for the whole run, to `work/out/MAIN/evidence/`. **They do not count until they are kept:** commit everything, run, then `python3 tools/trace/evidence.py keep work/out/MAIN/evidence` ([evidence](../evidence/README.md)).

### Tests on the card

They run one at a time in a card session, because there is one card and a program that hangs needs a reset. `tools/test.py run` prints their commands and does not start them. `<commit>` is a frozen compiler, a copy that `checks/hw/compiler.py freeze` made:

```sh
checks/hw/release.sh prepare <commit>           # once for each version of S1's checker: reads GCC's programs, without the card
checks/hw/release.sh card.vector <commit>       # in a card session. The same for card.waits, card.metal, card.library and card.recursive_tbd
tools/test.py score work/out/HW/runs/<commit>   # the same table as for the others
```

`card.inkling` and `card.qwen` have several steps of their own. `checks/v7/run.py --help` and `checks/v8/run.py --help` explain them.

## How it is scored

Each item of a test, such as a program, a function or a kernel, ends in exactly one of six ways:

| Outcome | Meaning | The test |
|---|---|---|
| **right** | The result is what the program means, or what the reference gives where that is the answer key | |
| **wrong** | Another result, without a message | fails |
| **refused** | The compiler stops with an error at a program that GCC builds right | fails |
| **unbuilt** | It crashes, does not link, or the program is too large for its memory. In files `not_built`, in the tables below "not built" | fails |
| **neither** | LLVM refuses it and GCC has no right result either. No failure, but always shown | |
| **not compared** | There is no result to compare with: the reference gives none or fails in the same way, the library skips the test, or the simulator lacks an instruction. In files `not_run`. Always shown | |

Each test below names a rule. [The rules](#the-rules) say which of its own numbers is which outcome, and "the rest" is what is left of the total. In `waits.random` a program that LLVM refuses counts as not compared, because GCC does not take part.

The rules:

- **A test passes only if wrong, refused and unbuilt are all 0.** Its own command also ends with 0, the numbers add up to the total, and something was right.
- There are two verdicts, pass and FAIL, and the exit code is 0 or 1. A run passes only if every test passes.
- **No number of failures is accepted,** and there is no option for one. A known issue is a failure, also one that is "decided". While there is one in a suite, the suite's verdict is FAIL, and the list says why.
- **A test that could not start, or left no numbers, fails.**
- Size, speed and numbers of instructions are measurements and no verdict. One exception is a requirement: `card.recursive_tbd` judges the speed of `recursive_tbd`.

One script can print a verdict of its own, by an older rule: `checks/v3/gen/run.py` can say OPEN. What `tools/test.py` says counts.

## How an issue is handled

1. A failure that fits no entry of `checks/issues.yaml` is printed as **NEW**, first. It gets an entry on the same day, or it is repaired.
2. An entry names the test, the text that shows it, the kind, the cause, who repairs it and its state. If the cause is not known, the entry says so.
3. A failure belongs to the first entry whose text it has. So the text has to be narrow: one that fits every failure of a test hides the next fault.
4. The entry goes when a full run no longer shows it. The runner prints **GONE** for it. The repair and its proof stand in [the log](log.md) or in a [finding](findings.md).
5. A fault that no test showed first gets a test. Its entry says "none yet" until then.

| Kind | Means | State | Means |
|---|---|---|---|
| wrong, refused, not built | The outcome with this name | open | Not repaired |
| simulator | The simulator lacks an instruction form that the card has | repaired in LLVM `pkg/...` | On that package's branch. The merged compiler still has it |
| slow | Right, and slower than the requirement allows | decided | It stays, for the reason under "Cause" |

## Adding a test

1. Put the script under `checks/` and an entry into `checks/tests.yaml` in the same commit. The head of that file explains each field.
2. The name says the area and the subject, such as `random.raw`.
3. If its numbers have other names than the outcomes above, the entry's `score` says which is which.
4. Run `tools/test.py doc`, then `tools/test.py check`. It fails if a script is neither a test nor in the list of helpers.

The packages' own checks, `./dev.sh <ID> check`, use the same scripts with other numbers of programs, for work on one package. A merge is judged by `tools/test.py run full`.

## Known issues

<!-- begin issues -->
| Issue | Test | Kind | Cause | Owner | State |
|---|---|---|---|---|---|
| **ISS-004** A vector value that lives across a call is refused, also if the called function uses no vector register | `random.raw_call` | refused | spec/interfaces.md, section 3, takes L0 to L7 as lost at every call. GCC builds such programs. Found by the assessment of 2026-12-28 | B3 | open |
| **ISS-003** Programs that GCC builds are refused with "more vector values are needed" | `random.*` | refused | The scheduler and the pinning pass do not find an order that fits in 8 registers, or hold a register longer than the rules ask (ADR-007) | B3 | open |
| **ISS-005** groupnorm_chunked_receiver is too large for the unpack processor, 1 test | `kernels.library` | not built | LLVM unrolls loops that have coprocessor instructions but no vectors (reports/C1.md) | C1 | repaired in LLVM pkg/C1 185a56c99, not merged. Its effect on speed is measured on the card first |
| **ISS-006** A product and an sfpadd_lv called by hand become one instruction, so the last bit differs | `sfpi.tests` | wrong | LLVM merges where GCC does not (MRG-105) | C1 | open |
| **ISS-007** Functions with the attribute rvtt_l1_ptr have another C++ name than with GCC | `sfpi.tests` | not built | GCC writes the attribute into the name and clang does not. Code of one compiler cannot call such a function of the other. No kernel does (spec/interfaces.md, section 12) | integrator | open, a decision is needed |
| **ISS-008** The simulator lacks the forms of SFPSETMAN, SFPGT and SFPLE that LLVM uses | `sfpi.tests` | simulator | On the card they give GCC's lanes with LLVM e79706929 (evidence/v2-20261228T093531Z-card-ea5fb19.json) | HW | open until the card has run them with the current compiler |
| **ISS-009** An instruction word that contradicts its own address | `sfpi.tests` | wrong | LLVM goes by the address, GCC by the word (spec/interfaces.md, section 9) | integrator | decided |
| **ISS-010** recursive_tbd is slower than with GCC | `card.recursive_tbd` | slow | No replay and more instructions of the RISC-V core in the math program (reports/C1.md) | C2 | open |
| **ISS-011** Two tests of LLVM fail in this build | `llvm.all` | wrong | FND-040. Both fail in the same way without the port | integrator | decided |
| **ISS-016** Four of Inkling's first five answers differ from GCC's | `card.inkling` | wrong | Not known. LLVM 2327fc593, 2026-12-28. The text stays fluent and parts from GCC's after 90 to 764 characters. GCC repeats itself. The kernel is found by swapping GCC's and LLVM's programs in halves | HW | open |
| **ISS-017** Two programs of the fast Qwen are too big for the engine | `kernels.build` | not built | LLVM's code for them is about 6 % bigger than GCC's. brisc_qwen38_prefill_vc ends 6,286 bytes behind its memory, brisc_qwen38_prefill 526. The engine refused the first on the card on 2026-12-28. GCC's have 3,784 and 4,168 bytes left | C1 | open |
<!-- end issues -->

## The tests

<!-- begin tests -->
### Encoding

| Test | What it compares | Suites | How it is scored |
|---|---|---|---|
| `encoding.words` | Every Tensix instruction, words and text both ways, against Tenstorrent's assembler and disassembler | quick, full | Rule 1 |
| `encoding.kernels` | The disassembly of every kernel that GCC built for Inkling and Qwen | full | Rule 2 |
| `encoding.gcc_text` | GCC's own assembly text through both assemblers | full | One answer: its command ends with 0 |
| `encoding.any_word` | Any 32-bit word through both disassemblers | full | One answer: its command ends with 0 |
| `encoding.inline` | Every inline assembly statement of the kernels through both assemblers | full | One answer: its command ends with 0 |

### LLVM's own tests

| Test | What it compares | Suites | How it is scored |
|---|---|---|---|
| `llvm.riscv` | LLVM's and clang's tests for RISC-V code, ours for Tensix among them | quick, full | The numbers in its last lines |
| `llvm.all` | All tests of LLVM, clang and lld that this build can run. They show whether the port broke something outside Tensix | full | The numbers in its last lines |

### C++, objects and linking

| Test | What it compares | Suites | How it is scored |
|---|---|---|---|
| `binary.abi` | Types, object layout, sections and calls, against GCC | quick, full | One answer: its command ends with 0 |
| `binary.float` | Hardware floating point and optimize("Os") for single functions, as tt-lab uses them | full | The numbers in its last lines |
| `binary.char_member` | A byte stored in a structure is there when the structure is read as words, also with -flto | full | One answer: its command ends with 0 |
| `binary.char_member_run` | The same programs on the simulator, with known answers | full | Rule 3 |
| `binary.runtime_words` | Instruction words built at run time are those of the same instruction with constants | full | One answer: its command ends with 0 |
| `binary.helpers` | tt-metal's helper objects, rebuilt, link with lld and GNU ld, with and without link-time optimisation | full | One answer: its command ends with 0 |
| `binary.moved` | tt-metal's loader takes programs that hold addresses of code, at two addresses, and they run | quick, full | The numbers in its last lines |

### Small vector programs with known answers

| Test | What it compares | Suites | How it is scored |
|---|---|---|---|
| `vector.hand` | The hand-written vector programs, against GCC and known answers | quick, full | Rule 3 |
| `vector.multiply` | One vector multiply, from C++ to the simulator | full | Rule 3 |
| `vector.v_if` | One value kept through a v_if, in every lane | full | Rule 3 |
| `vector.builtins` | The example program of every builtin, against GCC | quick, full | One answer: its command ends with 0 |
| `vector.constants` | Programmable constants that a loop changes, known answers | full | Rule 3 |
| `vector.orders` | Values change places between fixed registers and groups, in every order | full | Rule 3 |
| `vector.groups` | Lookups, swaps and transposes while all registers are in use | full | One answer: its command ends with 0 |
| `vector.muladd` | A sum assigned to the variable that holds the product, with and without a condition | full | One answer: its command ends with 0 |
| `vector.minus_one` | -1.0 gives the same bits as L10 with its sign changed (MRG-027) | full | One answer: its command ends with 0 |

### Tenstorrent's compiler tests

| Test | What it compares | Suites | How it is scored |
|---|---|---|---|
| `sfpi.tests` | Tenstorrent's own compiler tests are accepted or refused as they say, and each function gives GCC's lanes | quick, full | Rule 4 |

### Random programs

| Test | What it compares | Suites | How it is scored |
|---|---|---|---|
| `random.plain` | SFPI without conditions. GCC is the answer key | quick, full | Rule 5 |
| `random.conditions` | SFPI with conditions up to 6 deep. GCC is the answer key | quick, full | Rule 5 |
| `random.conditions_same` | The same 6,000 programs in every run, so that two compilers can be compared | full | Rule 5 |
| `random.ir` | LLVM IR with ordinary vector arithmetic, up to 7 live values. GCC gets the same calculation in SFPI | quick, full | Rule 5 |
| `random.ir_conditions` | LLVM IR with arithmetic inside conditions | full | Rule 5 |
| `random.registers` | Values in fixed registers. The meaning of the program is the answer key | full | Rule 6 |
| `random.config` | Configuration registers that the program changes. The meaning is the answer key | full | Rule 6 |
| `random.raw` | Raw instructions beside vector code while many registers are in use. The meaning is the answer key | quick, full | Rule 6 |
| `random.raw_kernel` | Raw instructions beside vector code in the sizes that real kernels have. The meaning is the answer key | quick, full | Rule 6 |
| `random.raw_chosen` | Raw instructions whose words a condition chooses at run time, beside vector code. The meaning is the answer key | quick, full | Rule 6 |
| `random.raw_replay` | Raw code with recordings, MOPs, assembly text and calls that the compiler cannot see into. The meaning is the answer key | quick, full | Rule 6 |
| `random.raw_call` | Vector values that live across a call. The meaning is the answer key | quick, full | Rule 6 |
| `random.raw_branched` | Raw instructions with an if/else around each word, beside vector code. The meaning is the answer key | quick, full | Rule 6 |
| `random.pushed` | Instructions that the program pushes itself, between vector code. The meaning is the answer key | full | Rule 7 |
| `random.masks` | Conditions. The mask model, the simulator and the meaning agree in every lane | full | Rule 8 |
| `random.l11` | What the program puts in L11 makes no difference to code that does not read it, headers of SFPI 7.67.0 | full | Rule 9 |
| `random.old_767` | Every form of SFPI with the headers of 7.67.0, which Inkling and Qwen use | full | One answer: its command ends with 0 |
| `random.old_776` | The same with 7.76.0, which tt-lab uses | full | One answer: its command ends with 0 |
| `random.repeat` | The compiler gives the same object for the same file every time | full | One answer: its command ends with 0 |

### Hardware waits

| Test | What it compares | Suites | How it is scored |
|---|---|---|---|
| `waits.rows` | A program for every row of spec/hazards.md. S1's checker finds no missing wait | quick, full | Rule 10 |
| `waits.random` | Random programs with branches, loops, calls and replays. S1's checker finds no missing wait | full | Rule 11 |

### Real kernels

| Test | What it compares | Suites | How it is scored |
|---|---|---|---|
| `kernels.build` | Every kernel of Inkling, Qwen, recursive_tbd and tt-lab builds, links, loads and is not much larger than GCC's | quick, full | Rule 12 |
| `kernels.gcc_size` | recursive_tbd built by GCC. The caches have no binary of it, and its size is needed for docs/what-works.md | full | Rule 13 |
| `kernels.lines` | The programs of tt-lab get their source lines, from a second build whose bytes are the same. kernels.waits needs them | full | One answer: its command ends with 0 |
| `kernels.waits` | S1's checker finds no missing wait of the compiler in the kernels that kernels.build has built | full | One answer: its command ends with 0 |
| `kernels.lost` | In the same kernels, S1's checker names the rule for every finding that it leaves out as impossible, and no step that adds ways removes one | full | One answer: its command ends with 0 |
| `kernels.gp` | The firmware sets the global pointer that S1's checker takes for these kernels | full | One answer: its command ends with 0 |
| `kernels.debug` | -g changes no byte that is loaded, in the same kernels | full | One answer: its command ends with 0 |
| `kernels.library` | Tenstorrent's 144,965 kernel library tests on the simulator end as with GCC (V4a) | full | Rule 14 |
| `kernels.metal` | 19 tt-metal operations with reader, writer and compute kernels give GCC's bits on the simulator (V4b) | quick, full | Rule 15 |

### The specs

| Test | What it compares | Suites | How it is scored |
|---|---|---|---|
| `spec.gcc_examples` | Every example of GCC's code in the specs, against GCC | self | Rule 16 |
| `spec.predictions` | GCC's mask code as the specs predict it | self | Rule 17 |
| `spec.gcc_waits` | Which waits GCC puts in and which it leaves out, three SFPI releases | self | Rule 18 |
| `spec.merge_values` | Which results merging changes, on special values | self | Rule 19 |
| `spec.instructions` | What instructions do on the simulator, as the specs say | self | Rule 20 |
| `spec.programs` | Programs of the specs with known answers, GCC at -O3 | self | Rule 3 |
| `spec.encoding` | The encodings in spec/instructions.yaml, against Tenstorrent's assembler | self | Rule 21 |
| `spec.sources` | Every instruction and every wait in the specs names a real source | self | Rule 22 |
| `spec.generated` | The generated LLVM files follow from the tables in spec/ | quick, full | One answer: its command ends with 0 |

### The tests themselves

| Test | What it compares | Suites | How it is scored |
|---|---|---|---|
| `self.gcc_both_sides` | Random programs with GCC on both sides agree. So a difference with LLVM is no fault of the test | self | Rule 5 |
| `self.planted_code` | Every planted fault in the code of random programs is found | self | One answer: its command ends with 0 |
| `self.gcc_faults` | GCC still has each fault that the random programs found, and LLVM does not | full, self | Rule 23 |
| `self.generator_ir` | The generator's LLVM IR means what the generator says | self | One answer: its command ends with 0 |
| `self.merging` | The rule that explains differences by merging accepts no other difference | self | One answer: its command ends with 0 |
| `self.draw` | A run without the conditions that were asked for fails | self | One answer: its command ends with 0 |
| `self.counts` | A refusal is counted apart from other failures and stays a failure | self | One answer: its command ends with 0 |
| `self.seams` | The count of places where raw and compiled code meet finds each planted form | self | One answer: its command ends with 0 |
| `self.shrink` | A failing program gets smaller and still fails | self | One answer: its command ends with 0 |
| `self.places` | Results never change places between programs of a group | self | One answer: its command ends with 0 |
| `self.sfpi_tests` | V2 finds each planted fault | self | One answer: its command ends with 0 |
| `self.library_rule` | V4a excuses a test only if it ends the same way with GCC on the same target | self | One answer: its command ends with 0 |
| `self.wait_checker` | S1's checker finds a missing wait planted for every row of spec/hazards.md, and is silent once the wait is there | self | Rule 24 |
| `self.wait_ways` | Random programs run step by step, and S1's checker has every step and every recorded instruction. It leaves out ways that it can show to be impossible | self | One answer: its command ends with 0 |
| `self.wait_judge` | The judge says of planted missing waits whose fault they are | self | Rule 25 |
| `self.trace` | The trace tool finds each planted fault, such as a broken link or an entry without a check | self | One answer: its command ends with 0 |
| `self.evidence` | The library that writes records | self | One answer: its command ends with 0 |
| `self.compiler_choice` | Every binary names the compiler that built it, and an unknown one is an error | self | One answer: its command ends with 0 |

### The repository

| Test | What it compares | Suites | How it is scored |
|---|---|---|---|
| `repo.trace` | Every ID, link and record holds together, and docs/status.md is up to date | quick, full | One answer: its command ends with 0 |
| `repo.catalogue` | Every script under checks/ is a test or a named helper, and docs/testing.md is up to date | quick, full | One answer: its command ends with 0 |
| `repo.comparison` | docs/what-works.md says what the newest records say | quick, full | One answer: its command ends with 0 |
| `repo.form` | No page has a paragraph over 50 words, a table cell over 40 or a table row that a stray \| splits (docs/STANDARD.md) | quick, full | One answer: its command ends with 0 |
| `repo.gcc_text` | No text of GCC in this repository or in the LLVM changes (REQ-019) | full | Rule 26 |

### The card

| Test | What it compares | Suites | How it is scored |
|---|---|---|---|
| `card.vector` | The hand-written vector programs on the card, two seeds, against GCC and known answers | card | Rule 3 |
| `card.waits` | The waits that LLVM puts in itself, against the same programs without them and with GCC's. The numbers are those of own_waits, three seeds. foreign, late and increment can make the test fail too | card | Rule 27 |
| `card.metal` | The 19 tt-metal operations on the card, all five processors from LLVM (V4b). A program that the gate refuses counts as wrong | card | Rule 15 |
| `card.recursive_tbd` | recursive_tbd, every frame and the final state against GCC. Counted in runs. Too many cycles a frame make the test fail too | card | Rule 28 |
| `card.library` | Tenstorrent's kernel library tests on the card, as far as the gate lets the programs through (V4a, small samples). Counted in tests, the record has the variants that ran | card | Rule 29 |
| `card.inkling` | Inkling's answers against GCC's, then its speed. Counted in answers. The speed and the rest of the comparison show in the exit code | card | Rule 30 |
| `card.qwen` | The fast Qwen's answers against GCC's, then its speed, with LLVM's firmware. Counted in answers. The speed and the rest of the comparison show in the exit code | card | Rule 31 |

### The rules

Which number of a record is which outcome. A word in quotation marks is the name of a count in the record.

| Rule | Record | Total | Right | Wrong | Refused | Not built | Neither | Not compared |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `v1` | "instructions" | the rest | failures |  |  |  |  |
| 2 | `v1.elfs` | "kernels" | the rest | failures |  |  |  |  |
| 3 | `v3` | "programs" | "agree" | the rest |  |  |  |  |
| 4 | `v2` | "tests judged by effect" + "functions run" + "functions not run" | "accepted or rejected as they say" + "functions that agree" | the rest |  |  |  | "functions not run" |
| 5 | `v3.random` | "programs" + "refused by GCC or not in the simulator" | "passed" | "other failures" | "refused for registers" |  |  | "refused by GCC or not in the simulator" |
| 6 | `v3.random` | "programs" + "refused for registers, GCC not right either" + "not in the simulator" | "passed" | "other failures" | "refused for registers" |  | "refused for registers, GCC not right either" | "not in the simulator" |
| 7 | `b4.pushed` | "programs" | "passed" | the rest | "refused for registers" |  | "refused for registers, GCC not right either" | "refused by GCC" |
| 8 | `masks.model` | "programs" | "passed" | the rest | "refused for registers" |  |  |  |
| 9 | `v3.l11` | "programs" + "no result" | "passed" | the rest |  |  |  | "no result" |
| 10 | `b6.rows` | "rows" | the rest | failures |  |  |  |  |
| 11 | `b6.fuzz` | "programs" | the rest | failures |  |  |  | "refused" |
| 12 | `v5` | "inkling" + "qwen" + "recursive_tbd" + "ttlab" + failures | "inkling" + "qwen" + "recursive_tbd" + "ttlab" |  |  | failures |  |  |
| 13 | `v5` | "recursive_tbd" + failures | "recursive_tbd" |  |  | failures |  |  |
| 14 | `v4a` | "tests" | "passed" | failures without "does not build" |  | failures with "does not build" |  | the rest |
| 15 | `v4b` | "programs" | "equal" | the rest |  |  |  |  |
| 16 | `s2.examples` | "examples" | "equal" | the rest |  |  |  |  |
| 17 | `s2.predict` | "predictions" | "equal" | the rest |  |  |  |  |
| 18 | `s2.waits` | "programs" | "as the spec says" | the rest |  |  |  |  |
| 19 | `s2.merge_values` | "rules" | "as the spec says" | the rest |  |  |  |  |
| 20 | `s2.sim` | "programs" | "as the spec says" | the rest |  |  |  |  |
| 21 | `s1.encoding` | "instructions" | the rest | failures |  |  |  |  |
| 22 | `s1.lint` | "instructions" + "hazard_rows" | the rest | failures |  |  |  |  |
| 23 | `v3.found` | "cases" | "passed" | the rest |  |  |  |  |
| 24 | `s1.test_check` | "planted" + "clean" | the rest | failures |  |  |  |  |
| 25 | `s1.test_judge` | "cases" | the rest | failures |  |  |  |  |
| 26 | `k1.gcctext` | "planted" | "found" | the rest |  |  |  |  |
| 27 | `own_waits` | "expressions" | the rest | "wrong_with_waits" |  |  |  |  |
| 28 | `v6` | "runs_test" | "runs_test_equal" | the rest |  |  |  |  |
| 29 | `hw_v4a_ran` | "tests" | "tests_passed" | the rest | "tests_refused" | "tests_does_not_build" |  | "tests_skipped" + "tests_not_reached" |
| 30 | `v7` | "answers" | "answers_equal" | the rest |  |  |  |  |
| 31 | `v8` | "answers" | "answers_equal" | the rest |  |  |  |  |
<!-- end tests -->
