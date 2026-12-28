# Documentation and traceability standard

Every fact, line of compiler code and test result in this project can be followed in both directions:

    source of the fact -> spec entry -> code -> check -> recorded result on the simulator and the card

A reader who doubts a statement can reach the evidence for it. A reader who changes a spec entry can find all code and checks
that depend on it.

## IDs

Every spec entry has an ID. IDs never change meaning and are never reused. A removed entry stays, marked `retired`, with the reason.

| Prefix | One per | Defined in | Written by |
|---|---|---|---|
| `REQ-` | Goal the project must meet | `docs/requirements.yaml` | Integrator, D1 |
| `INS-` | Instruction, for example `INS-SFPMAD` | `spec/instructions.yaml` | S1 |
| `HAZ-` | Missing hardware wait, for example `HAZ-012` | `spec/hazards.md` | S1 |
| `BLT-` | Compiler builtin, for example `BLT-sfpmad` | `spec/builtins.yaml` | S2 |
| `PAS-` | GCC pass, for example `PAS-live` | `spec/passes/` | S2 |
| `MSK-` | Lane mask rule | `spec/masks.md` | S2 |
| `MRG-` | Instruction merge rule | `spec/merging.md` | S2, C1 for the port's own |
| `ADR-` | Design decision | `docs/decisions/` | Integrator, D1 |
| `FND-` | Finding: a surprise, a fault in a tool, or a disagreement between sources | `docs/findings.md` | Reported by anyone, entered by D1 |

Each spec entry states its **source**: document and line, the program that shows it, or the card run that measured it. It also states
its **confidence**: `documented`, `measured`, or `inferred`. Inferred entries are listed as open until measured.

## In code

- Compiler code that exists because of a spec entry names it in a comment: `// Spec: HAZ-012`. One mention where the rule is
  implemented, not on every line.
- Comments explain why, not what. Each new file starts with a paragraph saying what it does, what it relies on and what it leaves out.
- LLVM code also meets LLVM's own rules: coding style, a regression test for each behaviour, entries in `RISCVUsage`, the
  release notes and clang's builtin documentation.

## In checks

