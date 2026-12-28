Now: finished for this stage. The user's fast Qwen has the card again, 28 Dec 19:57Z, with its own settings, and answered the test question
Next: when the work goes on, find the kernel that makes Inkling's answers differ. The commands are below, under "First task when the work goes on"
Blocked: no

Card logs are in work/hw/logs, and every run, reset and model stop or start is a line in work/hw/jobs.jsonl. Evidence files follow from these.

First task when the work goes on
- [ ] Which kernel makes Inkling's answers differ? With every kernel from LLVM 2327fc593, 28 Dec 18:53Z, 1 of 5 answers equals GCC's. short1 to short4 part at characters 90, 764, 643 and 229, and GCC repeats itself. All ten texts: work/out/HW/v7/simple-2327-answers.txt

One start with a part of the kernels from LLVM and the rest from GCC takes about 13 minutes. As a file in work/hw/queue, for a card session:

    CC=<tree>/work/out/HW/clang-tensix-2327fc593/bin/clang++
    python3 -B checks/v7/run.py serve half-math --cc $CC --unjudged --rules checks/v7/rules-math --rounds 1 --only short0,short1,short2,short3,short4
    python3 -B checks/v7/run.py compare <tree>/work/out/HW/v7/gcc-serve-20261228T003624Z.jsonl <tree>/work/out/HW/v7/half-math-serve-<time>.jsonl

| Step | Rules file | Equal means |
|---|---|---|
| 1 | `rules-math`: every math program from LLVM | The fault is not in math. Go to step 2 |
| 2 | `rules-unpack-pack`, then `rules-readers-writers` | As above. `moe_decode` and `moe_grouped` use the vector unit in the pack program |
| 3 | The guilty group in halves by kernel, after `rules-example-kernel`: `<kernel> <processor> test`, first match counts | The fault is in the other half |

- Each start needs a new name. `compare` also says "different prompts", because GCC's file has 50 and this one 5. That is no fault
- First suspect: GCC 7.67.0 makes `SFPMULI` and `SFPADD` of `a * 0.5f + b`, in 54 places, and LLVM one `SFPMAD`, which rounds once (the MRG rules, reports/C1.md). Not shown yet
- `--unjudged` skips the gate. It is for runs that the integrator has decided on

