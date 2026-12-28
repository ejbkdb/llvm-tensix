# LLVM's kernels on the card

What programs built by LLVM did on the card, from 28 December 2026 on. Times are UTC. GCC's own baseline is in [`baseline.md`](baseline.md).

Two rules hold for every program here:

- Nothing of LLVM's goes to the card before S1's checker has judged that very file against GCC's build of the same kernel. `checks/hw/gate.sh` does that at the link, by the
  integrator's rule in `checks/hw/gate_compare.py`, and a refused program cannot run. `checks/hw/test_gate.py` plants a fault for each way to be refused, and cases that have to pass.
- Compilers are frozen copies whose commit is known (`checks/hw/compiler.py`).

## The state on 28 December: tensix 2327fc593 with whole models

**recursive_tbd is right in every frame. Inkling is not right yet: 1 of 5 answers. The fast Qwen cannot be loaded with all of LLVM's programs. With one program from GCC it is right.** No gate judged Inkling's and
Qwen's programs here: the integrator decided that the comparison of the answers is the test.

| Model | From LLVM | Result against GCC | Record |
|---|---|---|---|
| recursive_tbd | all 14 kernel programs, and each of the five alone | 6 of 6 runs equal: 2,400 frames and the final state | [v6](../../evidence/v6-20261228T190549Z-card-34d3c35.json) |
| Inkling | every kernel. The firmware is GCC's | **1 of 5 answers equal.** The others part after 90 to 764 characters | [v7](../../evidence/v7-20261228T190658Z-card-34d3c35.json) |
| Fast Qwen | all 17 firmware programs | **No answer:** `brisc_qwen38_prefill_vc` is too big for the engine | [v8_serve](../../evidence/v8_serve-20261228T193146Z-card-b0ffcbd.json) |
| Fast Qwen, **a workaround** | 16 programs, `brisc_qwen38_prefill_vc` from GCC | 5 of 5 answers equal, then 84 of 84 with one user | [v8](../../evidence/v8-20261228T194458Z-card-6269bad.json) |

The record of the fast Qwen's comparison says FAIL only because GCC's file holds 50 prompts and this one 5.

### Speed

| Model | Measured | GCC | LLVM | Difference |
|---|---|---|---|---|
| recursive_tbd | million cycles a frame | 5.302 | 5.486 | 3.5 % slower. GCC's own spread is 0.02 % |
| Inkling, 1 user | tokens a second | 98.5 | 89.7 | 8.9 % slower, **other texts** |
| | first token, s | 0.126 | 0.120 | 4.7 % less, other texts |
| Inkling, 16 users | tokens a second, each user | 17.6 | 18.0 | 2.1 % more, inside GCC's spread of 2.9 %, other texts |
| | first token, s | 1.539 | 1.492 | 3.1 % less, other texts |
| Fast Qwen, 1 user, workaround | tokens a second | 115.0 | 114.1 | 0.75 % slower, the same texts |
| | first token, s | 0.148 | 0.148 | none. It comes from the program that GCC built |
| Fast Qwen, 8 users, workaround | tokens a second, all together, by round | 198 to 208 | 154 to 217 | **not judged** |

- **Set-up.** Six rounds of 14 prose prompts, 512 tokens each. GCC has three starts for Inkling and one for the fast Qwen, LLVM one each. So this is a measurement and no pass of `faster`, which takes three starts.
- **Inkling's texts differ in all 14 prompts.** It guesses tokens ahead, and how many are right depends on the text. So the 8.9 % are of two compilers and of two texts.
- **Qwen with 8 users** has a context of 16,384, not the user's 131,072. The engine takes 8 users at most. GCC itself gives other texts from round to round in 8 of the 14 prompts. The host was
  busier for LLVM, load 36 to 53 against 6 to 12.
- **recursive_tbd's loss is in the math program:** alone it takes 5.529 million cycles. The reader alone takes 5.265, the three others 5.302.
- Files: `simple-2327-speed-20261228T191517Z` against the baseline's three starts in work/out/HW/v7, and `gcc-speed1-20261228T193252Z`, `gcc-speed8-20261228T193942Z`, `2327fc593-gcc-prefill-speed1-20261228T194453Z` and
  `-speed8-20261228T195135Z` in work/out/HW/v8.

### The prefill program does not fit

The engine puts its configuration at 0x28000 = 163,840 (`TT_PF_L1_CONFIG_ADDR`, `qwen38_pf_fw.h:87`) and refuses a longer `.bin` (`tt_backend.cpp:3896` to 3899). That check leaves out `.bss`. The end in memory counts:

| Program | GCC's end | LLVM's end | The engine |
|---|---|---|---|
| `brisc_qwen38_prefill_vc` | 0x27138 | 0x2988e | refuses it |
| `brisc_qwen38_prefill` | 0x26fb8 | 0x2820e | takes it, though its variables would lie in the configuration. Read, not tried |
| `brisc_qwen38_batch_mtp_vc` | 0x26354 | 0x27478 | fits |
| `brisc_qwen38_decode_vc` | 0x1bb54 | 0x203c0 | fits |

## V4b: ttnn's operations, all five processors from tensix 85e6ca596

**18 of 19 programs equal GCC bit for bit. `where` is wrong, by a fault of the compiler (FND-043). With bb30de700 all 19 are equal, see below.**

| Programs | When | Result | Evidence |
|---|---|---|---|
| `add`, `mul_f32`, `add_int`, `add_bcast`, `exp`, `relu`, `sigmoid_f32` | 02:05 | equal | `v4b-20261228T020552Z` (the run as a whole failed: the gate stopped the eighth program) |
| `concat`, `typecast`, `transpose`, `matmul`, `matmul_bfp8`, `max`, `sum`, `layer_norm`, `tilize`, `untilize` | 02:17 | equal | `v4b-20261228T021721Z` |
| `where` | 02:17 | 226 of 12,315 bytes differ | the same |
| `softmax` | 02:34 | equal | `v4b-20261228T02340*Z` |

The gate as it is now would refuse ten of the 95 programs, for the fault below: the unpack programs of `eltwise_binary_no_bcast`, `eltwise_binary_row_bcast`,
`eltwise_binary_sfpu_no_bcast`, `eltwise_sfpu` , `ternary_sfpu_no_bcast` and `transpose_wh`, and the pack program of `tilize`. Most ran before that rule existed and were right. That was timing:
the harm needs the instruction to fall into the few cycles in which the math thread has a macro waiting.

## Rehearsal of G1, tensix 26334d348

**The outputs are equal: recursive_tbd with all 14 kernel programs from LLVM gives GCC's result bit for bit in 6 of 6 runs, 3 resident and 3 in stream mode.** Each frame's top 100 and the final filter
state over 2,400 frames, no options. 28 December, `checks/hw/g1.sh`. G1 itself needs a compiler with C1 to C3.

