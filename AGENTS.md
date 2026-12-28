# Rules for every agent

Read this file, your brief in `packages/<ID>.md`, and the "Traps" in `PLAN.md` and the table in [`docs/decisions/README.md`](docs/decisions/README.md). Do not start until
every package your brief needs has its `done/<ID>` tag (`base` is a tag of its own).

## Who works here

| Name | Who |
|---|---|
| B3, HW, D1 and the like | Work packages. An AI agent works on each, in its own session, worktree and container. `packages/<ID>.md` is its brief |
| Integrator | An AI agent too. It gives out the work, and is the only one who merges |
| The user | The person whose project this is. Decides at the decision points in `PLAN.md`, and on the licence, publishing and contact with Tenstorrent |

## Work

1. Do only what your brief says. Ideas outside it go in your report, not in code.
2. Run everything through `./dev.sh <ID> <command>`, which starts your container with your worktree. Install nothing on the host. No network, except J1 in its own container. Only HW touches the card, and runs G1, G2 and G3.
3. Edit only the paths your brief lists under **Owns**. A change elsewhere is a request in your report. The integrator makes it.
4. Never edit a check, an expected result, model or skip list to make something pass. A check you believe is wrong is a
   request to the integrator, with evidence.
5. Fix causes. Do not add a special case for one test, a fallback, or a guard around a wrong result.
6. Do not copy or translate GCC source or test text into this repository or LLVM. Only S2 may open GCC's source.
7. Stop only what you started, by container name or by a process ID you saved when you started it. Never stop a process found by a
   name search, and never a parent process: the parent of a background job can be the user's whole login session.
8. Leave every step able to be interrupted: commit working states often, and write long results to files as they arrive.

| To | Run |
|---|---|
| Build LLVM | `./dev.sh <ID> llvm` |
| Run only your own tests, while you work | `$LLVM_BUILD/bin/llvm-lit <folder>` |
| Run a check that uses `ninja check-clang-...` or `check-llvm-...`, which also build LLVM's unit tests | `CPUS=24 MEM=30g ./dev.sh <ID> check` |

## Document

Follow [`docs/STANDARD.md`](docs/STANDARD.md). It is part of being finished, not a later step. Give every spec entry an ID and a source,
name the ID in code and checks, and explain why in comments. Put surprises in your report under "Findings", with proof.

## Commit

9. Commit to `pkg/<ID>` each time something new works, in whichever repository changed. Small commits. The message starts
   with `[<ID>]` and says what now works and which check shows it.
   - A test that you add gets its entry in `checks/tests.yaml` in the same commit. No test accepts a number of failures.
   - A failure whose cause you know gets an entry in `checks/issues.yaml`.
10. Never commit to `main` or `tensix`, never rewrite commits already merged, never push.
11. Update from `tensix` at the start of each session and before asking for a merge.

## Report progress

Keep `progress/<ID>.md` on your branch up to date. The user, the integrator and your own next session read it.

- Start by listing every item of your brief's "Do" and "Finished when" as a checkbox
- Update it when you start an item, finish one or get stuck, and commit it with the work

`./progress.sh` reads this format:

    Now: one line, what you are doing
    Next: one line
    Blocked: no

    - [x] Finished item. The command that shows it, its result, and the commit or evidence file
    - [ ] Open item

Tick an item only after its command has passed. Only the integrator can call a package verified.

## Finish or stop

12. **Finished:** `./dev.sh <ID> check` passes from a clean build. In phase 3 that means the "Alone" checks. Write `reports/<ID>.md` and stop.
13. **Blocked:** after three different failed attempts at the same problem, commit, write the report and stop.
    Do not work around it.
14. The report has six parts: what works, the exact check command and its output, what does not work, requests to the
    integrator, findings with proof, and anything the next package must know. State failures plainly. "Compiles" is not "works".

## Integrator

The integrator writes no features. For each finished package:

1. Check that the branch changed only paths it owns.
2. Merge into `tensix` or `main`, one package at a time.
3. Rebuild from clean. Run that package's check, then `tools/test.py run full` with a new seed. [`docs/testing.md`](docs/testing.md) has the rules for scoring.
   Run `checks/K1/gcctext.py --test` on the host too: no text from GCC may have come in (REQ-019).
4. All pass, `tools/trace` included, with the results saved in `evidence/`: tag `done/<ID>` in both repositories, give the
   compiler a row in `evidence/compilers.yaml` and run `tools/export-patches.sh`. Any failure: undo the merge and return the failing command to the agent.
5. Handle interface requests. If one changes a shared file, tell every active package before merging it.
6. Freeze the compiler and queue it for HW, from K1 on. Merging does not wait for it. HW's gate first refuses programs that could lack a wait.
   - A pass adds tag `hw/<ID>`
   - A failure reopens the package. The fault becomes a finding with an ID and a proof, and the small failing program a permanent check
7. When all phase 3 packages are in, run every "Merged" check. All pass, and all have `hw/` tags: tag `phase3`. Otherwise reopen the package at fault.
8. At each decision point in `PLAN.md`, stop and report to the user.
