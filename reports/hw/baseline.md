# GCC on the card: the baseline

What GCC 7.94.0's programs do on the real card, before any LLVM program runs there. GCC is on both sides of every comparison here, so
these runs prove the checks and the card, not LLVM. Package HW, 2026-12-27.

Card p150a, firmware 19.17.1.0. Compiler SFPI 7.94.0 (GCC 15.1.0), read from the binaries of each run. Image, commit, seed and time of
each run are in its file in [`evidence/`](../../evidence/). Runs from before 21:08Z have no such file: their exact commands, commits,
exit codes, resets and model stops are in [`jobs.jsonl`](jobs.jsonl), one line for each thing done with the card. Every command below ran
as `checks/hw/card run --name <job> -- <command>`.

## Checks

| Check | Command | Result on the card | Simulator | Time |
|---|---|---|---|---|
| V3 | `checks/v3/run.py --card --expect checks/v3/programs/expect.py`, seeds 1 to 4 | 20 of 20 programs, as computed in Python | same | 2 to 4 s |
| V4a, sample of every file | `checks/v4/llk.py --card --quick` | 1,972 pass, 281 skipped by the tests themselves, 0 fail | not run as a whole here | 1,215 s, see below |
| V4a in full | `checks/hw/v4a.py run gcc-1`, at 6a31685 | 144,965 tests: 140,754 pass, 4 fail as Tenstorrent expects, 36 not run, 4,171 skipped | 15,260 of the passing ones fail there, 15,239 for want of an instruction | 40 min |
| V4b | `checks/v4/metal.py --card` | 19 of 19 programs equal bit for bit | same | 33 to 36 s |
| V6 | `checks/v6/run.py --tbd /tbd` | 12 of 12 runs equal in all 2,400 frames and in the final state | cannot run there | 431 s |
| V8, the user's fast Qwen | `checks/v8/run.py serve gcc --rounds 2`, 00:24:52Z | 50 prompts, 100 answers: the second round equals the first in every one | cannot run there | 571 s |
| V7, Inkling 2 Mini | `checks/v7/run.py serve gcc --rounds 2`, 00:36:24Z, empty kernel cache | 50 prompts, 100 answers: the second round equals the first in every one, in 8 of them log probabilities too | cannot run there | 2,037 s, 933 s of it until the first answer |
| V2, functions the simulator cannot run | `checks/v2/run.py --mode llvm --part lanes --not-run only --card`, seeds 1 and 2 | 31 of 37 agree, 6 use random numbers | cannot run there | 5 s |
| Card programs | `checks/v3/run.py checks/hw/programs --card --expect checks/hw/programs/expect.py`, seeds 1 to 3 | 6 of 6 as the documents say (stack_rows16: seed 3 only) | refuses all | 2 s |
| GCC's silent faults | `checks/hw/faults/run.py`, seeds 1 to 3 | 18 of 18 results equal the simulator's, 10 of them wrong | the reference | 8 s |
| Hazard rows | `checks/hw/hazards/run.py --card` | see below | counts nothing wrong, as it must | 3 s |

- V4a prints FAIL and exits with 1. No list of expected skips was in the tree yet, so every skip counts as a problem. The other
  problem is not the card's: `expected/llk-count.tsv` has 40 tests for `accuracy/test_examples_accuracy.py`, and the file has 2, on the
  simulator too.
- V4a took so long because of a lock of mine that made the files wait for each other. The tests themselves took 79 s, 0.04 s each.
- One whole file, `--full --files test_matmul_face_compressed.py`: 1,168 of 1,168 pass in 81 s, 0.053 s each.
- 23 tests of `test_topk_xl.py` cannot run on the simulator (`SFPCONFIG` with mode 8). They pass on the card.
- V2: the two sides of each differing program are the same object file, byte for byte. The difference is the state of the random number
  generator, because these functions round stochastically.

- V8's engine is the user's own, byte for byte (sha256 de0cf921), built again with SFPI 7.76.0. GCC repeats itself, so LLVM must match every answer. Three limits:
  - The engine ignores the request for log probabilities, so only text, reasoning, tool calls and token counts are compared.
  - Speed: that of this run is not usable, see "V7: speed". Its second round was 3.8 % faster on nearly every prompt. One run of each compiler cannot show 1 %.
    For G3 GCC and LLVM run in turn, 3 server runs each of 4 rounds, about 2 hours, and `checks/v8/run.py faster` judges them. The head of that file says why 9 counted rounds
    and a limit of 0.5 %. The number rests on two rounds, so `faster` first compares GCC with itself and fails if that is not quiet enough.
  - The record names 6ad00dc because I moved that worktree to a new commit during the run. It started from 42aa883.
    `git diff --stat 42aa883 6ad00dc -- checks/v8 checks/hw/card checks/hw/probe` prints nothing: the check and the runner are the same in both. The record stays as it is.