- **tt-metal's firmware is GCC's in every run here** (ADR-011). LLVM builds the kernels, tt-metal's dispatch kernels included
- **The gate passed with the checker of 1625354, and the proof of that checker was still running when the card started.** The gate had refused 22 pairs in the unpack program. HW took that for a fault of the
  checker, repaired it and went on; it should have gone to the integrator first. What the checker's proof says stands under "The checker's change" below
- Before it, all on the card: `where` right 20 of 20 times, V4b 19 of 19 equal, LLVM's own waits and the late write with seeds 11 to 13, `dst_reg++` behind a multiply-add
- **The record of the run says "fail", for the speed alone:** 220.4 against 250.2 frames a second, at a load of 120 to 166 on the host. That is no judgement of the compiler. The time is measured again on a quiet host
- Cycles do not depend on the host: 5.574 against GCC's 5.302 million a frame, the same in all three runs, 5.1 % more. It was 6.6 % with aeeb4e9eb
- **On a quiet host, 08:02Z to 08:07Z, the same programs: resident 242.0 frames a second against 254.4, 4.9 % less. In stream mode 198.3 against 198.5.** 3 runs each, all 12 bit-equal. The record says
  "fail" for the 4.9 %. That is what C2 and C3 have to remove. Load 8.9 at the start, 1.6 to 6.8 after. [V6](../../evidence/v6-20261228T080248Z-card-3293e1e.json)

Where the 5.1 % come from: one k22 program from LLVM, the other four from GCC. **Each row but the first and the last is one run**, resident, all bit-equal. The cycles did not vary between runs in any earlier measurement

| Program from LLVM | Million cycles a frame | Against GCC |
|---|---|---|
| none (GCC) | 5.302 | |
| math | 5.541 | +4.5 % |
| reader | 5.351 | +0.9 % |
| writer, unpack, pack, each alone | 5.302 | 0 |
| all 14 kernel programs | 5.574 | +5.1 % |

tt-metal's dispatch programs were not run alone.
- Evidence: [the outputs](../../evidence/v6-20261228T074116Z-card-1625354.json), [the runner](../../evidence/v6-20261228T074114Z-card-1625354.json), [the gate](../../evidence/hw_gate-20261228T074116Z-card-1625354.json)

### The checker's change

`checks/hazards/{program,check,macro}.py`, commits 1625354 to the last one named here, 28 December. **Proof: 418 different real programs, `main`'s checker 6a7dd73 against this one. 111 findings are gone, all possible, none
certain. 1,674 are new, none certain. 4 went from possible to certain, none the other way.** Tools: `work/out/HW/tables/same7.py`, `an10.py`, results `res10.json`.

What changed
- One of two words that a program puts into the MOP, and its other word: both are followed. Before, `main` missed a pair there. 15152d8
- A state set at its limit of 2,000 lost states, and which ones depended on chance: one version gave 886 and 898 findings for the same program. A MOP with more than 64 combinations was cut off. Now each
  slot is asked on its own there: wider than the truth, never less. b119b7a
- **Such a pair is not certain.** Two contents that were looked up one by one need never stand there together. The finding is "possible" and says "contents taken one by one", the judge and the gate count
  these apart, and the gate lists those that are not hand-written. ef15315. 819 such pairs in 3 of the 418 programs, all built by GCC: tt-lab's `trisc1_pf` 682, Inkling's `attn_prefill_compute` 119, Qwen's gated delta rule 18
- Macros with the same address, word and schedule are walked once. In `attn_prefill_compute` both versions of macro.py report the same 1,809 different things, in 62 instead of 650 CPU seconds

The 111 that are gone
- HAZ-084, 31 in 20 programs: the register of WRCFG was unknown and is now known as 4 or 8, and SETDMAREG writes another one
- HAZ-066 (24) and HAZ-067 (42), 5 programs: a configuration store between the two unpacks had an unknown address and could have changed IF_SEL or the format. In the one program that was followed it is word 76, which is neither. The other four were not followed
- HAZ-100, 14 in 5 programs: the word that the store writes is known now and is not the one that RMWCIB reads. Read from the findings only

The 4 that became certain: HAZ-084 in the pack program of V4b's `tilize_metal2`, `SETDMAREG 0,0,0,8` then `WRCFG 4,0,180` and `SETDMAREG 0,512,0,16` then `WRCFG 8,0,180`, in GCC's build and in LLVM's. All halves are hand-written, by the library.

- `trisc1_pf`: 1 certain finding, HAZ-014, which `main`'s checker had too. 10 others were certain for some hours and are pairs taken one by one. Who chose the instructions cannot be said: the program has no line numbers
- **Time:** `attn_prefill_compute` 82 s on a host with load 120, above the bound of 60 s and accepted by the integrator. All others below 32 s, no program above 0.45 GB
- The 179 files that ran on the card, judged again: 0 refused, the same counts, no pair taken one by one among them
- Unpatched and patched macro.py print another text for 804 of 929 findings: the text is that of the first report for two addresses, and the old order was that of a Python set

### LLVM's firmware, on the simulator only

Not used anywhere, G1 does not ask for it (ADR-011). With [this patch](firmware-llvm.patch) to `checks/cc` and `checks/v4/metal.py`, tt-metal's five firmware programs for the Tensix cores come from LLVM 26334d348 as well, and V4b
passes 19 of 19. The checker: 0 certain and 6 possible findings, in brisc. It keeps GCC's `tmu-crt0.o` and needs `TT_METAL_DISABLE_PRECOMPILED_FW=1`. The Ethernet cores' firmware stays GCC's.

## Rehearsal of G2 without the card: all of Inkling's programs, tensix d475164af

`checks/hw/gated.py ... -- checks/v5/run.py --sets inkling --full`, 28 December, 13:26Z. GCC's side is SFPI 7.67.0, as in the user's image, and equals the user's cached programs (V5 PASS, 12:32Z).

**These are all kernel programs that the model loads.** The kernel cache of a server that had answered V7's prompts holds 4,200, and the corpus holds the same 4,200, name for name. 42 of them are exact
duplicates of others (`sampling`, 21 on brisc and 21 on ncrisc), so 4,158 were built. tt-metal's own dispatch kernels are among them. Its firmware is not: it stays GCC's (ADR-011).

| Processor | Build | Do not build | Refused by the gate | Allowed | Refused, by row (a program can count in several) |
|---|---|---|---|---|---|
| brisc | 1,127 | 0 | 0 | 1,127 | |
| ncrisc | 961 | 0 | 0 | 961 | |
| trisc0 | 690 | 0 | 195 | 495 | HAZ-083 187, HAZ-100 9, HAZ-103 1 |
| trisc1 | 690 | 0 | 16 | 674 | HAZ-021 16 |
| trisc2 | 690 | 0 | 93 | 597 | HAZ-084 76, vector unit 9, HAZ-100 8 |
| All | 4,158 | 0 | 304 | 3,854 | |

