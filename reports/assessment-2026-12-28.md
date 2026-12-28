# Independent assessment, 2026-12-28

An agent that had not worked on the project got the files and one instruction: read and assess. This is its report, word for word, only with the home folder left out of two paths. What was done about each point is in [docs/log.md](../docs/log.md), not here.

---

# Assessment of tt-llvm-port (`main` ff66151) and LLVM `tensix` (2327fc593)

I read the documents, evidence, check scripts and the shared-code changes. I read only the header comments of the large Tensix passes. I also ran checks on the merged compiler, on the simulator only and never on the card. No tracked file was changed.

## Verdict
This is a real, working compiler with unusually honest evidence. It is not at a finishing point:
- The merged compiler silently produces wrong code in a known case.
- It refuses some valid programs.
- It is slower than GCC.
- It has never run on the card.

The README does not say the first of these.

## What holds up
- **The headline numbers match their records.** I compared V2, V4a, V5, V6 and the pushed and raw random runs with their evidence files. `trace.py --check` passes, and so does the GCC-text check (448 of 448 planted pieces found).
- **LLVM itself is not damaged.** I ran the llvm, clang and lld suites on 2327fc593: 104,636 tests selected, 2 failures. Both are the ones already listed in FND-040. Only the RISC-V target is built, so tests for other targets are not covered.
- **The shared LLVM and clang changes I read are mostly limited to Blackhole** by processor or feature. I found no regression for other targets.
- **New random seeds agree with the reported picture:**

| Programs | Wrong | Refused |
|---|---|---|
| 2,000 with conditions | 0 | 1 |
| 1,000 raw code, kernel-sized | 0 | 2 |
| 1,003 raw code, many registers in use | **22** | **251** |

## Problems, most serious first

**1. Silent wrong code is in the merged compiler and easy to hit.**
- My first ten-line attempt gave 32 of 32 wrong lanes with no message: raw code sets L0, a constant is declared, then `l_reg[LReg0].in_use()`. GCC gets it right.
- The scheduler's own value check did not catch it.
- `pkg/B3` (673412449) fixes this program, but is not merged.
- The project reports that no real kernel has the pattern. I did not check that independently.

**2. A vector value cannot live across an ordinary function call, and users are not told.**
- `vInt x = in(0); int n = count(); put(0, x + n);` with a non-inlined scalar `count()` is refused. GCC builds it.
- The error says "more vector values are needed … than there are registers (8)", with only one value alive.
- This is a deliberate rule (`spec/interfaces.md` section 3), because GCC's assumption that calls preserve registers is unsafe. But the user guide does not mention it.
- The random generator avoids the shape on purpose (`reports/T1.md`), so "0 refused" could be reached without ever testing it.
- It also conflicts with the new rule that every program GCC builds and LLVM refuses is a failure. It needs a decision: allow calls to functions that use no vector registers, or document the limit and correct the message.

**3. The refusal counts leave something out.** Programs that LLVM refuses and GCC also gets wrong, or gives no result for, are replaced and not counted. The records have the number; README, what-works, accounting and the user guide do not.

| Run (rel15) | Reported refused | Also refused, but replaced |
|---|---|---|
| `--raw` | 771 of 3,007 | 1,357 |
| `--lregs` | 157 of 6,000 | 4,643 |

**4. The final acceptance script is not in git.** `release.sh` and `part.sh` define the "full run" behind every release claim. They exist only in `work/out/MAIN/`, which git ignores. They cannot be reviewed, their history is lost, and losing `work/` loses them.

**5. "LLVM's own tests: 6,588 of 6,588" is a subset.** The full run covers four RISC-V folders only. It has no lld tests, no clang Sema, Parser or Driver tests, and no loop or inlining tests, although the port changes all of those areas. My wider run was clean, but nothing in the release process would catch a break there.

**6. The front-page documents disagree.**
- **README** still shows the older card result (242.0 against 254.4 fps, LLVM d814b8df6). what-works has the newer one (3.7 % more cycles, d475164af).
- **README** gives slowness, the failed speed check and missing sign-off as the reasons it is not ready. It leaves out the silent wrong code and the refusals.
- **PLAN.md** still says that nothing built by LLVM has run on the simulator or the card, and that Mojo has not been built.
- `trace.py` passes all the same, because it cannot check numbers in text.

**7. Status tags cannot be trusted.** `done/B4` and `done/B5` are still set although the accounting page reopens both. `done/T1` points to a commit from 27 December, before most of T1's work. Only K1 has an `hw/` tag.

**8. The card is far behind.**
- 2327fc593 has not run there. The newest compiler that ran `recursive_tbd` is d475164af.
- In the rehearsal with d475164af, the gate refused 304 of Inkling's 4,158 programs. HW's later rules free 26 of them.
- Inkling and Qwen have never run with LLVM kernels.

**9. The speed goal depends on work that has not started.** The replay, constant, mask-cleanup and load-reuse passes are empty stubs (C2).

## Process
- **Pace is a risk.** There are 1,153 commits in about 23 hours and 25 listed compilers. By its own account, the project repaired the shared-register rules case by case, and overlooked V2's `sfpi/clobber` failure for three runs.
- **Roles have blurred.** AGENTS.md says the integrator writes no features, yet several functional compiler fixes were committed directly to `tensix` (for example 9231e7c36 and 7fb40750f). The log credits the integrator with writing the raw-code rules and correcting B5's check. So one role writes rules, code and verdicts.
- **The checks still allow refusals.** `checks/T1/run.sh` has `--refusals 130` and `--refusals 5`, and `checks/B4/pushed.py` passes with 399 refused. The accounting page admits both.
- **Disk:** `work/` is 646 GB, and the disk is 84 % full.

## Suggested order
1. Freeze new work. Finish and merge B3 against the written rules, with a full run.
2. Put `release.sh` and `part.sh` in git, and add the wider LLVM, clang and lld suites.
3. Correct README and PLAN.md: silent wrong code first, current numbers, replaced refusals shown.
4. Decide the function-call rule, and add that shape to the generator.
5. Remove or move the outdated `done/` tags.
6. Freeze one compiler and take it to the card before starting C2.

The accounting page's own closing list (section 8) is sound. It lacks items 2 and 4, and the README and PLAN.md corrections.

## Left behind
- My small programs and the test log are in `work/out/MAIN/assess/` (ignored by git).
- The silent fault is `vec/shared_const.cc`. The call refusal is `vec4/scalar_callee.cc`.
- The GCC-text check also wrote one record under `work/out/K1/evidence/`, outside the tracked evidence.