- V7 builds its kernels itself, with SFPI 7.67.0 from the user's image. `checks/v7/kernels.py`: 8,400 files with 25,200 loaded sections are identical to those in the user's own
  cache, so this run used the kernels that the user runs. Its speed is not usable, see "V7: speed".

No test was found that passes on the simulator and fails on the card. (Corrected 2026-12-28: true with GCC, in the runs of this page. FND-038 and FND-043 are such cases. D1.)

### V4a in full: the card's own list

[`checks/hw/expected/llk-card.tsv`](../../checks/hw/expected/llk-card.tsv) names the 4,211 tests that do not pass, with outcome and reason. `checks/hw/v4a.py baseline
gcc-1` wrote it. pytest calls an expected failure "skipped", so the file does too, and only the reason tells them apart: a real skip starts with `Skipped:`.
LLVM is judged against this list. Four tests ran and failed, with GCC:

- `test_eltwise_unary_sfpu_edges`, Reciprocal, input 64 x 64, three times: `Float32->Float16_b` with `dest_acc:Yes`, `Float32->Float32` with `dest_acc:No` and `Yes`
- `test_top32_rm_32bit_partial_chunk[formats:Float32->Float32-row_elements:160]`. What it reads is whatever `Dst` held before, so its values may differ from run to run

36 are marked `[NOTRUN]` by Tenstorrent: all of `test_mul_reduce_scalar_chunked`, that is `Float16_b->Float16_b` and `Float16_b->Float32`, each with HiFi2 and HiFi4, 4, 5 and
8 tiles, and tiles of 16 x 16, 16 x 32 and 32 x 32.

40 tests of `test_sdpa_custom_mm.py` are skipped on the simulator only and pass on the card. The last block printed FAIL for one reason: the simulator's list knows
`test_top32_rm_32bit_partial_chunk` as a failure for want of an instruction. **Request:** let `checks/v4/llk.py --card` compare with the card's list.

## The first programs built by LLVM

K1 at `tensix` 2096f8f78, clang binary sha256 3df7cb1f, a copy from before the build of 00:24:51Z that held uncommitted changes. 00:24:25Z to 00:24:52Z.

| Programs | Missing waits | On the card, seeds 1 to 3 |
|---|---|---|
| `checks/K1/multiply`, `checks/K1/v_if` | none | equal to GCC and to `expect.py`, 6 of 6 runs |
| the integrator's `arith`, `nest`, `asm_mask`, `loops` | none | equal to GCC and to `expect.py`, 6 of 6 runs |

`checks/hw/waits.py` is the gate before the card: it builds what V3 would run there, twice, wants the same bytes both times, and lets S1's checker judge them, possible
findings included. It refused `haz_007.cc`, which has the pair on purpose, with 24 findings. It does not see the step from V3's driver into the program.

### LLVM's own waits

Compiler `clang-b6a`, commit 72df6accc, frozen by `compiler.py`. The same programs with the pass and with `-mllvm -riscv-tt-insert-waits=0`.

| Programs | With LLVM's waits | Without |
|---|---|---|
| 17 SFPI expressions, `checks/hw/own_waits/run.py --card`, seeds 1 to 3 | 17 right, no missing wait by S1's checker | 12 wrong, the 12 in which the checker finds a missing wait: HAZ-001, 002, 004 to 011 |
| Random chains of products and sums that are read at once, some inside conditions, `drawn.py --kind chain`, seed 1 | 1,000 of 1,000 right, 2,048,000 words | 297 of 297 wrong. 3 of the 300 drawn had no missing wait and were left out |
| Random programs with conditions from `checks/masks`, `drawn.py --kind mask`, seed 202 | 1,564 of 1,564 right in all 3,196,836 defined words. LLVM refused 436 of 2,000 for lack of registers, GCC refused 15 more | not run: the checker found no pair that needs a wait in 154 such programs |
| `checks/hw/late/run.py`, compiler `clang-k1`, seeds 1 to 3 | 7 expressions right. GCC's are wrong | |