- Every check says which IDs it covers. A generated check lists them in its output.
- An ID with no check is a gap. The status page shows it as one.
- **Each item of a test ends in one of six outcomes, and a test in one of two verdicts, pass or FAIL.** [Testing](testing.md#how-it-is-scored) defines them.
- A program that GCC builds and LLVM refuses is a failure like a wrong result. No check has a number of failures that it accepts, and no document
  calls one acceptable.
- Every test has one entry in [`checks/tests.yaml`](../checks/tests.yaml), and is called by its name there. Every known failure has one in [`checks/issues.yaml`](../checks/issues.yaml). [Testing](testing.md) shows both and says how to run them.

`V1` to `V8` are the older names, which requirements, the plan, reports and records still use:

| Name | Tests in the catalogue |
|---|---|
| V1, encoding | `encoding.words`, `encoding.kernels` |
| V2, Tenstorrent's compiler tests | `sfpi.tests` |
| V3, the same result in every lane | `vector.*`, `random.*`; on the card `card.vector` |
| V4a, Tenstorrent's kernel library tests | `kernels.library`; on the card `card.library` |
| V4b, tt-metal operations | `kernels.metal`; on the card `card.metal` |
| V5, real kernels build and load | `kernels.build` |
| V6, `recursive_tbd` | `card.recursive_tbd` |
| V7, Inkling | `card.inkling` |
| V8, Qwen | `card.qwen` |

## Evidence

A result that counts, meaning one behind a tag, a merge or a published number, is saved as a small JSON file in `evidence/`, with:

- the check, exact command, seed, target (`simulator`, `card`, or `none` when nothing is run on either) and time in UTC
- commits of this repository and of LLVM, compiler name and version read from the binaries, container image ID, simulator version or
  card firmware version
- result, counts, list of failures, IDs covered
- name and SHA-256 of the full log, which stays in `work/evidence/`

| Case | Rule |
|---|---|
| A failed run | Is saved too |
| A newer run | Gets a new file. Evidence is never edited, and `tools/trace` fails if a file no longer has the bytes it was first committed with |
| A number in a document | Links to its evidence file. Without a record the text says so: "no record", "a trial", or the report that it comes from |
| A number that compares GCC and LLVM | Stands in [what works](what-works.md), generated from the records. Other pages link to it |
| A run that turns out to be wrong, such as a false pass or a wrong ID | Is **withdrawn**, not deleted: `evidence/withdrawn.yaml` names it, with date, reason and the file that replaces it once there is one |
| A withdrawn run | Counts for no ID, and no document may cite it for a number. The status page lists it. `tools/trace` fails if reason or date is missing, or a named file does not exist |

## Commits

- The message says what now works, why the change was needed, which check shows it, and the IDs concerned.
- LLVM commits are kept as a clean series, each one building and passing its own tests, fit to be sent upstream.

## Documents

| Document | Reader | Kept by |
|---|---|---|
| `README.md` | Anyone: what this is, what works today, how to try it | D1 |
| `docs/what-works.md` | Anyone: what can be relied on today, beside GCC, each statement with its record. The comparison in it is generated | Integrator, D1 |
| `docs/testing.md` | Everyone who runs a test: all tests, how to run and score them, the known issues. Its tables are generated | Integrator, D1 |
| `PLAN.md` | Agents: goal, packages and their state, what finishes this stage | Integrator |
| `docs/architecture.md` | Compiler engineers: how the port is built and why | D1, from each package's notes |
| `docs/compiler/` | Compiler engineers: what each pass does, compared with the code of a named commit | D1 |
| `docs/user-guide.md` | Kernel developers: building kernels with it, limits, error messages | D1 |
| `docs/hardware.md` | Anyone programming the chip: what we learned about it, including what is documented nowhere else | D1, from S1 and HW |
| `docs/findings.md` | Everyone: surprises, each with proof and who repeated it | D1, from the reports |
| `docs/status.md` | Everyone: generated table of each ID, its code, checks and latest results | Generated, never edited |
| `docs/log.md` | Future maintainers: dated record of what happened, including dead ends | Integrator |
| `docs/decisions/` | Maintainers: each decision, its alternatives, its evidence and what would reverse it | Integrator, D1 |

## Form of a page

`tools/form.py` checks the lengths (test `repo.form`). [What works](what-works.md) is the example.

| Rule | Limit |
|---|---|
| A new page needs a reason why no present page can hold it. A new form replaces the old text, in the same commit | |
| A page starts with what it is for and a table with its main facts | 2 sentences in front of the table |
| Things of one kind, with the same facts about each, are rows of a table | From 3 things on |
| A paragraph or a list item says one thing | 50 words |
| A table cell holds a fact, not a story. A `\|` in it is written `\\|`, also in backticks | 40 words |
| A number, command or rule stands in one place, other pages link to it. Numbers of results are generated | 1 place |
| How something was found, tried and corrected goes into `docs/log.md` or the report, not on the page | |
| Proof is a link to a record, a test or a commit | |

A shorter text may not say more than the longer one did: what was not tested, "possible" and "on the simulator" stay in.

## Writing rules

- A page describes the compiler that is merged now. What is no longer true is taken out or corrected, not kept with a note beside it. A merge that changes behaviour changes the page too.
- State what was measured, how, and what was not tested. "Compiles", "runs on the simulator" and "runs on the card" are different claims.
- Plain, short sentences. Define a chip term the first time it is used.
- Nothing private in `docs/`, `spec/`, `evidence/`, code or LLVM commits: no home folder paths, host names, addresses, serial numbers
  or user prompts. Plans and briefs are internal and may name local paths.
- Give credit and respect licences: name the document or tool a fact came from. No GCC source or test text.