Does GCC's program of the same kernel have the refused pair too, from the same two source lines?

| Row | Refused programs | GCC has every such pair | Pairs | Kernels | Why it is refused all the same |
|---|---|---|---|---|---|
| HAZ-083 | 187 | 187 | 8,728 certain | attn_prefill_compute 46 of 46, attn_prefill_kv_compute 23 of 46, glue_rows 96 of 102, glue_step 22 of 22 | the way goes through a MOP or REPLAY, so there is no number of instructions between, and LLVM has the pair more often |
| HAZ-084 | 76 | 76 | 232 certain | attn_prefill_kv_compute, attn_sdpa, layernorm, residual_norm_compute, sdpa_flash_decode, all programs of each | fewer instructions between than in GCC's, 6 against 7 in the ones read |
| HAZ-021 | 16 | 16 | 16 certain | attn_sdpa, all | a loop, so no number. 32 bytes apart, 40 in GCC's |
| HAZ-100, trisc2 | 8 | 8 | 8 possible | head_stream, all | the operands differ |
| HAZ-100, trisc0 | 9 | 1 | 202 possible | head_stream 8 of 8, glue_step 1 of 22 | GCC's has no pair of this row and these opcodes |
| HAZ-103 | 1 | 0 | 240 possible | glue_step 1 of 22 | the same |
| Vector unit | 9 | 0 | 27 instructions | moe_decode 8 of 24, moe_grouped 1 of 2 | the pack program has vector instructions that GCC's has not, or more of them |

- 286 of the 304 are refused only for pairs that GCC's program has from the same lines, 277 of them for certain pairs. The other 18 are the 8 of head_stream on trisc0, 1 of glue_step and the 9 with vector instructions. That does not make the 286 safe. It says that the source leaves the wait to timing, and that LLVM's code is a little closer.
- Nothing of this ran on the card. d475164af can also move a write to a fixed vector register, so its Inkling programs must not run there.

### The same programs by the rules of the evening

**18 of 4,158 programs are refused, 304 were.** Same programs of d475164af, both sides read again by the checker e0a9ab80af86, 17:08Z to 17:46Z, and judged in the container. Nothing ran on the card. The result is provisional, see below the table.

| Programs | Refused for | Pairs | Why it is refused |
|---|---|---|---|
| head_stream trisc0, 8 of 8 | HAZ-100, store to `Config`, then UNPACR, UNPACR_NOP or RDCFG | 200 possible | GCC's has no pair of this row and these instructions |
| head_stream trisc2, 8 of 8 | HAZ-100, store to `Config`, then RMWCIB0 | 8 possible | The operands differ from GCC's |
| glue_step trisc0, 1 of 22 | HAZ-103, NOP or UNPACR_NOP in a MOP, then its configuration | 240 possible | GCC's has no pair of this row and these instructions |
| moe_grouped trisc0, 1 of 2 | HAZ-083 and HAZ-085, RDCFG and SETDMAREG, `llk_unpack_AB_matmul.h` and `llk_unpack_fast_tilize.h` | 14 certain | GCC has them, but a loop or a call leaves no number of instructions |

- **Freed, 287 programs:** the pairs of HAZ-083, HAZ-084 and HAZ-021 that the measured rules now decide, and the 9 pack programs with vector instructions, judged by the whole folder. Newly refused: moe_grouped trisc0, by the rule that counts instructions.
- **"Allowed" is not "safe".** The checker of this count did not judge code behind a call to an unknown address, and ran past the end of recordings that a loop fills (B6). Both sides are read again with the repaired one.
- My earlier count of 37, not in this report, was made on the host without the sources and is replaced.

## V4a, the kernel library's own tests

**With LLVM d814b8df6, 972 of 1,262 variants ran on the card, and no test that ran is wrong. This is not a pass of V4a: the gate refused 248 variants, 4 do not link, and 38 were not reached.**
`checks/v4/llk.py --card --quick`, 28 December, 11:17Z to 11:35Z. Everything from LLVM, the starter too, Tenstorrent's test tree unchanged.
Evidence: [139 files](../../evidence/v4a-20261228T111718Z-card-2c1d203.json) and [test_topk_narrow_tag.py](../../evidence/v4a-20261228T113031Z-card-2c1d203.json). Both say "fail" because of the refused tests.
[The count](../../evidence/hw_v4a_ran-20261228T121628Z-card-b4ed3e9.json) and [that of the first pass](../../evidence/hw_v4a_ran-20261228T121635Z-card-b4ed3e9.json)

| Variants | GCC | LLVM 9231e7c36, first pass | LLVM d814b8df6, second pass |
|---|---|---|---|
| **ran** | 1,262 | 854 | **972** |
| refused by the gate | | 346 | 248 |
| **does not build** | 0 | **14** | **4** |
| not reached: its test stopped before it, or the job was cut off | | 48 | 38 |

| Tests | GCC | LLVM 9231e7c36 | LLVM d814b8df6 |
|---|---|---|---|
| pass | 1,972 | 1,422 | 1,605 |
| not run: refused, does not build, not reached | | 534 | 367 |
| skipped by the tests themselves | 281 | 281 | 281 |
| wrong value, stall or timeout | 0 | 0 | 0 |
| not reached, job cut off | | 16 | 0 |

### What does not build, and why nobody saw it

**LLVM's math program is too large for 6 variants of topk_xl_test, with d814b8df6.** The linker says "section '.text' will not fit in region 'TRISC1_CODE'". GCC's fit. Four of them were tried in the card run, with both compilers.
The other two are among the 38 that were not reached. They came out when all 24 test files with a refusal were built again without the card, with a compiler call that goes on after a failed link (12:12Z, not kept as evidence).

| Variant of topk_xl_test | Too large by, bytes | `.text` of LLVM, about | `.text` of GCC |
|---|---|---|---|
| 6902851b0cf52ae6 | 20 | 16,216 | 9,008 |
| 6e5edb640b0b7b92, not reached on the card | 20 | 16,216 | 9,008 |
| 9e2d9012d5a8beff | 20 | 16,216 | 9,008 |
| 1b972e7ce753bf92 | 248 | 16,444 | 9,400 |
| ffc713485690eec6, not reached on the card | 2,044 | 18,240 | 9,884 |
| dbef9296c427b80d | 2,236 | 18,432 | 10,240 |

LLVM's size is the room that the linker gives, 16,196 bytes, and the overflow. The cause is with C1. Over all math programs of V4a that both compilers link, LLVM's `.text` is 10 % larger in sum and 1 % in the median.

**The clang of 9231e7c36 aborted on 10 variants, all of matmul_face_compressed_test.** An assertion in `ExprConstant.cpp`, "Expression evaluator can't be called on a dependent expression", while it generated code for `ckernel_code_sequence.h:117`.
d814b8df6 builds all ten. Between the two, B5 moved the search for vectors without a value out of clang (LLVM 7370c9ba24e3), which is the likely reason. It was not tried.