- The right values of the chains are those of GCC's build on the simulator, with GCC's joining into multiply-add switched off. A fault that both compilers share would not show.
- The first card run of seed 202 is recorded as FAIL, and is none. Three programs have lanes to which the language gives no value (39 words, 7 of them differ). They show what a register
  held before the program. V3 fills those by a program's place in the list, and my simulator run had a longer list: with the same list the simulator names the same three programs.
  The check now counts such words and does not judge them.
- `clang-tensix-1bc2c722b` joins a product and a sum into one multiply-add, late and as GCC does (ADR-016). So its chains are compared with GCC's default (`--joined`): 1,000 of 1,000
  programs, seed 501, equal it in every word on the simulator. Against GCC with joining off 507 differ in last bits, as they must.
- Not covered: HAZ-003, 012 to 017 and 020 to 023, constants, and instruction words made at run time.

## GCC faults confirmed on the card

| Fault | Command | Result on the card |
|---|---|---|
| FND-041: a stored value is used again as if the store had not changed it | `checks/hw/denormal.py --card`, seeds 1 to 3 | `SFPSTORE` as F32 turns all denormals into zeros and keeps the sign. GCC goes on with the denormal: 24 of 256 words wrong. With the pass off none |
| FND-042: a programmable constant is read after the program has changed it | `checks/hw/constant_late.py --card` | 32 of 32 lanes hold the value after the change |

## V7: speed

Medians of 14 prompts with one user and of 32 requests with 16 users, GCC on 28 December, the kernels from the cache:

| Server start | Processors | One user, tokens/s, by round | 16 users, tokens/s all together | First token, 1 and 16 users |
|---|---|---|---|---|
| 12:24Z, withdrawn | a share of 32 out of 256 | 89.5, 86.2, 92.0, 84.6 | 50 to 80 | 0.14 to 0.45 s, 1.9 to 9.4 s |
| 12:54Z, withdrawn | the same | 95.7, 83.4, 87.3, 87.3 | 57 to 85 | 0.14 to 0.25 s, 1.7 to 3.7 s |
| 13:24Z | 32 of its own | 96.7, 97.5, 98.9, 100.5 | 264 to 276 | 0.12 s, 1.46 to 1.52 s |
| 13:40Z | the same | 95.9, 96.8, 97.7, 100.1, 97.1, 97.4 | 264 to 277 | 0.12 to 0.13 s, 1.49 to 1.92 s |
| 14:05Z | the same | 96.5, 96.9, 98.5, 100.2, 96.8, 97.3 | 262 to 272 | 0.12 to 0.13 s, 1.53 to 1.58 s |
| 14:24Z | the same | 96.2, 96.6, 98.3, 100.1, 97.2, 99.8 | 236 to 272 | 0.12 to 0.13 s, 1.46 to 1.62 s |

The last three starts, with six rounds each, are **GCC's baseline** for `checks/v7/run.py faster --gcc`: `gcc-speed-20261228T134033Z`, `140528Z` and `142455Z`. GCC's own spread, each start against the two others:

| Users | Tokens per second | First token |
|---|---|---|
| 1 | 0.04 % | 2.3 % |
| 16 | 2.9 % | 1.6 % |

The start of 13:24Z has the same set-up, but its answers were not kept and it has four rounds. Against the three starts it differs by 0.21 % with one user and 1.5 % with 16, and in the first token by
3.9 % and 2.4 %.

- **Why the first two do not count.** The container could use 32 processors' worth of time and saw 256 processors. The server had 455 threads. In the second start the kernel stopped
  them in about 98 % of the periods of 100 ms while 16 users asked. On 32 processors of its own the server uses 2.4 of them and is never stopped. The load of the host
  was between 60 and 230 in all starts, with and without own processors, so it is not what made the difference.
