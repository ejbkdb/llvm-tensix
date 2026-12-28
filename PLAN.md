# Tenstorrent's GCC backend, ported to LLVM: execution plan

For the agents that do the work, each in its own container.

| | |
|---|---|
| Rules every agent follows | [`AGENTS.md`](AGENTS.md) |
| One brief per package | [`packages/`](packages/) |
| What is left in this stage | [Below](#what-finishes-this-stage) |
| Taking over the work | [Below](#taking-over): first day, unmerged branches, decisions that wait, what is outside git |
| Results so far | [What works](docs/what-works.md) |
| Where this fits with Mojo and MAX | [`../tt-mojo/PLAN.md`](../tt-mojo/PLAN.md) |

## Goal

LLVM builds every Blackhole kernel that Tenstorrent's GCC builds, and the results are the same. Wormhole and Quasar are not in this plan. One compiler build passes all three:

| | On the card, chip code built by LLVM | Passes if |
|---|---|---|
| **First finish line** | Your `recursive_tbd` (`k22-r16`), all five programs, at 8192 × 8140 on 110 cores | Frame for frame the output of the GCC build, and at least as fast, measured in the same session |
| **Sign-off, first model** | Inkling 2 Mini | The same tokens as its GCC build, and at least as fast |
| **Sign-off, second model** | Your fast Qwen4 35B (`tt-hous`, the `tt-lab` engine) | The same |

## How this plan stops wrong work

| Rule | How |
|---|---|
| **GCC is the answer key** | We have the compiler, its source and its own tests. Every package is checked against it |
| **Checks exist before code** | H0, S1 and T1 prove them first. No agent writes or edits the check that judges its own compiler code |
| **Interfaces come before the parallel work** | K1 creates every shared file and an empty slot for each pass. Later packages fill their own files |
| **One agent merges** | The integrator re-runs the checks from a clean build. An agent's own "it passes" does not count |
| **Hardware follows every merge** | A separate agent repeats on the card what passed on the simulator |
| **Everything is traceable** | By ID ([`docs/STANDARD.md`](docs/STANDARD.md)). A script fails when a link is missing |

## The answer key

| Check | What it compares | Size |
|---|---|---|
| **V1 Encoding** | Our assembler and disassembler against Tenstorrent's | 137 instructions in Tenstorrent's table |
| **V2 GCC's own tests** | Tenstorrent's compiler tests: same accept or reject, instruction counts, and same lanes when run | 116 of 226 apply: 109 name Blackhole, 7 name no chip |
| **V3 Same result** | Random vector programs built by both compilers, run on the simulator, every defined lane compared bit for bit | Generated, seeds recorded |
| **V4 Real programs** | On the simulator, whatever passes with GCC must pass with LLVM: (a) Tenstorrent's kernel library tests, (b) tt-metal programs with readers and writers, through tt-metal's own loader | (a) 138 test files, all chips. (b) chosen by H0 |
| **V5 Real kernels** | Inkling's cached kernels (4,200 programs), the slower Lottolabs Qwen's (6,809, extra coverage only), the 5 `recursive_tbd` programs, and all `tt-lab` firmware programs | Compile, link, loader accepts, size |
| **V6 Card** | `recursive_tbd` on the card | First finish line |
| **V7 Inkling** | The full model on the card, token for token | Final sign-off, first model |
| **V8 Qwen** | The full model on the card, token for token | Final sign-off, second model |

## Packages

| Phase | Package | Delivers | Needs | State |
|---|---|---|---|---|
| 0 | [H0 Harness](packages/H0.md) | Container, pinned versions, checks V1 to V5 proven with GCC on both sides, V6 to V8 written | nothing | Finished |
| 0 | [H1 GCC's own tests](packages/H1.md) | Check V2 | `base` | Finished |
| 1 to 6 | [HW Hardware tester](packages/HW.md) | Card tests of every merge, then G1 to G3 | `base` | Runs beside the others |
| 0 to 6 | [D1 Documentation](packages/D1.md) | Documents, decision records and the traceability check | `base` | Runs beside the others |
| 1 | [S1 Instruction table](packages/S1.md) | One table of all instructions and hazards, and the hazard checker | `base` | Finished |
| 1 | [S2 GCC behaviour](packages/S2.md) | What each GCC pass and builtin does, in words and examples | `base` | Finished |
| 1 | [T1 Program generator](packages/T1.md) | Random programs for V3, and the lane mask model | `base`; S2 to finish | **Open** until its check passes. Works, extended for each new kind of fault |
| 1 | [J1 Mojo check](packages/J1.md) | Proof that Mojo builds with a patched LLVM | `base` | Finished |
| 2 | [K1 Skeleton](packages/K1.md) | Shared files, registers, all instruction definitions, empty slots for passes | H0, H1, S1, S2 | Finished |
| 3 | [B1 Assembler](packages/B1.md) | V1 passes | K1 | Finished |
| 3 | [B2 RISC-V side](packages/B2.md) | Reader, writer, unpack and pack programs build, link and run | K1 | Finished |
| 3 | [B3 Vectors](packages/B3.md) | Vector values, registers, arithmetic, no spilling | K1, T1 | **Open:** the refused programs (ISS-003, ISS-004) |
| 3 | [B4 Lane masks](packages/B4.md) | `v_if` and friends, correct at any nesting | K1, T1 | **Open** for refused programs. No wrong result known |
| 3 | [B5 Clang](packages/B5.md) | All builtins and vector types, SFPI headers accepted | K1 | **Done**, words chosen at run time too |
| 3 | [B6 Hazards](packages/B6.md) | Required waits and hardware bug workarounds | K1 | **Done** |
| 3 | [B7 Refused by the gate](packages/B7.md) | The 18 programs of Inkling that the gate of the card keeps back | K1 | **Done** by the gate's new rule. Its branch is parked |
| 4 | [C1 Merging](packages/C1.md) | GCC's instruction merging rules | all of B | **Open:** a rule for loops waits for the card (ISS-005). Load latency and `-g` are in |
| 4 | [C2 Replay and size](packages/C2.md) | Replay buffer, constant loading, mask cleanup, code size | all of B | Not started |
| 4 | [C3 Whole library](packages/C3.md) | V4 and V5 pass | all of B | Not started |
| 5 | [G1 Card gate](packages/G1.md) | First finish line | C1, C2, C3 | Not started |
| 5 | [J2 Mojo vectors](packages/J2.md) | Mojo's own vector code runs through this backend | J1, C3 | Not started |
| 6 | [G2 Inkling gate](packages/G2.md) | Final sign-off, first model | G1 | Not started |
| 6 | [G3 Qwen gate](packages/G3.md) | Final sign-off, second model | G2 | Not started |

    base ─┬─ H0, H1 (the rest of the checks) ─┐
          ├─ S1 ─┬────────────────────────────┴─ K1 ─ B1 to B6 ─┬─ C1 ─┐
          ├─ S2 ─┤                                              ├─ C2 ─┼─ G1 ── G2 ── G3
          ├─ T1 ─┘                                              └─ C3 ─┴─ J2
          ├─ J1
          └─ HW: tests on the card from the start, all the way through

- `base` means that the container, `dev.sh`, the pinned versions and the first checks work
- At most six package agents run at once, plus the hardware tester, documentation and the integrator

## What finishes this stage

**Closed for now by the user on 2026-12-28.** The state is tag `stage1-2026-12-28` here and in LLVM. Nobody works on it at the moment.

One rule decides what is worth doing: **GCC's build does it right and ours does not.** A gap that both have, such as a wait missing in Tenstorrent's own source, is no task.

| | What | Finished when |
|---|---|---|
| 1 | Merge the [branches that wait](#taking-over), in the order given there | One full run without a wrong result, then one frozen compiler. For B3, B5 and B6 done on 2026-12-28, not frozen |
| 2 | Inkling's answers: 1 of 5 equals GCC's (ISS-016). Swap GCC's and LLVM's programs in halves until the kernel is found | 100 answers equal GCC's |
| 3 | The fast Qwen's firmware: two of 17 programs are too big for the engine (ISS-017). Make LLVM's code smaller, by a rule for all programs | `kernels.build` passes, the engine loads all of them and answers as with GCC |
| 4 | A vector value that lives across a call that is not inlined (ISS-004). Start from GCC's rule | The programs of `random.raw_call` that GCC builds right are built |
| 5 | The other refused programs (ISS-003), above all an if/else around raw words. `checks/v3/gen/refusals.py` sorts them by cause | None is refused that GCC builds right |
| 6 | `groupnorm_chunked_receiver` (ISS-005), the merge in V2 (ISS-006), the four names (ISS-007) | Repaired or decided |
| 7 | The three programs on the card with that compiler: `recursive_tbd`, Inkling, the fast Qwen | Same answers as GCC's build, and at least as fast |

## Taking over

| First day | |
|---|---|
| 1 | [Set up the machine](docs/user-guide.md#setting-up-a-machine) |
| 2 | `tools/test.py run quick`. Each failure has to belong to a [known issue](docs/testing.md#known-issues) |
| 3 | Read [`AGENTS.md`](AGENTS.md), then the brief, the report and the progress of the package that you continue |
| 4 | Go on with the [first open item](#what-finishes-this-stage) |

**Work that is not merged.** Newest state: `progress/<ID>.md` on the package's own branch, for example `git show pkg/C1:progress/C1.md`. On `main` it is older.

| Order | Branch | Here | In LLVM | State |
|---|---|---|---|---|
| 1 | `pkg/HW`: the gate lets a pair pass that GCC's program has from the same lines | yes | | @HW@ |
| 2 | `pkg/C1`: unrolling rule at `-O3` | yes | 185a56c99d54 | Waits for a comparison of `recursive_tbd`'s cycles on the card. Smaller code, so perhaps a part of ISS-017 |
| | `pkg/B6-mop`, `pkg/B7`, `trial/HW-l1-latency` | | | Parked, never merged as they are |

This list is from 2026-12-28. `git branch -a --no-merged main` and `git -C work/llvm-project branch --no-merged tensix` give today's.

**Decisions that wait for the user:**

| Question | More |
|---|---|
| Do S1's six findings about waits in Tenstorrent's kernels and documents go to Tenstorrent? | [S1's report](reports/S1.md), request 7 |
| Is Tenstorrent asked whether it has an LLVM backend of its own? | [Below](#what-is-not-yet-proven) |

ISS-007, the four names with `rvtt_l1_ptr`, waits for the integrator.

**What is not in this repository:**

| What | Needed for |
|---|---|
| The port's LLVM branches, the images, the reference folders, the kernels of the three programs | Building and testing. [Where each comes from](docs/user-guide.md#setting-up-a-machine) |
| `recursive_tbd`, and the script that locks the card | G1 |
| Inkling's weights and the user's launcher | G2 |
| The user's patched `tt-lab` source, Qwen's weights and the launcher | G3 |
| `work/out/`: output of runs, frozen compilers | Nothing. The records that count are in `evidence/`, the rest can be made again |

**The card** also serves the user's Qwen model. [HW's brief](packages/HW.md#knowing-the-state-of-the-card) says how to see who uses it, how to lock it, what may be stopped and how to give it back.

## Fixed decisions

Agents do not reopen these. A change goes through the integrator. [The table of ADR-001 to ADR-016](docs/decisions/README.md) says each in one line, and the records give the reasons.

## Traps already found

| Trap | Defence |
|---|---|
| Old GCC-built kernels in tt-metal's cache make an LLVM run look correct | Every run uses an empty cache, and the check reads the compiler name inside each binary |
| A compiler switch that quietly falls back to GCC | The wrapper has no fallback: it fails |
| Clang treats unknown builtins as ordinary functions, so "it compiles" proves little. The `recursive_tbd` math program came out at 561,700 bytes against GCC's 6,140 | V5 also requires linking, with zero undefined functions |
| GCC ignores its own switch for turning merging off | Use `-fdisable-tree-rvtt_combine`, which works |
| tt-metal's helper objects hold only GCC's internal link-time data, no machine code, so LLVM-built kernels cannot link to them | B2 rebuilds them |
| tt-metal's loader rewrites every kernel and assumes GCC-shaped code | V5 runs that step on every kernel |
| Tenstorrent's kernel library tests never build a reader or writer | V4 part (b) does |
| GCC-built kernels contain missing waits in hand-written code | S1 classifies them. They never remove a row from the hazard table |
| Simulator gaps: `SFPLOADMACRO` is not modelled, and other instructions may be missing. Five Inkling compute kernels use it | H0 lists them. HW tests those on the card. G2 runs Inkling's |
| Simulator timing is not the chip's, so missing waits may still pass | B6 is checked against the hazard table, and HW tests every row on the card |
| Five SFPI versions are in play: 7.67, 7.76, 7.94, 7.95 and 8.7 | Decision 10 says which one judges what |
| `tt-lab` uses hardware floating point and a GCC-only "optimise for size" attribute that clang ignores | K1 and B2 support both, and V5 builds that firmware within its size limits |
| The card is in daily use by the user's Qwen server | HW reads the server's live state, stops it only when idle and jobs are ready, and restarts it as soon as the queue is empty. The user agreed to this |
| A pass written for one program shape | V3 uses fresh random seeds at every merge |

## Containers and machine limits

256 threads and 184 GB of memory, about 90 GB of it free when this was written.

| What | Rule |
|---|---|
| Containers | One image, `tt-llvm-dev`. One container and one git worktree per package, no network inside |
| Files | Builds go under `work/`, never `/tmp`, which is held in memory and nearly full |
| Memory | `dev.sh` starts a container only when its `MEM` and 8 GB more are free, and says so while it waits. The user's other work can take 100 GB, so ask for what a run needs, not for more |
| Compiler cache | Shared by all. The integrator's build fills it, and a package's first build then reuses about 99 % |
| The card | Only the hardware tester touches it, through the card lock. It also runs G1, G2 and G3. Nothing writes the card's flash |

| Job | Limits |
|---|---|
| Default | 32 threads, 14 GB |
| `./dev.sh <ID> llvm`, by itself, enough for an empty cache | 24 threads, 24 GB |
| Full V4a | `CPUS=48 MEM=22g` |
| A build with an empty cache at 40 threads | `MEM=44g` |
| LLVM's unit tests, if the cache does not have them | Up to 30 GB at 24 threads |

## Repositories and commits

| Repository | Holds | Branches |
|---|---|---|
| This one | Plan, briefs, specs, checks, container, reports | `main`, `pkg/<ID>` |
| `work/llvm-project` | LLVM at the pinned commit | `tensix`, `pkg/<ID>` |

| Tag, set by the integrator | Means |
|---|---|
| `done/<ID>` | The package is finished and merged. Set now: H0, H1, S1, S2, J1, K1, B1, B2 |
| No `done/<ID>` | It is taken away if the package's check fails later, and set again only with a check that passes |
| `hw/<ID>` | The merge also passed on the card. Set now: K1 |
| `phase3` | All of phase 3 is merged and its "Merged" checks pass. It opens phase 4 |

`tools/export-patches.sh` exports the LLVM branch as a patch series to `patches/`, which Mojo uses. It leaves out the tests and all that is not merged.

To hand over the LLVM branches, make the file that the user guide asks for. **Give it to a person and do not publish it:** its commits hold a mail address.

```sh
. ./pins.env
git -C work/llvm-project bundle create "$PWD/work/tensix-llvm.bundle" ^$LLVM_COMMIT --branches
```

## Decision points

| After | Question | If the answer is no |
|---|---|---|
| H0 | Do GCC-built kernels pass V4, and 20 hand-written V3 programs, on the simulator here? | Stop. Move those checks to the card, with your approval, before any compiler work |
| J1 | Does Mojo build with a patched LLVM? | The LLVM port continues. The Mojo plan is revised |
| K1 | Can one vector operation go from C++ through to a correct result on the simulator and the card? | Fix the interfaces before starting the six parallel packages |
| Phase 3 | Do all "Merged" checks pass, with fresh seeds for V3, on the simulator and the card? | No phase 4. The failing package reopens |
| C2 | Does every `recursive_tbd` program fit its memory, and is it close to GCC's size? | C2 stays open |

## What is not yet proven

| Question | State |
|---|---|
| Inkling and Qwen with LLVM's kernels on the card | Open |
| Mojo's own vector code (J2) | Open |
| Does Tenstorrent have a private LLVM backend? | Not known. Its public issues and repositories show none |

What has been shown is in [what works](docs/what-works.md).

## The public copy

Decided by the user on 2026-12-28: `llvm-tensix` on GitHub, with LLVM's licence.

| Rule | How |
|---|---|
| No personal address, no private history | Each publication is a commit of its own with the files of `main`, under GitHub's no-reply address |
| No text of GCC (REQ-019) | `checks/K1/gcctext.py --test` passes first |
| No private program | `spike/recursive_tbd/` stays out |