Both were hidden, and the first version of this report counted all 14 as "refused by the gate". The test harness builds the three programs of a variant at the same time and shows only the first error, and the gate had refused another program
of the same variant. The gate now writes each failed build into a file of its own, and `checks/hw/v4a_ran.py` counts it before it looks at refusals. Planted in `checks/hw/test_gate.py`: 84 of 84 with GCC and with clang d814b8df6.

### Other notes

- Most of the gain comes from the checker (B6, main 11fe137). With the same programs of 9231e7c36 it refuses something in 242 variants instead of 360, those that do not build included
- Two variants that ran in the first pass are refused by the new checker: `eltwise_mul_scalar_hifi_test`, trisc0, HAZ-103. Their tests passed, and the results stay as what they are: run under the checker of 1a390a1
- d814b8df6 has a known fault (T1): a write to a fixed vector register can move away from the assembly that reads it. No test that ran shows it. The top-k tests `generic_moe_gate_topk`, `topk_const_leak`,
  `topk_finalize_uint16` and `topk_pack_supplied_indices` ran and pass. `test_topk`, `test_topk_narrow_tag`, `test_topk_xl_split`, `test_topk_xl_fused_macro` and nearly all of `test_topk_xl` were refused, so they say nothing about it
- The builds for the simulator are other programs, because SFPLOADMACRO is switched off there. So their counts are not comparable with these

### The rule for certain pairs, and its repair

A certain pair of LLVM's may run if it comes from the same two source lines as a certain pair in GCC's program, and at least as many instructions stand between, RISC-V included (integrator, 28 December).
The verdict says "certain, from the same lines as in GCC's program". It does not say "safe": it shows only that GCC's program has the same lack of time.

**The count was wrong until 2c1d203** (found by the integrator). A way with a MOP, a REPLAY or a call on it was left out, and the number came from another way, which can be longer. Now there is no number, and so a refusal,
if such an instruction stands on any forward way that can reach the second one, in LLVM's program or in GCC's. `checks/hw/test_gate.py` has seven new cases for it; the rule before the repair lets five through that must be refused.

- First pass: 110 programs had such a pair and 42 of them ran, all in trisc0. Judged again, **none of the 42 is refused**, so their results stand. 18 of the 110 have no number now, and all 18 had been refused before for other pairs
- Second pass: 217 programs have such a pair, 146 of them ran, all in trisc0

### What the gate refused in the second pass, and what could free it

A variant can count in several rows, and the 4 that do not link are among them. "Both have it": GCC's program has a finding of the same row at the same two source lines, and the gate still refuses, because the instruction inside a MOP has another name,
there are more pairs, or fewer instructions stand between. This was counted by program (`work/out/HW/tables/rows2.py`), not read pair by pair. "Open" means that nobody has looked. The numbers of HAZ-059, 066, 067, 069 and 103
include four variants of `topk_test` from test_topk_narrow_tag.py that the count by program leaves out.

| Row | Variants | What it is |
|---|---|---|
| HAZ-100, store to `Config`, then its user | 106 | One program of each of the first two groups was read, by me and by B6, who fixed the branches in a copy to what the values allow. **matmul, 47: false alarm** in that program, 88 of 89 pairs go. LLVM works out the length of a recording before the branch that depends on the same condition, and the checker does not link the two. **topk_xl, 38: false alarm** in that program, 32 of 34 pairs go. LLVM keeps a function that GCC inlines, with branches for a tile that is not full, and its only caller passes 1,024. **matmul_face_compressed, 10:** see HAZ-070. The checker cannot decide these today, and the gate goes on refusing them |
| HAZ-103, store to the MOP's configuration | 104 | **Both have it** in 47. **The checker cannot see it** in topk_xl: `mop_sync()` stands in front of the store, but its address comes from a variable, `pc_buf_base`. The rest is open: SFPSTORE in a MOP, `ckernel_sfpu_topk_xl.h:1124` |
| HAZ-059, unpacker or vector unit, then a semaphore | 59 | **Open** in all but 2. UNPACR_NOP or UNPACR, then SEMGET in `ckernel.h:311` |
| HAZ-084, SETDMAREG then WRCFG, certain | 44 | **Both have it** in 42, with fewer instructions between in LLVM's, or no number. Open in 2 |
| vector unit, instructions of another thread | 37 | **Open.** `sfpu_clamped_silu` (24) and `sfpu_logit_softcap` (12), in trisc2, and one `topk_xl_split`. The source runs this function on the pack thread on purpose. LLVM's program has more vector instructions than GCC's, 312 against 80 in one that was read |
| HAZ-047, MOVA2D then SFPLOAD | 16 | **Open.** `ckernel_sfpu_topk_xl.h:1868`. In one program that was read, GCC's code has the same order without a wait |
| HAZ-066, 067, 069, UNPACR then UNPACR or SETC16 | 13, 11, 11 | **Open.** Nearly all from the one line `llk_unpack_A.h:227` |
| HAZ-070, UNPACR then a clear of both banks, certain | 10 | **New with d814b8df6, probably a false alarm.** `matmul_face_compressed_test`. `TTREPLAY 0,32,0,1` records 32 instructions without issuing them. LLVM fills that recording from functions that it calls, and picks each instruction at run time. The checker says that a call cuts the recording short, and then seems to take the instructions as issued. Read in one program, not proven. GCC's program has no such call |
| HAZ-011, late result then SFPSHFT2 | 3 | **The checker cannot see it.** A TT_SFPSTORE stands between, as the source wants it, and the checker does not know the pushed word |
| HAZ-083, 085, RDCFG and SETDMAREG, certain | 2, 1 | **Both have it** |

### The same programs by today's rules

28 December, evening, without the card: the 3,691 different programs of the second pass read again by the checker e0a9ab80af86 and judged by the rules as they are now. **209 of 1,224 variants are refused, 248 were at noon.**
The programs are those of d814b8df6, so this says nothing about a newer compiler. The other 38 variants of the 1,262 were never built in that run.

- **Freed:** the vector instructions of `sfpu_clamped_silu` and `sfpu_logit_softcap` (36 variants, B6's rule for a kernel's own vector instructions), and the HAZ-070 of `matmul_face_compressed` (10), which was a fault of the older checker
- **New,** because the gate counts instructions and not bytes: `eltwise_unary_sfpu` (HAZ-021) and `fast_tilize_metal_api` (HAZ-083), 1 variant each. GCC's programs have both pairs
- Each cause has an entry in the draft [issues-draft.yaml](issues-draft.yaml), with whose it is: the source's, the checker's, or open. **The numbers and the causes are provisional.** B6 found later that the checker did not judge code behind a call to an unknown address, and ran past the end of recordings that a loop fills. Both compilers' programs are read again with the repaired checker. ISS-020 of the draft, `topk_test`, looked like the compiler's, since GCC's programs have none of its four rows. One variant was read: GCC's has the same MOP, and the checker does not know the words in it
- To repeat: `gate_again.py`, then `gate_compare.py --causes`, both in the container. On the host the sources do not lie at their places, no rule that asks for a source line can hold, and more is refused. I made that mistake with Inkling