- **Rounds of one start are not alike, and that is the server's doing.** The text of every answer is the same in all six rounds, with 16 users too. But `prose12` runs at 119 tokens/s in rounds 0, 1, 4 and
  5 and at 151 in rounds 2 and 3, and `prose11` at 87, 97 and 102. The server guesses tokens ahead only while it finds that faster. It measures both ways, tries the other one for one window
  of 32 steps in 16, and remembers the result from prompt to prompt (`BatchSpec` in the image's `tt/spec.py`). In `prose12` 195 to 202 guessed tokens are accepted in a slow round
  and 324 in a fast one. A plain step gives one token in 11.6 ms, a step with guesses two or more in about 19 ms.
- **So a prompt is compared with the same prompt in the same round of another start.** The first two starts with own processors differ by 0.15 % in the median of 56 such pairs, by 3.1 % in the worst one, and
  by 0.3 % in the sum of all seconds. Over the three starts of the baseline all texts are equal and 77 of the 84 pairs lie within 2 %. In three pairs it is more than 5 %. In two of them, `prose11` and `prose12` in
  the last round, the server guessed longer in one start. So single pairs can still differ by 29 %, and only the median over all of them is judged.
- **The start of 13:24Z counts for the spread too** (decided by the integrator on 2026-12-28): `--also`. So the limits are 0.21 % and 2.9 % for the tokens per second, and 3.9 % and 2.4 % for the first token.
- **The rule for LLVM:** `checks/v7/run.py faster`, three starts for each side with the same number of rounds. The limit is the largest difference of one of GCC's starts from its others. Faster is no fault.
  A prompt with another text is a fault.
- **V8 with own processors, 14:43Z:** four rounds of 50 prompts, all 200 answers equal those of 00:24Z. 106.2, 111.4, 104.8 and 107.1 tokens/s. The first two rounds are as fast as those of 00:24Z with the share of
  32 (107.3 and 111.4), 0.02 % apart in the median over the prompts. An earlier version of this page called the speed of 00:24Z not usable. That reason did not hold, and the record stays as it is. The new run is
  the baseline: [v8_serve](../../evidence/v8_serve-20261228T144333Z-card-e498a46.json)
- V6 counts on the device, and the set-up does not change that: 5.302 million cycles a frame in all six runs of GCC, 14:02Z to 14:06Z, two pairs of runs with own processors and one without. The frames per
  second depend on the host in both cases. One run with own processors fell to 209.9 because of two slow stretches, the other five gave 251.0 to 254.4. What slowed it is not known.

## V6: recursive_tbd

Three runs for each side and mode, each a new process, fast dispatch, two command queues.

| Mode | Frames per second, reference side | The other side | Same output |
|---|---|---|---|
| resident | 254.4, 254.4, 254.4 | 254.3, 254.4, 254.4 | yes |
| stream | 141.0, 148.9, 159.4 | 139.2, 147.5, 153.1 | yes |

Output is identical from run to run without any special setting. Resident speed varies by 0.04 %, so a compiler difference of 1 % shows in
one run. Stream speed varies by 15 % with GCC alone, because the host feeds the frames and was heavily loaded: it cannot judge a compiler.
The commit in this run's evidence file (66cbd66) is one later than the one it started from (632725d). `checks/v6/` is the same in both.

## Hazard rows

Each run makes 40,000 tries for each case, 400 for HAZ-030, and was repeated at least once with the same result. One thread at work. "Never" means not seen in that many tries, for the
timings tried, and not that the wait is unnecessary.

| Row | Without the wait | With it |
|---|---|---|
| HAZ-021 `SFPCONFIG` of Sequence or Misc, then `SFPLOADMACRO` | Always wrong: the macro uses the old setting every time | right |
| HAZ-030 seed, then a random number | Wrong up to 700 cycles. Lanes get the seed from 31 down to 0: 10 lanes are missing after 600 cycles, 3 after 700. From 750 on never. Counted from just before the write | right |
| HAZ-030 as in the kernel library's `init_prng_seed` | Never. Its 600 instructions take 1,821 to 1,825 cycles | |
| HAZ-083 `RDCFG`, then `ADDDMAREG` | Never, also with a multiplication or three `RDCFG` in flight | right |
| HAZ-084 `MULDMAREG`, then `WRCFG` | Always the old value with 0 or 1 `NOP` between, never with 2 or 3 | right |
| HAZ-084 `SETDMAREG`, then `WRCFG` | Never | right |
| HAZ-085 `MULDMAREG`, then `RDCFG` of the same register | With another multiplication running, always the scalar unit's value at the end. With 1 `NOP`, or with idle units, never | right |
| HAZ-085 `SETDMAREG`, then `RDCFG` | Never | right |
| HAZ-083 `RDCFG`, then `WRCFG` of the same register | Always the old value with nothing between, 40,000 of 40,000, whatever the other threads do. With 1 or 3 `NOP`s never | right |
| HAZ-083, 084, 085 while the unpack and pack threads write general registers (six kinds of work) | No difference from idle threads: only the row above goes wrong. The kernels' own `RDCFG`, `ADDDMAREG`, `STALLWAIT`, `WRCFG` never | right |
| HAZ-021 as the compiled kernels have it: `SETC16` pushed by a store and `STALLWAIT` between, the macro replayed (108 programs) or pushed by a store (16), and the start of `attn_prefill_compute` (50) | Never, 40,000 tries each | not tried: the kernels have none |
| HAZ-070 in Qwen's `batched_experts_kernel`, 300 calls for each size, 100 for minus infinity | With 16 rows always wrong if unpacker 0 last cleared `SrcA` with ones or with minus infinity. Never after a clear with zeros, never with 1, 2, 4 or 8 rows | right |
| HAZ-041 `UNPACR` of 256 words to `Dst`, then `SFPLOAD`, `SFPLOADMACRO` or `MOVD2B` of its last rows | Always the old rows with 0 to 12 `NOP`s, about half with 20, never with 40 | right |
| HAZ-042 `UNPACR` to `Dst`, then `SFPSTORE` to its last rows | The store is always lost with 0, 1 or 3 `NOP`s | right |
| HAZ-068 `UNPACR`, then `UNPACR` of zeros, and the reverse | Wrong in 92 to 94 of 100 lanes with 0, 1 or 3 `NOP`s | right |
| HAZ-069 `UNPACR` to `Dst`, then `SETC16` of `SetOvrdWithAddr` | Always wrong with 0, 1 or 3 `NOP`s | right |
| HAZ-040 `UNPACR` to `Dst`, then 100 `MOVB2D` or `MOVA2D` to other rows | Never in 2,000 tries for each distance and build. The two overlap: the unpacker writes between the 12th and the 40th instruction | right |
| HAZ-044 100 `MOVB2D` or `MOVA2D`, then `UNPACR` to `Dst` | Never, but in one thread the two do not meet, so this shows little. It needs two threads | right |
| HAZ-062 `ELWADD`, then `MOVB2A`, 200 times out of the replay buffer | With 2 `NOP`s, the start three cycles later that the row forbids: wrong sums and rows that should be zero, in both runs. With 0, 1, 3, 4 or 6 never | right |
| HAZ-065 `UNPACR_NOP` that gives a bank, then `CLEARDVALID` of it, once | The core stops, for `SrcA` and for `SrcB`. With 3 `NOP`s not (`SrcB` only) | right |
| HAZ-067 two `UNPACR` to `Dst` with different formats | Wrong in all five pairs with a block format: BFP2 to BF16, FP32 and BFP8, BFP8 to BFP2, BFP4 to BFP2. BF16 to FP32, which the row does not name: right | right |
| HAZ-063 `UNPACR` to `SrcB`, then `SETDVALID` | Always wrong with 0, 1 or 3 `NOP`s: the bank is given with its old contents | right |
| HAZ-064 `UNPACR` to `SrcB`, then `ZEROSRC` of the bank | Always wrong with 0, 1 or 3 `NOP`s: the bank is not cleared | right |
| HAZ-066 `UNPACR` to `SrcA`, then `UNPACR` to `Dst` | `SrcA`'s data is lost: 128 words with 0 `NOP`s, 256 words with 0 and 3. The core can stay damaged until a reset, see below | right |
| HAZ-066 `UNPACR` to `Dst`, then `UNPACR` to `SrcA` | Never, with 128 and 256 words | right |
| HAZ-045 `PACR`, then `MOVA2D` or `SFPSTORE` to its rows | Always wrong with 0 or 1 `NOP`, never with 3 | right |
| HAZ-046 `ELWADD` with `MOVA2D` or `MOVB2D`, then `PACR` | Never | right |
| HAZ-089 `PACR`, then `WRCFG` of the edge mask | Always wrong with 0 `NOP`s, half with 1, never with 3 | right |
| HAZ-095 `PACR`, then `UNPACR` of the same bytes | Always the old bytes with 0, 1 or 3 `NOP`s | right |
| HAZ-096 `UNPACR`, then `STOREIND` over the end of its input | The four words are wrong in every try with 0, 1 or 3 `NOP`s, never with 6 or more | right |
| HAZ-096 `UNPACR`, then `PACR` over the end of its input | Never | right |
| HAZ-043 `UNPACR` to `Dst`, then 100 `SFPLOADMACRO` that store | Never, in eleven runs of 4,000 tries for each distance. An earlier version of the test had a reference that depended on how fast the 100 were issued | right |
| HAZ-059 `PACR` or `UNPACR`, `SEMPOST`, then the processor uses the L1 words | Never, with 0 to 7 `NOP`s, 40,000 tries each | right |
| HAZ-088 `SETC16` of the state, then `RDCFG` | Never, 40,000 tries each | right |

What this means for kernels in use:

- HAZ-083: in 10,914 compiled kernel files no `WRCFG` directly follows the `RDCFG` of its register. 586 programs have `ADDDMAREG` and
  `STALLWAIT` between, 90 have 13 or 14 other instructions. LLVM must keep at least one instruction between.
- HAZ-021: harmless in the 174 programs that S1's checker lists, because any one instruction between is enough.
- HAZ-070: every last clear of `SrcA` with a value other than 0 leaves the unsafe state, minus infinity included. UNPACR_NOP.md:246-257 names 2 and 3 only.
  Library functions leave minus infinity behind (below), so ordinary code gets there. The user's two container models do not: of the kernels in their
  caches, none of Inkling's clears both banks, and only `batched_experts_kernel` of Qwen's does. Its profiles allow at most 4 users, and 1 to 8 rows were never wrong. `tt-smi -r` keeps the state of every core, safe or unsafe (32 of 32 cores each, 23:26Z and 23:28Z), so a reset neither causes nor
  cures it. Only a clear of `SrcA` with zeros cures it. The state after power-on is not tested.

- HAZ-066 without its wait lasts. After 256 words with 3 `NOP`s the health program failed until `tt-smi -r` (01:37:01Z). At 01:31Z the runner started the user's Qwen on such a core: it
  answered the runner's test question with garbage, was stopped after 4 s with nobody using it, and was right again after a reset. The ISA page describes two copies of `SrcA`'s bank
  pointer that such a sequence puts out of step, and a second one puts back in step (SrcASrcB.md:81). That fits: not every wrong run fails the health check. With the wait the core
  stayed healthy each time. `checks/hw/hazards/lasting066.sh` runs one case at a time with a health check after each.

- HAZ-062: the row says "until reset". The card did not show that. A healthy program two seconds later, before any reset, found nothing wrong.

### The pairs of HAZ-083 and HAZ-084 as the kernels have them

Kernels and tt-lab's engine have these pairs without the wait that the documents ask for, in GCC's build and in LLVM's. 28 December, `checks/hw/same_lines/run.py --card`, GCC on both sides. The thread that has the pair in the
kernels issues it, out of a held queue or the replay buffer, with nothing between and with the kernels' distance, while the two other threads keep the scalar and the configuration unit busy: 16 cases for each pair. In every run the
planted pairs were wrong in every case, on both threads: `MULDMAREG` and then `WRCFG`, `RDCFG` and then `WRCFG`.

| Pair | Tries for each case | Result | Evidence |
|---|---|---|---|
| Inkling, unpack thread: `RDCFG 12, w`, then `ADDDMAREG`, w = 0x4c, 0x4d, 0x7c, 0x7d | 4,000,000 | never wrong | [15:24Z](../../evidence/same_lines-20261228T152418Z-card-a9f40f6.json) |
| Inkling, pack thread: seven pairs of `SETDMAREG` and then `WRCFG`, and the two functions of `llk_pack_common.h` that have them | 4,000,000 | never wrong | the same |
| `SETDMAREG 0xffff, 0x38`, then `WRCFG 28, 0x19` | 4,000,000 | never wrong | [15:58Z](../../evidence/same_lines-20261228T155857Z-card-553ac56.json) |
| `SETDMAREG 0, 0x39`, then `WRCFG 28, 0x19` | 4,000,000 | **cannot be seen:** the pair changes the upper half, and the word holds 16 bits | [15:43Z](../../evidence/same_lines-20261228T154343Z-card-aacfdd9.json), [15:49Z](../../evidence/same_lines-20261228T154916Z-card-2c2ed3a.json), both failed |
| `RDCFG 12, w`; `ADDDMAREG`; `STALLWAIT(CFG, THCON)`; `WRCFG 12, w`: the address step of matmul, all four words | 4,000,000 | never wrong | 15:43Z |
| the same with `ADDDMAREG` only | 4,000,000 | **wrong in 16 of 16 cases** | 15:43Z |
| the same with the `STALLWAIT` only | 4,000,000 | never wrong | 15:43Z |
| tt-lab's engine, unpack thread: 21 pairs of `SETDMAREG` of register 0 and then `WRCFG`, nothing between | 2,000,000 | never wrong | [16:02Z](../../evidence/same_lines-20261228T160210Z-card-348dd5d.json) |

- "Never wrong" is one chip and these tries. The documents say that `SETDMAREG` takes one cycle and that `WRCFG` may start while it runs (`ScalarUnit.md`), so the wait is asked for all the same
- **Bits that a word holds,** read from the card and compared with `cfg_defines.h`: equal for 0x01, 0x15, 0x18, 0x19, 0x48, 0x49, 0x4c, 0x4d, 0x56, 0x78, 0x7c and 0x7d. For 0x40, 0x41, 0x70 and 0x71 the header describes four words under one name, so it
  does not say what one of them holds
- **A program of mine that cannot tell counted "wrong"** (15:43Z), and the simulator did not show it, because it puts these words elsewhere. "Cannot tell" has a name and a count of its own now, and is no pass
- The run of 15:59Z ended with an error behind its last case, so its record says failed. 16:02Z is the same run in full
- `repo.changed` in these files' `missing`: "git cannot read this checkout here, so changed files have no names". Whether the tree is clean is found out on the host before the start, and it was

### HAZ-021 as the kernels have it: the `STALLWAIT` protects

`SFPCONFIG 0x330, 8, 1`, `SETC16`, `STALLWAIT 0x100, 0x10`, `SFPLOADMACRO`, with the kernels' exact words and an old setting that differs. `checks/hw/hazards/setting.py --card`, 1,280,000 lanes for each case,
[15:29Z](../../evidence/hazards_setting-20261228T152942Z-card-797f264.json).

| Between `SFPCONFIG` and `SFPLOADMACRO` | `SFPCONFIG` starts at once | held back by an `SFPSWAP` in front |
|---|---|---|
| nothing | always wrong | always wrong |
| `SETC16`, or one NOP | never wrong | always wrong |
| `STALLWAIT 0x100, 0x10` | never wrong | never wrong |
| `SETC16` and the `STALLWAIT`, as in the kernels | never wrong | never wrong |

This `STALLWAIT` blocks the vector unit and waits for the matrix unit, not for the vector unit. **Why it is enough is not known.** `SETC16` passes a held writer like the instructions of FND-051 do, so it protects nothing by itself.

### HAZ-070: where the state comes from

Lines of the kernel library that ships with SFPI 7.94.0, under `tt_llk_blackhole/`. After these, unpacker 0's last clear is minus infinity:

- `llk_lib/llk_unpack_AB_reduce.h:52`, for a maximum
- `llk_lib/llk_unpack_tilize.h:566`, if its template argument `neginf_srcA` is set
- `llk_lib/experimental/llk_unpack_A_topk_xl_copy.h:32`, `:67`, `:80`
- `llk_lib/experimental/llk_unpack_A_top32_rm.h:83`
- `llk_lib/experimental/llk_unpack_block_max8_fpu.h:29-38`
- `common/inc/ckernel_template.h:134`, a constant for other functions

No library function clears `SrcA` with ones, only two of Tenstorrent's tests do, on purpose (`custom_mm_test.cpp:121`, `matmul_custom_compressed_test.cpp:65`). They say why:
the value "outlives kernels". V4a confirms it: core (0,0) was found unsafe once, after the block with these two tests.

Tenstorrent has since put the waits around the clear in `experimental/llk_unpack_AB_custom_mm.h:224` and `:226`, and in
`experimental/llk_unpack_AB_compressed_custom_mm.h:104` and `:106`. `experimental/llk_unpack_AB_face_compressed_mm.h:354` has none. The images of both user models hold
the first two without waits (`llk_unpack_AB_custom_mm.h:257`, `llk_unpack_AB_compressed_custom_mm.h:174`).

### Can these tests see a fault at all?

HAZ-067 raised the question. In its eight runs with block formats no lane could show a difference, whatever happened. My script took that for "went wrong" and printed PASS
for the four cases without the wait. The evidence library had refused all eight. They are withdrawn, and the script now fails if nothing can show. The other tests:

| Test | How it was checked | Result |
|---|---|---|
| HAZ-021, 083, 084, 085, also with the other threads at work | `checks/hw/hazards/planted.py --card`, 00:24:20Z: the deciding instruction is a `NOP`, so the old value stays | all 524 cases, those with the wait too, count each of 20,000 tries as wrong |
| Other vector rows (`vector.py`) | read: it fails if no lane can show a difference | in place since its first run |
| Late write (`late/run.py`, `word.py`) | read: fails if a result is right without the wait. `word.py` fails on the simulator | in place |
| `_softmax_k_` | a third form with the late write built in | differs in 55 to 73 of 320 words |
| HAZ-070 | the state after a clear with ones | 100 of 100 calls wrong |
| HAZ-066 | It gave a false pass at 01:16Z: it read rows of `SrcA` that the unpack does not write, and only `Dst` could show a loss | withdrawn, corrected. `vector.py` now fails if any one result shows nothing |
| HAZ-082, 100, 101 | `planted.py --card`, 01:14:33Z | seen, 568 of 568 cases with the ones above |
| HAZ-030, 031, 080, 081, 086, 087, 102, 103 | **not checked** | their "never" is weaker |
| HAZ-021 in ttnn's operations (`kernels/haz_021.py`) | **not checked**. It compares with and without the wait only | the row rests on the compiled forms above |

So "harmless" for HAZ-021 stands: with the old setting left in place, the forms of the compiled kernels are wrong in every try, and as they are in none.

## The wait that GCC leaves out (HAZ-007, HAZ-008, HAZ-009)

`SFPSETEXP`, `SFPSETMAN` and `SFPSETSGN` read the register that they overwrite. If the instruction before them is a multiply-add that writes it, they
see its old value on Blackhole, and GCC leaves no instruction between. `copyexp(c, a * b)`, `copyman(c, a + b)` and `copysgn(c, a * b + c)` are such lines.

| Question | Answer | Shown by |
|---|---|---|
| Is the result wrong on the card? | Yes: 7 of 7 expressions, 134 and 132 of 448 words for seeds 1 and 2. With an `SFPNOP` none. `late.py` predicts every word | `checks/hw/late/run.py --card` |
| Which releases? | 7.67.0, 7.76.0 and 7.94.0 alike | the same with `--sfpi` |
| Random programs? | Seed 41: 43 of 949 wrong. Seed 42: 31 of 955 wrong, and one more that the judge took for a merge (below). All predicted | `checks/hw/generated.py`, `checks/hw/late/predict.py`, `word.py` |
| The user's models? | No such pair in 11,826 compiled files | `checks/hazards/check.py --certain` |
| Tenstorrent's kernel library? | None that GCC chose, for any of HAZ-001 to HAZ-017, in 21,153 different programs from all 140 test files | `checks/hw/late/library.py`, which finds a planted one |

One pair in the library is written by hand: `_softmax_k_`, `ckernel_sfpu_softmax_k.h:139-140`, `SFPMAD` and then `SFPSWAP` of its result (HAZ-010). It does no
harm: `SFPSWAP` compares the old value but moves the new one, and both are far below the 1.0 they are compared with. The function gave the same 320
words with and without the wait for each of three seeds (`checks/hw/late/softmax_k.py`).

**A judge can hide it.** `card_l6_d6_05c05d0dfffa` (seed 42) has the pair in a loop, and my first report called it right on the card. It is not: the card
gave the late result in all 17 words that can show it. Behind a multiplication by one the late write shows only in lanes with NaN, and there it looks
like the merge MRG-006, which the judge accepts. `generated.py` now names each program that is accepted only as a merge.

## Resets and stalls

28 December, after 01:14Z: resets at 01:32:42Z (HAZ-066 had damaged the core, above) and 01:37:47Z (the same, on purpose), and the planned ones after `lasting067.sh`. None after a stall.
Seven resets for HAZ-062 and HAZ-065, 00:15:28Z to 00:23:04Z. The two cases of HAZ-065 without a wait stalled the core and were stopped after 60 s without progress. Two resets for HAZ-070, 23:25:55Z and 23:27:18Z, 41 s each. The known GCC program passed after both. Before those, three resets, all from tests of the runner that stop a program on purpose or of its recovery: 18:39:47Z, 20:55:51Z, 20:58:07Z. 41 to 43 s
each. No check stalled the card. The first test of the guard left the user's model down for 7 minutes, and the end of a login session left
it down for two hours before the guard existed.

## Not run

V7 in `speed` mode, G1, G2 and G3. The states `held` and `card-dead` of the probe were never seen for real.
