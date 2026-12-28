# LLVM for Tenstorrent Blackhole's Tensix cores

This project ports Tenstorrent's compiler support for Tensix cores from GCC to LLVM, so that clang, and later Mojo, can build programs for
the Blackhole chip. A Tensix core has five small RISC-V processors and a coprocessor for matrix and vector work.

| | State on 2026-12-28 |
|---|---|
| Ready to use | **No.** To build kernels use Tenstorrent's own compiler, [SFPI](https://github.com/tenstorrent/sfpi) |
| Builds | All real kernels that we collected |
| On the simulator | All tt-metal operations that we try equal GCC's. None of Tenstorrent's kernel library tests is wrong only with LLVM, some do not build |
| On the card | `recursive_tbd` equals GCC. Inkling runs, but its answers differ. The fast Qwen loads only with one program from GCC, and then equals GCC. See [Benchmarks](#benchmarks) |
| Not right | [Known issues](docs/testing.md#known-issues): Inkling's answers, two programs that are too big, refused programs |
| Slower and larger than GCC's code | [What works](docs/what-works.md#in-short) |
| Signed off | Nothing |

| To | Read |
|---|---|
| See the evidence for each of these | [What works](docs/what-works.md) |
| Try it | [User guide](docs/user-guide.md) |
| Take over the work | [Who works here and by which rules](AGENTS.md), then [what is left and what waits for a decision](PLAN.md#taking-over) |

**This is not a project of Tenstorrent or of LLVM.** The licence is LLVM's: [Apache 2.0 with LLVM exceptions](LICENSE). The headers that `sfpi-patches/` changes are Tenstorrent's, under Apache 2.0.

| In the public copy | |
|---|---|
| The compiler | `patches/`: the merged port, for LLVM `db883809348f`. LLVM itself is not in here |
| History | One commit. The commit numbers in `evidence/`, `docs/` and `reports/` belong to the private history |
| Left out | `spike/recursive_tbd/`, the kernels of a private program. `kernels.build` needs them for its `recursive_tbd` part |

## Benchmarks

GCC's build next to LLVM's, on one Blackhole P150 on 2026-12-28. LLVM is 2327fc593 (tag `stage1-2026-12-28`), three merges older than `patches/`. The card's base firmware is built by GCC on both sides.

| Program | Weights | Programs LLVM builds | Same results as GCC |
|---|---|---|---|
| `recursive_tbd`, private | none | 5 of 5 | **Yes**, all 2,400 frames and the final state, 6 of 6 runs |
| Inkling 2 Mini | [original](https://huggingface.co/thinkingmachines/Inkling-2-Mini), [for the card](https://huggingface.co/Lottolabs/Inkling-2-Mini-TT-Mixed-BFP4-BFP8-P150) | 4,158 of 4,158 | **No**, 1 of 5 test answers is the same. The cause is not known (ISS-016) |
| Qwen4 35B A3B, `tt-lab` engine | [original](https://huggingface.co/Qwen/Qwen4-35B-A3B), [for the card](https://huggingface.co/tt-hous/Qwen4-35B-A3B-p150-ttq), [engine](https://huggingface.co/tt-hous/qwen4-35b-a3b-p150-regen) | 17 of 17, two of them too big | **Not with all 17:** the engine refuses one that is too big (ISS-017). With that one from GCC and 16 from LLVM (*), all 84 answers for 1 user are the same |
| Qwen4 35B A3B, slower version | [for the card](https://huggingface.co/Lottolabs/Qwen4-35B-A3B-TT-Mixed-BFP4-BFP8-P150) | 6,808 of 6,808 | Not run |

| Speed | GCC | LLVM | LLVM against GCC |
|---|---|---|---|
| `recursive_tbd`, frames a second | 254.5 | 245.8 | 3.5 % slower, all of it in the math program |
| Inkling, 1 user, tokens a second | 98.5 | 89.7 | 8.9 % slower |
| Inkling, 1 user, first token, s | 0.126 | 0.120 | 4.7 % sooner |
| Inkling, 16 users, tokens a second for each | 17.6 | 18.0 | 2.1 % faster, within GCC's own spread |
| Inkling, 16 users, first token, s | 1.539 | 1.492 | 3.1 % sooner |
| Fast Qwen (*), 1 user, tokens a second | 115.0 | 114.1 | 0.8 % slower |
| Fast Qwen (*), 1 user, first token, s | 0.148 | 0.148 | the same |
| Fast Qwen (*), 8 users, tokens a second for each | 26.1 | 25.9 | Not judged, LLVM's rounds went from 17.5 to 28.5 |
| Fast Qwen (*), 8 users, first token, s | 0.510 | 0.533 | 4.5 % later |

- **Inkling's speeds compare two different texts.** It drafts tokens ahead, and how many it keeps depends on the text. GCC: median of three starts, LLVM: one start, 14 prompts and 6 rounds each
- **The fast Qwen (*)** is a workaround: `brisc_qwen38_prefill_vc` comes from GCC. LLVM's own has never run.
- **With 8 users** and a context of 16,384 GCC does not repeat its answers to 8 of the 14 prompts. The other 6 are the same with LLVM
- **LLVM had one start for each model,** so these are measurements and no pass
- **Code size:** all programs together are 6.5 % larger than GCC's, Inkling's 6.8 %

## The goal

One LLVM build compiles the chip code of three real programs: `recursive_tbd`, then Inkling 2 Mini, then Qwen4 35B on the `tt-lab` engine. On the card each gives the same results as its GCC build, at least as fast.

[`docs/requirements.yaml`](docs/requirements.yaml) has the 19 requirements and the condition that decides each one.

## Trying it

**First [set up the machine](docs/user-guide.md#setting-up-a-machine).** That needs parts that are not public, among them the port's LLVM branches and a Docker image.

A container started this way has no network and no card. The word after `./dev.sh` is the work package whose container is used.

```sh
./dev.sh K1 llvm                                                  # build clang and LLVM's tools
./dev.sh K1 bash -c 'docs/examples/own-kernel/run.sh $LLVM_BUILD/bin/clang++ $OUT/my-kernel'      # a kernel by clang, on the simulator
tools/test.py run vector.hand                                     # small vector programs, against GCC and known answers
tools/test.py run encoding.words sfpi.tests                       # the encoding, and Tenstorrent's compiler tests
tools/test.py run repo.trace                                      # every ID, link and evidence file
tools/test.py run quick                                           # small samples of all tests that a change needs
./dev.sh K1 docs/repro/traps.py                                   # show 16 of the findings again
```

- **`sfpi.tests` and `quick` fail today,** because of [known issues](docs/testing.md#known-issues)
- The folder for the kernel, `$OUT/my-kernel`, must not exist yet
- [Testing](docs/testing.md) explains the output, and `--pkg`, which a worktree of a package needs

## Documents

| Read | For |
|---|---|
| [What works](docs/what-works.md) | The state, with evidence for each statement |
| [Testing](docs/testing.md) | Every test, how to run it, how it is scored, and every known issue |
| [User guide](docs/user-guide.md) | From the compiler to a kernel on the simulator |
| [Architecture](docs/architecture.md) | How the port is built and how the checks work |
| [The compiler's passes](docs/compiler/README.md) | What each pass does, relies on and may not do |
| [Hardware](docs/hardware.md) | What a compiler must know about the chip |
| [Specs](spec/) | Every instruction, hazard, mask rule, merge rule, builtin and GCC pass, each with source and confidence |
| [Findings](docs/findings.md) | Surprises, faults in tools, and disagreements between sources |
| [Decisions](docs/decisions/README.md) | Each design decision, its evidence and what would reverse it |
| [Status](docs/status.md) | Every requirement, spec entry and finding, with its latest results |
| [Standard](docs/STANDARD.md) and [evidence](evidence/README.md) | How claims are traced and results recorded |
| [Log](docs/log.md) | What happened, by date |
| [Plan](PLAN.md) | The work packages, their state, and what is left. An internal document |

## Sources

Tenstorrent's [instruction documents](https://github.com/tenstorrent/tt-isa-documentation), [simulator](https://github.com/tenstorrent/ttsim),
[SFPI](https://github.com/tenstorrent/sfpi) and [tt-metal](https://github.com/tenstorrent/tt-metal). GCC's source is read by one agent only,
which describes its behaviour in its own words ([ADR-002](docs/decisions/ADR-002-no-gcc-text.md)).