### The first pass, tensix 9231e7c36

10:32Z to 10:52Z, checker 1a390a1. Evidence: [the run](../../evidence/v4a-20261228T103241Z-card-144a222.json).

- **My runner cut the job off in its last file.** The checker judged one refused program again for each test, a minute each, no step moved for 322 s, and the runner reset the card at 10:51:55Z.
  Nothing was wrong with the card. The gate now judges the same file once
- GCC's own run lost two tests, because a build worker died for lack of memory. Both files passed when run again (10:13Z to 10:15Z). LLVM's first run was stopped after 3 minutes for the same reason

## recursive_tbd with C1's load latency, tensix d475164af

**The whole frame takes 5.499 million cycles, against 5.574 with d814b8df6 and 5.302 with GCC. So it is nearer to GCC's, and still 3.7 % slower. Every run has GCC's bits.**
28 December, 11:36Z to 12:12Z, resident mode, 2,400 frames, all 24 jobs behind the gate with nothing refused, tt-metal's firmware from GCC (ADR-011). GCC and LLVM take turns inside a run, and the two compilers changed their order from the first round to the second.

| What comes from LLVM | d814b8df6 | d475164af | d475164af against GCC's 5.302 |
|---|---|---|---|
| **every kernel** | 5.574 | **5.499** | +3.7 % |
| math alone (trisc1) | 5.541 | 5.541 | +4.5 % |
| reader alone (ncrisc) | 5.351 | 5.265 | -0.7 % |
| writer alone (brisc) | 5.302 | 5.301, 5.302 | 0 |
| unpack alone (trisc0) | 5.302 | 5.302 | 0 |
| pack alone (trisc2) | 5.302 | 5.302 | 0 |

- Million cycles a frame. Each number is from both rounds; where the rounds differ, both stand there. Inside a run the three values are equal to 0.001
- **C1's expectation holds:** the reader alone takes 5.265, the value of the trial compiler
- **What is left is the math program.** It costs 0.239 alone. C1's change does not touch it
- **Frames a second:** GCC 254.4, d475164af 245.2, d814b8df6 242.0. V6's rule judges this in the four runs of every kernel, since GCC's own runs lie within 0.1 %: **not passed** with either compiler. The single programs ran once in each round, so their speed is not judged
- Stream mode, d475164af only, for the bits: equal to GCC's. Its frames a second vary by 16 % for GCC alone, so they say nothing. The host had a load of 30 to 110

## C1's measurements for recursive_tbd, tensix 9231e7c36

28 December, 10:19Z to 10:29Z, resident mode, 2,400 frames, one program from LLVM, the others and tt-metal's firmware from GCC. **Every run has GCC's bits.** The gate: 0 findings in each of LLVM's programs.
(1) and (3) ran twice, and the cycles agree to 0.001. The user's kernels were not changed: the changes are in copies.

| | Million cycles a frame, GCC | LLVM | |
|---|---|---|---|
| (1) math program, as it is | 5.302 | 5.541 | +4.5 % |
| (1) with the outer loop of `scale_pass` unrolled by 4 | 5.141 | 5.187 | +0.9 % |
| (3) reader, C1's trial compiler, latency of L1 as before | 5.302 | 5.351 | +0.9 % |
| (3) reader, the same compiler, `TRIAL_L1=8` | 5.302 | 5.265 | -0.7 % |

(2) GCC with a loop for each tile in the math program: 0 cycles 5.301, 100 cycles 5.454, 200 cycles 5.619. So the cycles of the math program show in the frame, 1,500 to 1,650 for each cycle a tile.
The unrolled loop makes GCC faster too, by 3.0 %. The trial compiler is `clang-trial-l1-81d19e4bb` and no release.

## Small checks with tensix 9231e7c36 and 7fb40750f, 28 December

- **copy4, repaired:** `checks/hw/copy4` 2 of 2, and V2's functions that the simulator lacks 35 of 35, seeds 1 to 3 (9231e7c36). In V2's accept part `tensix/dyn-bh` and `read-write-uninit` fail: the
  first is a clear refusal for lack of registers, which B3 has
- **The 52 programs of the builtins:** `sfpload_lv` with modes 14 and 15 was a silent fault of LLVM. 7fb40750f repairs it, seeds 1 to 4. The other differences between the compilers:
  - random rounding, six programs: GCC differs from itself in the same six and in no other
  - `sfpgt`, `sfple` and their `_lv`: every lane that is left off was worked out from LLVM's code and the instruction documents, three seeds, no difference
  - 9 programs have no comparison, because one side does not build or run
- **V3's programs:** 21 of 21 with 7fb40750f, seeds 1 to 4
- **FND-061:** `approx_recip` with `RecipMode::IfNegative` is wrong alike with both compilers

## Small programs, 28 December

| What | Compiler | Seeds | Result |
|---|---|---|---|
| B4's four with ROW_MASK (FND-057) | d67e154c3 | 1 to 3 | LLVM right in 4 of 4. GCC wrong in 3, in the 8 lanes that are held off |
| C1's `value-not-set`, `reuse-over-call` | GCC | 1, 2 | both faults show, 32 lanes each |
| C1's eight with L11 changed (FND-058) | e79706929 | 1 to 3 | LLVM right in 8 of 8. GCC wrong in 7, right in `less` |
| Workarounds for GCC in FND-057, `checks/hw/rowmask` | GCC and e79706929 | 1 to 3 | both forms right with both |
| The same without `SFPENCC` | GCC and e79706929 | 1 to 3 | GCC loses the old value in the 8 lanes, LLVM is right |
| V2's functions that the simulator cannot run with LLVM's instructions | 587a783c0 | 1 to 3 | 13 of 14 equal to GCC. `_Z3twov` differs in L1 alone, explained, see the next section |

## V2 on the card, tensix e79706929

28 December, 09:35Z, seeds 1 to 3, behind the gate.