Do, first part: GCC on both sides
- [x] Probe written. `checks/hw/test_probe.py`: 16 cases and 5 signals, PASS
- [ ] Probe seen in each state for real. Seen: free, model-loading, model-idle, model-busy, model-stalled, job-running, job-stalled. Not seen: held, card-dead
- [x] Runner that watches progress. A planted endless loop was stopped 10 s after its last step, the math processor was found at 0x100504, the card was reset in 41 s and passed a known program. 18:39:34Z. The limit is now at least 60 s, for a loaded host
- [x] Model comes back when the runner dies. Runner, script and job client killed together at 20:58:06Z with an endless program on the card: the guard reset the card, and the model answered correctly at 21:00:05Z. A first version without the reset FAILED at 20:49:46Z: the server started and then stalled
- [x] V3 on the card. `checks/v3/run.py --card --expect checks/v3/programs/expect.py`, seeds 1 and 2: 20 of 20 programs, PASS, same as the simulator. 18:38:11Z, 18:38:15Z
- [x] V4b on the card. `checks/v4/metal.py --card`: 19 of 19 programs equal, PASS in 36 s. 18:44:00Z. An earlier run failed because my container lacked a mount (18:40:31Z)
- [x] V4a on the card, four files. `checks/v4/llk.py --card --quick --files test_fused.py,test_unary_sfpu_ulp.py,test_eltwise_unary_sfpu.py,test_topk_xl.py`: 87 of 87 pass, 9 are skipped by the tests themselves. 21:08:38Z. 23 of them, all in test_topk_xl.py, cannot run on the simulator (SFPCONFIG with mode 8). Two runs that were cut off at 18:42Z and 18:44:39Z do not count
- [x] V4a on the card, a sample of every file. `checks/v4/llk.py --card --quick`, 21:28Z, 1,215 s: 1,972 pass, 281 are skipped by the tests themselves, none fails. The command says FAIL because no list of expected skips exists yet, and because H0 counts 40 tests in accuracy/test_examples_accuracy.py, which has 2
- [x] V4a prepared to stop and go on, per file, with the model back between blocks. `checks/hw/v4a.py plan gcc-1`: 6 blocks, about 152 minutes. Resuming tried with a stand-in for the card only. One file, test_math_matmul.py, needs about 67 minutes in one piece
- [x] V4a on the card, full suite. `checks/hw/v4a.py run gcc-1`, 23:33Z to 00:13Z, commit 6a31685: 140 of 140 files, 140,754 of 144,965 tests pass, 4 fail as Tenstorrent expects, 36 not run, 4,171 skipped. The last block says FAIL for one test that the simulator's list does not fit. List: checks/hw/expected/llk-card.tsv
- [x] V6 written. `checks/v6/run.py --frames 240 --runs 1`: 4 of 4 runs equal in every frame and in the final state, PASS. 21:13:42Z
- [x] V6 with GCC, 12 runs of 2,400 frames: `checks/v6/run.py --tbd /tbd`, 21:18Z, all frames and final states equal
- [x] V8 (fast Qwen), written, and its GCC baseline. `checks/v8/run.py serve gcc --rounds 2`, 00:24:52Z: 100 answers, the two rounds are equal. The engine gives no log probabilities
- [x] V7 (Inkling), written, and its GCC baseline. `checks/v7/run.py serve gcc --rounds 2`, 00:36:24Z: 100 answers, the two rounds are equal
- [x] V7 speed runs with GCC, 1 and 16 users. `checks/v7/run.py speed gcc`, 28 Dec 13:40Z, 14:05Z, 14:24Z on own processors: all texts equal, own spread 0.21 % and 2.9 % with the start of 13:24Z
- [x] Card programs for what the simulator lacks. `checks/v3/run.py checks/hw/programs --card --expect checks/hw/programs/expect.py`, seeds 1 and 2, 21:28Z: SFPLOADMACRO (2 programs) and the register stack in Dst (3, FND-017), 5 of 5 as the documents say. A sixth, stack_rows16, passes with seed 3, 21:51Z
- [x] GCC faults of S2. `checks/hw/faults/run.py`, seeds 1 to 3, 21:27Z: all ten faulty results show on the card, in the same lanes as on the simulator
- [x] V2 functions that the simulator cannot run, GCC on both sides. `checks/v2/run.py --mode llvm --part lanes --not-run only --card`, seeds 1 and 2, 21:51Z: 31 of 37 agree, none stalled. The 6 that differ round with random numbers: both sides are the same object files
- [ ] Every HAZ- row of spec/hazards.md with and without its wait. Vector rows: `checks/hw/hazards/vector.py --card --rows ...`, 01:38Z to 01:39Z, PASS for all but HAZ-066, which has `lasting066.sh`, 01:35Z. Open: can the tests of HAZ-030, 031, 080, 081, 086, 087, 102, 103 see a fault?
- [x] HAZ-070 after a clear with minus infinity. `haz_070.py --rounds 100`, 00:13:17Z: 16 rows wrong in 100 of 100 calls, with the waits in none
- [x] Can the tests of HAZ-021, 083, 084 and 085 see a fault? `checks/hw/hazards/planted.py --card`, 00:24:20Z: PASS, 524 of 524 cases
- [x] HAZ-062, 065 and 067. `checks/hw/hazards/lasting.sh` and `lasting067.sh`: 062 wrong with 2 NOPs only, 065 stops the core without a wait, 067 wrong without the wait in five of five pairs with block formats, right with it
- [x] HAZ-040 to 042, 044, 068, 069. `checks/hw/hazards/vector.py --card --rows ...`, 23:10Z, 23:11Z, 23:12Z: PASS. Wrong without the wait: HAZ-041, 042, 068, 069
- [x] HAZ-070 in Qwen's kernel. `checks/hw/kernels/haz_070.py --rounds 300`, 22:53Z: FAIL as the row says, with 16 rows only. State set back and checked on all 32 cores, `--state`, 22:56Z, PASS
- [x] HAZ-083, 084, 085 with the other threads at work. `checks/hw/contention/run.py --card`, 23:00Z: PASS, 160 cases, 14 without the wait wrong, all `RDCFG` directly before `WRCFG`
- [x] HAZ-021 as the compiled kernels have it. `checks/hw/hazards/run.py --card`, 23:04Z: PASS, 231 cases, none of the three kernel forms wrong