- **The two tests and `_Z3twov` that differed before: 14 of 14 functions agree.** `_Z3twov` differed in L1 alone: with L1 on the list (`checks/v2/not-kept.txt`) nothing else is left
- **The functions that the simulator lacks: 30 of 37 agree.** Of the 7 others, 3 were a silent fault of LLVM and 4 are GCC's
  - LLVM's: `subvec_copy4` and `subvec_shfl1_copy4` put a to d in L0 to L3, GCC puts d in L0 and a to c in L1 to L3. SFPSHFT2 with modes 1 and 2 moves L0, so the four parts were b, c, d and a moved, not a, b, c and d moved
    (`tensix/dyn-bh _Z3fooj`, `tensix/shft2-26462-bh _Z11subvec_copyv`, `_Z16subvec_shfl_copyv`). No caller in tt-lab, Inkling, Qwen or SFPI. Repaired in 9231e7c36. The simulator has neither mode, so only the card could show it. Own programs: `checks/hw/copy4`
  - GCC's: a constant mantissa in SFPSETMAN's immediate (FND-035), four functions. V2 now judges them against GCC's code with the constant in a register and counts them apart. That runs on the simulator too, and all four agree there

## recursive_tbd with every kernel from LLVM, tensix e79706929

**6 of 6 runs of LLVM and 6 of 6 of GCC give the same bits,** 3 resident and 3 in stream mode, 28 December, 09:23Z. tt-metal's firmware is GCC's (ADR-011).

| From LLVM | Million cycles a frame, resident | Against GCC |
|---|---|---|
| none (GCC) | 5.302 in 3 of 3 runs | |
| every kernel | 5.574 in 3 of 3 | +5.1 % |
| the math program alone, one run | 5.541 | +4.5 % |

**Its frames a second do not count.** The load was 64 to 245, and GCC's own three runs gave 254.4, 190.8 and 254.5. V6 printed "speed PASS" for a median of 192.0 against 254.4: the rule allowed a loss as large as GCC's own spread.
V6 now says "not judged" if GCC's runs lie more than 2 % apart (`checks/v6/speed.py`, these numbers are a planted case). The records of 09:24Z and 09:34Z were written by the old rule.

## recursive_tbd with every kernel from LLVM, tensix aeeb4e9eb

**Every kernel of it from LLVM gives GCC's result bit for bit, tt-metal's dispatch kernels too.** Each frame's top 100 and the final filter state over 2,400 frames, without any option. 28 December.
It is a trial and not G1, which comes with a compiler that has the repairs of four silent faults known by then. Behind the gate, nothing refused.

| From LLVM | LLVM's runs that equal GCC's first | GCC's runs, all equal | Resident: million cycles a frame, GCC and test | Evidence |
|---|---|---|---|---|
| the five k22 programs | 6 of 6, three in each mode | 6 | 5.302, 5.654 | [04:12](../../evidence/v6-20261228T041254Z-card-a4864ac.json) |
| and cq_prefetch, cq_dispatch, cq_dispatch_subordinate with its compute programs | 6 of 6, three in each mode | 6 | 5.302, 5.654 | [04:19](../../evidence/v6-20261228T041913Z-card-a4864ac.json) |

- **Speed: 6.6 % more cycles,** the same in all six resident runs. With 85e6ca596 it was 13 %. In stream mode the cycles vary from run to run with both compilers, 7.2 to 9.2 million, so it says nothing here
- **Frames a second are not given:** the host had a load of 90 to 200 on 28 December, and GCC alone went from 137 to 254. V6 judges them all the same and passed, which means nothing on such a host
- **What the gate had read at 04:19:** 36 of the 54 dispatch programs `cq_*` from LLVM only in part. 51,900 of their words lay behind jump tables that the checker could not follow, so
  "0 refused" of that record covers the rest only. What was known of those words then: none is a Tensix instruction, and none loads an address from 0xffe00000 up, where the instruction buffer lies. The checker of commit 01035d6 knows gp and reads
  all of these programs to the end. It judged the same 84 files again without the card: 0 certain and 606 possible findings, 0 refused, the same as before. The runs' results were equal and stand
- Known limits of that reading: in GCC's build 10,353 words of the 9 dispatch programs remain unread, since GCC keeps the table's address on the stack. That can only hide a finding that GCC's build has too, so it makes the
  gate stricter and not looser. No register whose value comes from outside the program is guessed, except gp (`checks/hazards/test_gp.py`)
- The records of that day count "12 runs equal" and mean both compilers. V6 counts them apart since commit aa68850

### The reader

Most of the 13 % was the reader. It alone from LLVM, resident, 3 runs each, every run bit-equal, the same cycles in all three runs of a row. GCC: 5.302 million cycles a frame, 23,480 bytes

| Compiler | Options | Cycles | Against GCC |
|---|---|---|---|
| 85e6ca596 | none | 5.797 | +9.3 % |
| 85e6ca596 | jumps expensive, inlining hint 225, unrolling 150 | 5.367 | +1.2 % |
| B2's ecde96eb6 | none | 5.351 | +0.9 % |
| B2's ecde96eb6 | unrolling 60 | 5.349 | +0.9 % |
| B2's ecde96eb6 | inlining hint 225 | 5.374 | +1.4 % |
| B2's ecde96eb6 | unrolling 150 | 5.342 | +0.8 % |

ecde96eb6 was used for the data movement processors only and is no release. The cause: LLVM split chains of `or` in the reader's scan loop into 16 branches, where GCC has its min and max instructions, and it inlined less in loops.

#### B2's new rule for inlining, 7a7ab88a8

It inlines with a hint of 225 but not into loops above a size, `-inline-loop-threshold`. One program from LLVM, resident, 3 runs each, all bit-equal. The gate had 0 findings each time. GCC: 5.302 million cycles

| Program | Rule | Cycles | Against GCC | Bytes of code | Evidence |
|---|---|---|---|---|---|
| reader | 225, the default | 5.351 | +0.9 % | 17,768 | [04:51](../../evidence/v6-20261228T045130Z-card-a0bffc1.json) |
| reader | 150 | 5.429 | +2.4 % | 17,340 | [05:07](../../evidence/v6-20261228T050728Z-card-a0bffc1.json) |
| reader | 100 | 5.440 | +2.6 % | 16,448 | [04:54](../../evidence/v6-20261228T045401Z-card-a0bffc1.json) |
| reader | no hint inside loops | 5.459 | +3.0 % | 16,564 | [04:56](../../evidence/v6-20261228T045655Z-card-a0bffc1.json) |
| writer | 225, the default | 5.302 | 0 | 2,164 | [05:00](../../evidence/v6-20261228T050022Z-card-a0bffc1.json), a failed run: frames a second only, on a loaded host |
| writer | 100 | 5.302 | 0 | 2,392 | [05:04](../../evidence/v6-20261228T050412Z-card-a0bffc1.json) |

So 225 stays (decided by the integrator). V6 builds with tt-metal's own defines, so the sizes are 220 to 392 bytes above the ones that B2 gives. Whether 225 pays in the user's engine is open.

## The user's engine with LLVM's firmware, tensix aeeb4e9eb: the gate's judgement

**Refused, and nothing of it has run on the card.** 28 December, 15 of 17 programs. `brisc_qwen38_batch_mtp` and `_batch_mtp_vc` are open: the checker did not finish them in an hour. No refusal was traced to an
instruction that LLVM moved or to a wait that it lost. Two groups are not explained pair by pair, marked below. This is a trial with an older compiler, by `checks/hw/gate_folder.py` and `gate_compare.py --table --all-there-is`, without a record

| From LLVM | Certain, LLVM and GCC | Possible, LLVM and GCC | Refused | Programs with a refusal |
|---|---|---|---|---|
| data movement: 8 `brisc`, 1 `erisc` | 307, 389 | 24,563, 33,312 | 179 | `brisc`, `_qwen38_decode`, `_decode_vc`, `_prefill`, `_prefill_vc` |
| compute: 6 `trisc` | 367, 389 | 27,411, 33,312 | 46 | `trisc0_mm`, `trisc0_pf`, `trisc1_pf` |

The counts are for all 15 programs, those from GCC on both sides included.

**What the checker itself caused.** The first judgement refused 5,265 and 67. `wait_tensix(mask)` stays a function with LLVM and is put into each caller by GCC, and the checker ran the masks of all calls
together, so the wait counted as none. It now follows such a function for each call (72a8824). The gate also took a pushed word and the same word in the code for two instructions (0804af8).

| Refused, data movement | Times | Cause |
|---|---|---|
| `UNPACR` or `PACR`, then `MOVA2D` or `ZEROACC` with known rows (HAZ-040, 044, 045) | 126 | LLVM unrolled a loop, so its words are known. GCC keeps the loop and pushes a word whose bits the checker does not know: `qwen38_pf_vec.h:177`, `qwen38_pf_qsa_prep.h:151`. Looked up for `_prefill` |
| vector instructions pushed with a row known at run time (HAZ-041, 042, 045) | 36 | More copies in LLVM's program, 2 for 1. The debug information names only the helper in `fw.h`, so the origin is "undecided". By the sources they are hand-written. Not looked up pair by pair |
| more vector instructions than GCC's | 14 | Copies: every difference lies on a source line that GCC's program has too. In all, LLVM's `_decode` has 607 and GCC's 781. No `brisc` program includes SFPI, so no compiler made one |
| `SETC16` of the configuration state, then three `SETC16` (HAZ-088) | 3 | The unrolled loop of `clear_thread_config`. The four can go out in one cycle. Harmless by SETC16.md:67-68, since a `SETC16` does not read the state. The row in the checker asks for more |

| Refused, compute | Times | Cause |
|---|---|---|
| `trisc1_pf`: matrix and vector instructions in replays, then `SFPLOAD`, `SEMGET` or `SEMPOST` (HAZ-047, 059) | 28 | The source records at a place and with a length known at run time, so the checker allows several contents. LLVM has 3 such recordings and GCC 19. Inferred, not looked up pair by pair |
| `SETDMAREG` of an unknown register, then an access to register 63 (HAZ-101, 102) | 12 | LLVM merged two pushes into one store, so the checker loses which register it is |
| `SETDMAREG`, then `WRCFG` (HAZ-084) | 6 | The order of the source: `set_dma_reg` pushes the low and the high half, `unpack_cfg` then `WRCFG` (`trisc_mm.cpp:33`, 34, 128). GCC keeps `set_dma_reg` as a function there or shares one copy, so its value is unknown or the pair lies further apart. The card showed no harm from this pair (HAZ-084 in `spec/hazards.md`) |

- **How much `0 certain` leaves out:** 5 words of each `brisc` are never read, the same in both builds. They are zeros between the entry and the code
- **SFPLOADMACRO:** none in the sources (220 files). The gate still sees words that could be one, for example `fw.h:71` from `qwen38_pf_sfpu.h:256`: `TT_OP_...(r + 2)` with an unknown r could carry into the opcode. So the rule for
  vector instructions of other threads stays on
- **Time:** about 4 minutes for the 15 programs of one build with 8 threads, on a loaded host. A judgement of both builds takes less than ten minutes, without the two programs above

### The user's present build: HAZ-010 in `trisc1_pf` is not real

By reading, 28 December: a copy of tt-lab's source and the machine code of the user's present build, from GCC. Nothing ran on the card, nothing of the user's was changed.

- **What the checker reports:** 12 possible pairs, a multiply or add into L0 or L1 and then `SFPSWAP L1, L0, 1` at 0x176b70 in `run_qsa_sm_trisc1` (`trisc_qsa.h:138`). In each of them the `SFPSWAP` comes out of the replay buffer
- **It never gets into that buffer.** An instruction is recorded only while a recording is open, and both that this function makes are full before: 17 places and 17 pushed words (0x176a30 to 0x176ae8), then 12 places and 4 times 3 words
  (0x176b04 to 0x176b2c). The other form of the second recording, from place 23, is filled in the same way by the source; its machine code was not counted
- Where the `SFPSWAP` does run, two `SFPLOAD` stand directly before it (0x176b68, 0x176b6c), and HAZ-010 needs a multiply or add. So there is no wait to add and no effect on a result
- The checker says "contents taken one by one" for all 12: it put recordings and places together without having a way of the program for that

**The one certain pair of this program, HAZ-014,** is `SFPMAD` into L4 and then `SFPLOADI L4, 0, 8` at 0x1762c4 in `run_gdn_rec_trisc1`. The mantissa code of `run_qsa_sm_trisc1` would have to stand in place 11 of the buffer while the gated delta rule plays
its own recording without having made it. **Only the sender keeps that from happening:** the data movement core asks for a new recording with the first chunk of each pass (`qwen38_pf_gdn_rec.h:175-179`), and the sparse indexer does the same
(`qwen38_pf_qsa_idx.h:407-430`). The compute program does not check it. If it did happen, the matrix products would be missing and the result wrong with any wait. Whether an `sm` command can come between two chunks was not looked for.

## What each package needs from the card

For the `hw/` tags of the release. All runs have to come from the same compiler, the released one. Written before the runs, so that the results do not choose the rule. Only `hw/K1` is set.

| Tag | Runs that have to pass with the release |
|---|---|
| B1 encodings | V4b with all five processors from LLVM, V6: every Tensix word that runs was encoded by LLVM |
| B2 RISC-V programs | V4b and V6, readers and writers from LLVM |
| B3 registers, B4 conditions, B5 builtins | V3 with two seeds; every V4a variant that ran has GCC's result, and no variant fails to build; V6 |
| B6 waits | `foreign.py`, own_waits and late with three seeds each, increment. No program refused for a pair that the compiler made |
| C1 | the same as B3, and `release.sh compare` |
| S1 table of waits | `checks/hw/hazards` and same_lines with GCC: done, whatever the compiler |
| H0, H1, J1, S2, T1 | nothing that runs on a card: scripts, texts, the generator. T1's programs run as V3 |

A V4a in which the gate refuses variants says nothing about those. A tag that rests on it has to say how many ran.