Do, after every merge from K1 on
- [x] K1 on the card. `checks/hw/waits.py`: no missing wait in 6 objects. `checks/v3/run.py --card --cc <clang>`, seeds 1 to 3, 00:24:25Z to 00:24:52Z: 12 of 12 runs PASS. Compiler: tensix 2096f8f78
- [x] LLVM's own waits. `checks/hw/own_waits/run.py --card --cc <clang>`, seeds 1 to 3 (72df6accc) and 11 to 13 (1bc2c722b): 17 expressions right with them, 12 wrong without
- [x] Random programs by LLVM. `checks/hw/own_waits/drawn.py run <folder> --card`: 72df6accc 1,000 chains and 6,217 with conditions, 1bc2c722b 1,000 and 1,027, no wrong lane
- [x] FND-041 and FND-042 on the card. `checks/hw/denormal.py --card`, `checks/hw/constant_late.py --card`: both show
- [ ] V4a with LLVM's unpack, pack and math, one at a time, then all. All at once first: `checks/v4/llk.py --card --quick` behind the gate, 9231e7c36, 28 Dec 10:32Z: 854 of 1,262 variants ran, 1,422 tests pass, 534 refused, none wrong. One file is missing
- [x] V4b with LLVM. `checks/hw/gated.py ... -- checks/v4/metal.py --card`, tensix bb30de700, 28 Dec 03:53Z: 19 of 19 equal bit for bit, 95 programs from LLVM. With 85e6ca596 `where` was wrong, FND-043
- [x] Gate before the card: every program of LLVM is judged against GCC's build of it. `checks/hw/test_gate.py`: 34 of 34 cases, 28 Dec, commit b4eab87
- [x] Guard repaired after both incidents, `reports/hw/incidents.md`. `checks/hw/test_guard.py`: 18 of 18 cases, and planted faults on the card, 28 Dec 01:59Z to 02:05Z
- [x] Permanent check of FND-043. `checks/hw/hazards/foreign.py --times 20`, bb30de700, 28 Dec 03:51Z: LLVM 20 of 20 right and no SFPNOP in the unpack program. With 85e6ca596 0 of 20
- [x] recursive_tbd with every kernel from LLVM. `checks/hw/gated.py ... -- checks/v6/run.py`, aeeb4e9eb: the five k22 programs 28 Dec 04:12Z, tt-metal's dispatch kernels too 04:19Z. LLVM's 6 of 6 runs equal in both. One program after the other: 85e6ca596, 02:35Z. A trial, not G1
- [x] recursive_tbd with 2327fc593. `checks/hw/release.sh card.recursive_tbd 2327fc593`, 28 Dec 19:05Z: every frame and the final state equal in 6 of 6 runs, and with each of the five programs alone. 5.486 million cycles a frame against 5.302, 3.5 % slower. The math program alone makes 5.529, the others cost nothing
- [ ] recursive_tbd's speed, resident, cycles per frame against GCC's 5.302 million: all five programs 5.654 (+6.6 %, aeeb4e9eb, 28 Dec 04:12Z), was 5.992. The reader alone 5.351 with B2's ecde96eb6, 28 Dec 03:54Z
- [x] Is a NOP a wait? `checks/hw/hazards/nop.py --card`, 28 Dec 03:53Z and 04:28Z: not behind a writer that the hardware holds, and neither are INCRWC and SETRWC. FND-051
- [x] S1's checker reads tt-lab's firmware to the end. `checks/hazards/test_check.py`: 172 planted, 201 clean, 0 wrong. Words never reached in batch_mtp: 5 with GCC, 11 with LLVM, all explained
- [x] `dst_reg++` behind a multiply-add. `checks/hw/increment/run.py --card`, 28 Dec 05:19Z: GCC wrong in 32 of 32 lanes, with an SFPNOP right. LLVM aeeb4e9eb wrong too, 05:20Z. FND-053
- [x] Stores and configuration writes that are held. `checks/hw/hazards/held.py --card`, 28 Dec 05:18Z: PASS. FND-054, one instruction between is enough
- [x] B2's rule for inlining, 7a7ab88a8. `checks/hw/gated.py ... -- checks/v6/run.py --mode resident`, 28 Dec 04:51Z to 05:07Z: all bit-equal, the hint of 225 is the fastest. `reports/hw/llvm.md`
- [x] S1's checker knows gp and follows small functions for each call. `checks/hazards/test_check.py`: 178 planted, 205 clean, 0 wrong. `test_gp.py`: PASS. Commits 01035d6, 72a8824
- [x] The gate names the words it never read. `checks/hw/test_gate.py`: 37 of 37 with GCC and with LLVM. Commit 0804af8
- [x] The user's engine with LLVM's firmware aeeb4e9eb, judged without the card: 15 of 17 programs. `checks/hw/gate_compare.py --table --all-there-is`: refused, 179 in data movement and 46 in compute. `reports/hw/llvm.md`
- [x] Rehearsal of G1 with 26334d348, the outputs. `checks/hw/g1.sh`, 28 Dec 07:37Z to 07:56Z: V4b 19 of 19, own waits, recursive_tbd with all 14 kernel programs from LLVM 6 of 6 bit-equal. tt-metal's firmware is GCC's
- [x] Its time on a quiet host. `ONLY=4 checks/hw/g1.sh`, 28 Dec 08:02Z: resident 242.0 against 254.4 frames a second, stream 198.3 against 198.5. V6 says FAIL for the 4.9 %, C2 and C3 have to remove it
- [x] The same with e79706929, the outputs. `checks/hw/g1.sh`, 28 Dec 09:21Z to 09:35Z: 6 of 6 LLVM runs bit-equal, 5.574 against 5.302 million cycles a frame, math alone 5.541
- [ ] Its frames a second on a quiet host
- [x] V6 does not judge speed on a busy host. `checks/v6/speed.py`: 10 cases, 0 wrong
- [x] V4a --quick with LLVM e79706929 on the simulator, unmodified tree. `checks/v4/llk.py --quick`, 28 Dec 09:36Z: 1,687 passed, 304 skipped, 262 failed, for each file as with GCC
- [x] V4a's certain pairs in the gate, by the integrator's rule. `checks/hw/test_gate.py`: 73 of 73 with GCC and with clang 7fb40750f, 28 Dec. Commit 983fbf7 and after
- [x] V4a's second pass, LLVM d814b8df6, checker of main 11fe137. `checks/v4/llk.py --card --quick` behind the gate, 11:17Z and 11:30Z: 972 of 1,262 variants ran, none wrong, 248 refused, 4 do not link, 38 not reached. Not a pass of V4a. Counted by `checks/hw/v4a_ran.py`
- [x] The gate gives no number of instructions if a MOP, a REPLAY or a call stands on any way between. `checks/hw/test_gate.py`: 84 of 84 with GCC and with clang d814b8df6. None of the 42 programs that ran under the old count is refused now
- [x] A refused program no longer hides one that does not build: the gate writes `failed`, and `v4a_ran.py` counts four numbers. Planted in `checks/hw/test_gate.py`. All 290 variants that never ran were built without the card: 6 of topk_xl do not link (with C1)
- [x] recursive_tbd with C1's load latency, d475164af, `checks/v6/run.py`, 11:36Z to 12:12Z, 24 jobs: every bit equal, 5.499 M cycles a frame, d814b8df6 5.574, GCC 5.302. V6's speed is not passed
- [ ] tt-lab's `batch_mtp` behind the gate. The checker did not finish one program in 45 minutes. About 5 minutes are the walk for late vector instructions, the rest is in `suspects` and `follow` of checks/hazards/check.py
- [x] S1's checker drops nothing any more, and a pair on a way that nobody has shown is not certain. `checks/hazards/test_check.py`: 634 run, 0 wrong. `test_judge.py` 37 cases, `checks/hw/test_gate.py` 55 of 55. Commits 15152d8 to the last one of macro.py
- [x] B4's rows and C1's faults on the card, 28 Dec 08:13Z. `reports/hw/llvm.md`, "Small programs"
- [x] FND-058 and FND-057's workarounds. `checks/v3/run.py ... --card`, e79706929, seeds 1 to 3, 28 Dec 09:20Z: LLVM right in all, GCC wrong in 7 of 8 and in `no_sfpencc`
- [x] V2's three tests again with e79706929, seeds 1 to 3, 28 Dec 09:35Z: 14 of 14, L1 was the only register that differed in `_Z3twov`
- [x] V2's functions that the simulator lacks, with 9231e7c36. `checks/v2/run.py --card --not-run only`, seeds 1 to 3, 28 Dec: 35 of 35 agree. copy4 on the card: 2 of 2
- [x] The 52 programs of B3's builtins on the card, `checks/v3/builtins.py --card`. 9231e7c36 found a silent fault in `sfpload_lv`; 7fb40750f, seeds 1 to 4, 28 Dec 10:15Z: gone, every other difference is explained in `reports/hw/llvm.md`
- [x] V3 with 7fb40750f, `checks/v3/run.py --card --expect ...`, seeds 1 to 4, 28 Dec 10:15Z: 21 of 21 each
- [x] V2 judges `sfpstore-51345` against GCC's code with FND-041 repaired, and its planted clang takes setup's options. `checks/v2/test.py`: PASS, 18 faults, 0 wrong
- [x] C1's three measurements, 28 Dec 10:19Z to 10:29Z: all bit-equal, `reports/hw/llvm.md`
- [x] FND-061 on the card, `docs/repro/gcc-faults/recip-if-negative`, seeds 1 to 3, 28 Dec 10:29Z: both compilers wrong alike
- [x] V2 judges FND-035's four functions against the repaired reference. `checks/v2/run.py --part accept,lanes`, simulator: all four agree. `checks/v2/test.py`: its new cases are right, one old case fails without this change too
- [x] HAZ-010 in the user's `trisc1_pf`: not real, by reading. `reports/hw/llvm.md`
- [ ] The same for `brisc_qwen38_batch_mtp` and `_batch_mtp_vc`
- [ ] The user's engine with LLVM's firmware 2327fc593, all 17 programs. `checks/v8/run.py serve 2327fc593 --unjudged`, 28 Dec 19:31Z: FAIL, `brisc_qwen38_prefill_vc` has 169,064 bytes and the engine allows 163,840
- [x] The same with that one program from GCC, a workaround. `--rules checks/v8/rules-without-prefill`, 28 Dec 19:44Z: 5 of 5 answers equal, 1 user 0.75 % slower. `reports/hw/llvm.md`
- [x] Inkling's speed with 2327fc593. `checks/v7/run.py speed`, 28 Dec 19:15Z, 1 and 16 users. The texts are not GCC's, `reports/hw/llvm.md`
- [x] The kernels' own pairs of HAZ-083 and HAZ-084 on the threads that have them. `checks/hw/same_lines/run.py --card`, 28 Dec 15:24Z, 15:58Z, 16:02Z: PASS, 15, 2 and 21 pairs never wrong, planted ones always. 15:43Z and 15:49Z failed: word 0x19 cannot show one pair
- [x] HAZ-021 with the kernels' exact words, also held back. `checks/hw/hazards/setting.py --card`, 28 Dec 15:29Z: PASS, 84 cases, wrong in none with the kernels' `STALLWAIT`
- [x] The gate lets measured pairs pass, a word that does not hold what the pair changes, and a kernel's own vector instructions. `checks/hw/test_gate.py`: 130 of 130 with GCC and with clang e0cb24eee
- [x] `card` takes no left-over reserve.on and removes no folder under a running job. `checks/hw/test_guard.py`: 33 of 33
- [x] V6 judges by cycles, V7 counts every start of GCC with the same set-up. `checks/v6/speed.py`: 12 cases, `checks/v8/test_answers.py`: 46 cases
- [x] The gate counts the instructions between a certain pair and no longer the bytes. `checks/hw/test_gate.py`: 135 cases ok, and Inkling's programs judged again
- [x] GCC's 3,950, 95 and 14 programs of the card runs read by today's checker, for the release: `checks/hw/release.sh prepare <commit>`. 28 Dec, 387 s, PASS, none without a verdict, work/out/HW/gcc-e0a9ab80af86. To be repeated if the checker changes; the script sees that itself
- [x] `checks/hw/release.sh` tried without the card: `card` replaced by a stand-in that plays back V4a's run of d814b8df6. The count is the one of 12:16Z, 972 ran, 248 refused, 4 do not build, 38 not reached. V3, G1 and `compare` only show that every call is made
- [x] V4a's refusals by cause as a draft, `reports/hw/issues-draft.yaml`. LLVM d814b8df6's programs, today's checker and rules: 209 of 1,224 variants refused. Every one falls into an entry
- [x] Whose an instruction is goes by the namespace of its function. `checks/hazards/test_judge.py` 77 cases, 0 wrong. None of the 348,968 pairs in V5's 5,675 LLVM programs changed. GCC's were not compared: the run was ended for the test of Inkling
- [x] The gate lets a pair of the source pass if GCC's program has it from the same lines. `checks/hw/test_gate.py`: 141 of 141, a wait that LLVM lost and a pair with a chosen instruction are refused
- [ ] Take out of `gate_compare.py` what that makes useless: `same_lines`, `measured`, `outside`, `behind`, `uncovered`, `always_between`, and their cases in `test_gate.py`. A pair in which the compiler chose an instruction still passes if GCC's program has the same pair as often. The integrator wants it refused
- [ ] 9 programs are still refused, of 168 looked at: `moe_decode` trisc2 (8) and `moe_grouped` trisc2 (1). The source's `v_block` and `v_endif` push and pop there, and GCC leaves that pair out (ckernel_sfpu_exp.h:381, 392). The integrator decides whether that is the kernel's own
- [ ] The table "Places where the wait is the programmer's" in spec/hazards.md: take out `trisc_mm.cpp:?` and show that kernels.waits passes, then `_llk_packer_set_math_semaphore_`, for which kernels.waits needs GCC's build of the same kernels beside LLVM's
- [ ] After B6-c: GCC's and the present LLVM's programs read again, then the entries in `checks/issues.yaml` from ISS-015 on, at most 40 words a cause. The same for what is called the source's
- [x] `v4a_ran.py` lists the refusals by cause as failures, so that `tools/test.py score` finds their entry
- [x] `release.sh` has `card.inkling` and `card.qwen`, scored by the number of answers, and `judge.inkling` and `judge.qwen` before them. Tried without the card: `checks/hw/test_only_judged.sh` PASS, `checks/v8/test_answers.py` 50 cases. The card steps have not run
- [x] Inkling's 4,158 programs by cause, both sides read by the checker e0a9ab80af86: 18 refused, 304 before. `gate_compare.py --causes`, `work/out/HW/tables/causes-ink.txt`. Provisional, the repaired checker comes
- [ ] Compiler A (the integrator names it): `checks/hw/release.sh v3`, then `v4a`, `tbd`, `compare <A> <B>`, each as a file in work/hw/queue. The integrator names B too
- [ ] After that: which `hw/` tags the evidence supports, by the table in `reports/hw/llvm.md`, "What each package needs from the card"
- [ ] PAUSED on 28 Dec by the integrator until G3: the five refused firmware programs of the user's engine (LLVM e0cb24eee, both builds with `-g` in work/out/HW/v8/all-e0cb-g and gcc-g). `reports/hw/llvm.md` has the groups

Finished when
- [ ] The probe reports every state correctly, shown by a test for each
- [ ] GCC baselines for V3, V4, V6, V7 and V8 in reports/hw/baseline.md
- [ ] Every merged package from K1 on has an hw/<ID> tag or a stated reason
- [ ] G1, G2 and G3 are finished