## The user's engine with LLVM's firmware, tensix e0cb24eee: the groups, paused

28 December, without the card. All 17 programs, both builds with `-g`; each program has the same code with and without it. **12 of 17 have no refusal.** The other five have 3,281 refused findings:
`brisc_qwen38_batch_mtp` and its `_vc` variant 1,616 each, `trisc0_mm` 4, `trisc0_pf` 18, `trisc1_pf` 27. Paused here by the integrator, since this belongs to G3.

| Group | Findings | Answer |
|---|---|---|
| `trisc0_pf`, `SETDMAREG` directly before `WRCFG` (HAZ-084), `trisc_mm.cpp:33-34` and `:128` | 9 certain | **GCC has it too,** 42 certain pairs from line 34, the closest with nothing between. Lines, documents and card below |
| `trisc0_mm`, the same lines | 1 possible | the order of the source. The high half stands between; its register is unknown to the checker, so it does not hide the low one |
| `trisc0_pf`, `trisc0_mm`: `SETDMAREG`, then a RISC-V access to register 63 (HAZ-101, 102) | 12 possible | **not real.** LLVM merged two constants into one push (0x1727bc in `unpack0_mode`). The values are 0x00100010 with a format of 5 to 7, or 0x00400010, so the register is 0 |
| `batch_mtp`, a store to `Config`, then `MOVA2D` from the loop at `qwen38_bm_qsa_sfpu.h:187` (HAZ-100) | 832 possible | **LLVM only knows more.** LLVM unrolls the loop. If GCC's program is given the words of this line, it has all 832. The rule `written` does not take them, since its first half is a RISC-V store and it asks for a Tensix word on both sides |
| `batch_mtp`, `UNPACR`, then `ZEROSRC` in `bm_tensix_init` (`qwen38_bm_mvmul.h:127`, HAZ-064) | 22 certain | GCC has certain pairs from the same lines in 9 of 11 groups, a possible one in the 10th, none for `qwen38_bm_mvmul_run.h:239`. Open: what waits on the way to `bm_tensix_init` |
| `batch_mtp`, `SETDMAREG`, then `WRCFG` (HAZ-084), `qwen38_bm_mvmul.h:33-35` | 5 certain, 2 possible | the 5 certain ones are in GCC's program too, from the same lines. The 2 are open |
| `batch_mtp`, the rest: HAZ-041 311, HAZ-045 282, HAZ-100 101, HAZ-042 34, HAZ-040 17, others 9 | 754 possible | open. With LLVM's words GCC's program has 8 of the 101. A guess for the others: the checker names only the last writer, and the two builds have the code in another order |
| `trisc1_pf`: recorded instructions pushed by one function, `trisc_qsa.h:174` | 25 possible | open. That line names no instruction, so no rule by source lines can take them. GCC's program has possible findings of the same rows |
| `trisc1_pf`, `SFPADD` into L0 at the end of a recording, then `SFPLOADI` into its upper half (HAZ-014), `trisc_qsa.h:230`, `trisc_gr.h:127` | 2 certain | **open, look here first.** GCC's program has this pair as possible only |

Two more in `batch_mtp` are vector instructions, `SFPLOADI`, 110 against 82 in GCC's: open. The table names one of the two `batch_mtp` programs; the `_vc` variant has the same number and was not looked at on its own.
To go on: `work/out/HW/tables/groups.py` (groups by source lines), `w100.py` (GCC's program with LLVM's words), `way.py` (the checker's way between two addresses).

**For the user: `SETDMAREG` and then `WRCFG` without a wait, in the engine as it runs today** (GCC's build). `set_dma_reg` and `unpack_cfg` (`src/trisc_mm.cpp:33-34`, 126-128), the same in `trisc_gdn.h:62-63` and `trisc_moe.h:47-48`.
`ScalarUnit.md` asks for a `STALLWAIT` that blocks the configuration unit and waits for the scalar unit. Harm was not seen: 21 of the engine's own pairs with nothing between, 336 cases of 2,000,000 tries each, one chip,
[16:02Z](../../evidence/same_lines-20261228T160210Z-card-348dd5d.json). That is no proof. Nothing of the user's was changed.

### A search that left recorded code out

My first list of the pairs in Inkling's kernels said that LLVM never has `RDCFG` and then `WRCFG` of one register. 187 programs have it. The search skipped instructions that are only recorded for a `REPLAY`, and it stopped at the first
reader. The planted case "a pair that is only recorded" in `checks/hw/test_gate.py` keeps the gate from that; the list came from a script of mine that no longer counts.

## recursive_tbd, one program after the other, tensix 85e6ca596

**All five of its programs from LLVM give GCC's result bit for bit**, each frame's top 100 and the final filter state, 2,400 frames in both modes. 28 December, 02:35 to 02:46.
It is a trial and not G1: one run in each mode, and tt-metal's own dispatch kernels came from GCC, since LLVM's do not load (FND-044 below). Behind the gate, nothing refused.

| Built by LLVM, the rest by GCC | Equal | Resident: million cycles a frame, GCC and test | Frames a second, GCC and test |
|---|---|---|---|
| writer | 2 of 2 runs | 5.302, 5.302 | 254.4, 254.4 |
| and reader | 2 of 2 | 5.302, 5.797 | 254.4, 232.6 |
| and pack | 2 of 2 | 5.302, 5.798 | 252.8, 227.0 |
| and unpack | 2 of 2 | 5.302, 5.798 | 254.4, 232.2 |
| and math: all five | 2 of 2 | 5.302, 5.992 | 251.7, 221.4 |

**Speed: LLVM's kernels need about 13 % more cycles.** The reader adds 9.3 % and the math program 3.7 %, the other three nothing. GCC's cycles in ten runs of that day lie between 5.302 and 5.314,
so this is far outside what varies. It is still one run for each step and no judgement: that takes 3 runs. Stream mode depends on the host and says nothing here (GCC alone: 7.6 to 8.8).

## V4b and `where`, tensix bb30de700

- **V4b: 19 of 19 programs equal GCC's bit for bit,** 95 programs from LLVM. 28 December, [03:53](../../evidence/v4b-20261228T035301Z-card-36a35c8.json). Behind the gate 67 certain and 641 possible findings, GCC 73 and 749, none refused
- **`where`: right in 20 of 20 runs,** no SFPNOP in its unpack program, [03:51](../../evidence/hazards_foreign-20261228T035147Z-card-36a35c8.json). With 85e6ca596 0 of 20 (FND-043). In the same run GCC's program with one SFPNOP in the
  unpack thread was right once in 20, with one Tensix NOP 20 times
- Noted by the gate and not judged: LLVM has more SFPNOP than GCC in two math programs that use SFPLOADMACRO, `eltwise_typecast` 4 against 0 and `softmax` 21 against 15. Both results are right
