# Findings

Surprises, faults in tools, and places where two sources disagree, each with its proof. **None has been reported to anyone.** Where a finding concerns Tenstorrent's kernels, compiler or documents, it says what we saw and where.

| Word | Means here |
|---|---|
| GCC | SFPI 7.94.0 with GCC 15.1.0, unless another release is named |
| Card | One Blackhole p150a. If a finding does not say that LLVM built the program, GCC built both sides, and the result says nothing about LLVM |
| Not seen in N tries | Just that, for the timings tried. It does not mean that something is safe |
| Repeated: no | One agent's report, not yet a project result |
| Commits concerned | Of our LLVM. **Do not use one of them on the card.** e79706929 and d475164af ran real kernels there last |
| First version | No change is known that broke it. It was not traced commit by commit |
| Repaired | In this project. "GCC" findings are not repaired, LLVM does not have them unless the row says so |
| The instruction documents | [tt-isa-documentation](https://github.com/tenstorrent/tt-isa-documentation), revision `4ddee45f821523564a8736b3c59836c3d7c7e7c9`, folder `TensixTile/TensixCoprocessor` |

`./dev.sh D1 docs/repro/traps.py` shows again those that need only the compilers in the container, and fails if one no longer holds.

## All findings

| ID | What | Who is concerned | Repeated by the integrator |
|---|---|---|---|
| [FND-001](#fnd-001-that-clang-makes-an-object-file-from-a-kernel-proves-almost-nothing) | That clang makes an object file from a kernel proves almost nothing | Whoever judges a compiler without the port | yes |
| [FND-002](#fnd-002-tt-metals-helper-objects-hold-no-machine-code) | tt-metal's helper objects hold no machine code | Whoever links kernels with another compiler. Our checks rebuild them | yes |
| [FND-003](#fnd-003-one-gcc-switch-for-turning-merging-off-does-nothing) | One GCC switch for turning merging off does nothing | Whoever compares with and without merging | yes |
| [FND-004](#fnd-004-a-merged-multiply-add-gives-other-bits-than-a-multiply-followed-by-an-add) | A merged multiply-add gives other bits than a multiply followed by an add | The port, everywhere | yes |
| [FND-005](#fnd-005-the-simulator-does-not-show-a-missing-vector-wait) | The simulator does not show a missing vector wait | Whoever trusts a simulator run | no |
| [FND-006](#fnd-006-five-inkling-kernels-use-an-instruction-the-simulator-leaves-out) | Five Inkling kernels use an instruction the simulator leaves out | Five kernels of Inkling, two of Qwen | yes |
| [FND-007](#fnd-007-clang-ignores-the-attribute-that-keeps-tt-labs-functions-small) | Clang ignores the attribute that keeps tt-lab's functions small | `tt-lab`. The port has the attribute | yes |
| [FND-008](#fnd-008-clangs-front-end-already-reads-almost-everything-gcc-does) | Clang's front end already reads almost everything GCC does | Clang without the port | yes |
| [FND-009](#fnd-009-old-kernels-in-tt-metals-cache-can-make-an-llvm-run-look-correct) | Old kernels in tt-metal's cache can make an LLVM run look correct | Whoever runs kernels of two compilers | no |
| [FND-010](#fnd-010-tt-metals-loader-changes-every-kernel-before-it-runs) | tt-metal's loader changes every kernel before it runs | Nobody, the expectation did not come true | yes |
| [FND-011](#fnd-011-tenstorrents-kernel-library-tests-never-build-a-reader-or-writer) | Tenstorrent's kernel library tests never build a reader or writer | Whoever tests a compiler with that library only | yes |
| [FND-012](#fnd-012-gcc-crashes-on-x--y--z) | GCC crashes on `x && (y \|\| z)` | Users of SFPI 7.94.0 | yes |
| [FND-013](#fnd-013-gcc-crashes-on-long-v_elseif-chains) | GCC crashes on long `v_elseif` chains | Users of SFPI 7.94.0 | yes |
| [FND-014](#fnd-014-gcc-crashes-when-a-run-time-integer-is-assigned-inside-a-condition) | GCC crashes when a run-time integer is assigned inside a condition | Users of SFPI 7.94.0 | yes |
| [FND-015](#fnd-015-gcc-does-not-notice-when-conditions-are-nested-too-deeply) | GCC does not notice when conditions are nested too deeply | Users of SFPI 7.94.0 | yes |
| [FND-016](#fnd-016-a-function-called-inside-a-v_if-can-switch-all-lanes-back-on) | A function called inside a `v_if` can switch all lanes back on | Users of SFPI 7.94.0 | yes |
| [FND-017](#fnd-017-the-chip-can-save-vector-registers-to-a-stack-in-dst) | The chip can save vector registers to a stack in `Dst` | The port, which does not use it | partly |
| [FND-018](#fnd-018-the-cached-kernels-of-two-models-can-be-rebuilt-bit-for-bit) | The cached kernels of two models can be rebuilt bit for bit | Our comparison with 7.67.0 | no |
| [FND-019](#fnd-019-some-kernels-lack-a-wait-that-the-instruction-documents-ask-for) | Some kernels lack a wait that the instruction documents ask for | Hand-written kernel code. No wrong result seen | no |
| [FND-020](#fnd-020-some-vector-programs-give-other-results-than-their-source-says-or-crash-gcc) | Some vector programs give other results than their source says, or crash GCC | Users of SFPI 7.94.0 and 7.67.0 | partly |
| [FND-021](#fnd-021-a-shared-test-driver-can-hide-wrong-results-on-both-sides) | A shared test driver can hide wrong results on both sides | Our checks. Repaired | partly |
| [FND-022](#fnd-022-the-instruction-documents-disagree-with-themselves-in-two-places) | The instruction documents disagree with themselves in two places | Readers of the documents | yes |
| [FND-023](#fnd-023-the-assembler-refuses-some-documented-forms-and-accepts-some-reserved-ones) | The assembler refuses some documented forms and accepts some reserved ones | Whoever writes assembly | yes |
| [FND-024](#fnd-024-gcc-writes-an-instruction-that-its-own-assembler-refuses) | GCC writes an instruction that its own assembler refuses | Users of SFPI 7.67.0, 7.76.0 and 7.94.0 | yes |
| [FND-025](#fnd-025-tenstorrents-linker-crashes-on-a-call-to-a-local-absolute-symbol) | Tenstorrent's linker crashes on a call to a local absolute symbol | Whoever links assembly of his own | yes |
| [FND-026](#fnd-026-v1-fails-for-some-random-seeds) | V1 fails for some random seeds | Our checks. Repaired | the repair |
| [FND-027](#fnd-027-gcc-crashes-on-a-jump-from-v_else-back-to-before-its-v_if) | GCC crashes on a jump from `v_else` back to before its `v_if` | Users of SFPI 7.94.0 | yes |
| [FND-028](#fnd-028-three-builtins-do-something-else-in-gcc-than-the-instruction-or-the-name-says) | Three builtins do something else in GCC than the instruction or the name says | Users of SFPI 7.94.0 | partly |
| [FND-029](#fnd-029-integer-order-wraps-and-float--compares-bits) | Integer order wraps, and float `==` compares bits | Everybody who writes SFPI | yes |
| [FND-030](#fnd-030-sfpi-7670-which-built-two-of-the-models-behaves-differently-from-7940) | SFPI 7.67.0, which built two of the models, behaves differently from 7.94.0 | Inkling, the Lottolabs Qwen | yes |
| [FND-031](#fnd-031-comparing-lanes-does-not-show-a-write-to-the-wrong-configuration-register) | Comparing lanes does not show a write to the wrong configuration register | Our checks | no |
| [FND-032](#fnd-032-mojo-calculates-constant-floats-on-the-host) | Mojo calculates constant floats on the host | Mojo (J2) | yes |
| [FND-033](#fnd-033-mojo-permits-merging-for-every-float-operation) | Mojo permits merging for every float operation | Mojo (J2) | partly |
| [FND-034](#fnd-034-two-more-silent-wrong-results-in-gcc-found-by-random-programs) | Two more silent wrong results in GCC, found by random programs | Users of SFPI 7.94.0. One kernel function, right as tried | yes |
| [FND-035](#fnd-035-gcc-writes-a-constant-mantissa-in-the-wrong-place) | GCC writes a constant mantissa in the wrong place | Users of SFPI 7.94.0. No kernel found | partly |
| [FND-036](#fnd-036-a-qwen-kernel-of-tenstorrent-can-give-wrong-results-with-16-rows) | A Qwen kernel of Tenstorrent can give wrong results with 16 rows | A kernel of the Lottolabs Qwen, in no shipped profile | no |
| [FND-037](#fnd-037-a-baseline-from-the-simulator-must-not-excuse-failures-on-the-card) | A baseline from the simulator must not excuse failures on the card | Our checks. Repaired | the repair |
| [FND-038](#fnd-038-gcc-leaves-out-a-wait-and-simple-code-gives-wrong-results-on-the-card) | GCC leaves out a wait, and simple code gives wrong results on the card | Users of all three releases. One pair by hand found | partly |
| [FND-039](#fnd-039-two-merge-rules-in-a-row-can-turn-0-into--0) | Two merge rules in a row can turn +0 into -0 | Our program generator | yes |
| [FND-040](#fnd-040-one-test-of-llvm-itself-fails-with-our-default-triple-with-and-without-the-port) | One test of LLVM itself fails with our default triple, with and without the port | LLVM's own tests, without the port too | yes |
| [FND-041](#fnd-041-gcc-reuses-a-value-stored-as-f32-although-the-store-changes-denormals) | GCC reuses a value stored as F32, although the store changes denormals | Users of SFPI 7.94.0. Not surveyed | yes |
| [FND-042](#fnd-042-gcc-reads-a-programmable-constant-too-late-after-the-program-has-changed-it) | GCC reads a programmable constant too late, after the program has changed it | Users of SFPI 7.94.0. Not surveyed | yes |
| [FND-043](#fnd-043-a-vector-instruction-in-another-thread-shifts-the-schedule-of-sfploadmacro) | A vector instruction in another thread shifts the schedule of SFPLOADMACRO | LLVM before f6f9c4b59. Repaired | not on the card |
| [FND-044](#fnd-044-tt-metal-does-not-load-kernels-with-llvms-jump-tables-and-v5-does-not-notice) | tt-metal does not load kernels with LLVM's jump tables, and V5 does not notice | LLVM before 4a2d37c9c. Repaired | yes |
| [FND-045](#fnd-045-a---10f-gives-0-from-llvm-and--0-from-gcc) | `a * -1.0f` gives +0 from LLVM and -0 from GCC | LLVM before 9c440f636. Repaired | no |
| [FND-046](#fnd-046-the-stand-in-for-tenstorrents-compiler-gives-a-lone-file-to-gcc-without-a-message) | The stand-in for Tenstorrent's compiler gives a lone file to GCC without a message | Users of our wrapper script. Repaired | the repair |
| [FND-047](#fnd-047-a-table-lookup-could-read-its-operand-after-the-register-had-changed) | A table lookup could read its operand after the register had changed | LLVM from 4a33e0091 to bb30de700. Repaired | yes |
| [FND-048](#fnd-048-gcc-overwrites-a-value-after-x--x-in-a-c-loop-and-in-a-similar-form-its-builds-of-one-file-differ) | GCC overwrites a value after `x = x` in a C++ loop, and in a similar form its builds of one file differ | Users of SFPI 7.94.0. Not surveyed | yes |
| [FND-049](#fnd-049-gcc-does-not-see-that-an-instruction-which-the-program-pushes-itself-changes-the-lanes-and-llvm-moved-code-across-one) | GCC does not see that an instruction which the program pushes itself changes the lanes, and LLVM moved code across one | Users of SFPI 7.94.0, and LLVM up to c340bbc06. No kernel found | yes |
| [FND-050](#fnd-050-gcc-gives-a-use-of-a-constant-before-a-c-if-the-constant-from-inside-the-if) | GCC gives a use of a constant before a C++ `if` the constant from inside the `if` | Users of all three releases. No math program found | yes |
| [FND-051](#fnd-051-neither-a-tensix-nop-nor-a-matrix-instruction-waits-behind-a-vector-writer-that-is-held-back) | Neither a Tensix NOP nor a matrix instruction waits behind a vector writer that is held back | Whoever writes waits by hand | no |
| [FND-052](#fnd-052-clang-dropped-the-store-of-a-byte-when-the-structure-was-read-as-words) | clang dropped the store of a byte when the structure was read as words | LLVM before c6dec6087. Builds without `-mcpu` still | yes |
| [FND-053](#fnd-053-dst_reg-between-a-multiply-add-and-its-reader-removes-the-wait-in-gcc-and-in-llvm) | `dst_reg++` between a multiply-add and its reader removes the wait, in GCC and in LLVM | Users of SFPI 7.94.0, and LLVM before e270b0934. One pair by hand found | no |
| [FND-054](#fnd-054-a-store-right-behind-a-two-cycle-vector-instruction-is-held-back-too-and-the-matrix-unit-passes-it) | A store right behind a two-cycle vector instruction is held back too, and the matrix unit passes it | Whoever writes waits by hand | no |
| [FND-055](#fnd-055-gcc-reuses-a-stored-value-although-a-call-or-an-instruction-written-by-hand-has-changed-it) | GCC reuses a stored value although a call or an instruction written by hand has changed it | Users of SFPI 7.94.0 and 7.76.0. No kernel found | yes |
| [FND-056](#fnd-056-gcc-stores-a-variable-that-it-has-set-only-inside-a-c-if) | GCC stores a variable that it has set only inside a C++ `if` | Users of SFPI 7.94.0. No kernel found | yes |
| [FND-057](#fnd-057-behind-sfpencc-3-10-gcc-and-llvm-took-all-lanes-for-on-although-row_mask-holds-some-off) | Behind `SFPENCC 3, 10` GCC and LLVM took all lanes for on, although `ROW_MASK` holds some off | Users of SFPI 7.94.0, and LLVM before 3ad735a3b. No kernel found | not possible without the card |
| [FND-058](#fnd-058-gcc-takes-l11-for--10-although-a-program-can-change-it) | GCC takes L11 for -1.0, although a program can change it | Users of SFPI 7.94.0 and 7.67.0, and LLVM before 3adbb3ce1. No kernel found | yes, 7.94.0 |
| [FND-059](#fnd-059-gcc-loses-a-value-that-is-copied-in-a-condition) | GCC loses a value that is copied in a condition | Users of SFPI 7.94.0. Not searched | yes |
| [FND-060](#fnd-060-gcc-7670-turns-lanes-on-again-in-an-integer-a--b-inside-another-condition) | GCC 7.67.0 turns lanes on again in an integer `a <= b` inside another condition | Users of SFPI 7.67.0. No kernel found | yes |
| [FND-061](#fnd-061-approx_recipx-recipmodeifnegative-tests-the-sign-of-l0-not-of-x) | `approx_recip(x, RecipMode::IfNegative)` tests the sign of `L0`, not of `x` | Users of SFPI 7.94.0, and LLVM before 4c000760d. No kernel found | by the code only |
| [FND-062](#fnd-062-gcc-7760-loses-the-minus-sign-of-an-integer-constant) | GCC 7.76.0 loses the minus sign of an integer constant | Users of SFPI 7.76.0. No kernel found | yes |
| [FND-063](#fnd-063-gcc-adds-words-to-a-hand-written-recording-and-does-not-say-so) | GCC adds words to a hand-written recording and does not say so | Users of all three releases, and LLVM up to d475164af. No kernel found | yes |
| [FND-064](#fnd-064--g-can-change-the-code-of-llvm) | `-g` can change the code of LLVM | LLVM before 622fb6812. Repaired | yes |
| [FND-065](#fnd-065-llvm-stored-nothing-when-the-value-was-a-programmable-constant) | LLVM stored nothing when the value was a programmable constant | LLVM before 4fd285704. Repaired | no |
| [FND-066](#fnd-066-two-builtins-of-sfpshft2-moved-the-wrong-vector) | Two builtins of `SFPSHFT2` moved the wrong vector | LLVM before 9231e7c36. Repaired. No caller found | no |
| [FND-067](#fnd-067-a-load-of-one-half-of-a-register-lost-the-other-half) | A load of one half of a register lost the other half | LLVM before 7fb40750f. Repaired. No caller found | no |
| [FND-068](#fnd-068-a-register-that-raw-code-shares-with-sfpi-can-lose-its-value) | A register that raw code shares with SFPI can lose its value | **Every LLVM of this project, 2327fc593 too.** No kernel found | partly |
| [FND-069](#fnd-069-gcc-does-not-hold-a-register-over-a-statement-without-a-vector-result) | GCC does not hold a register over a statement without a vector result | SFPI 7.94.0. Not searched in real programs | yes |
| [FND-070](#fnd-070-a-stallwaitcfg-pack-does-not-hold-a-write-behind-a-risc-v-store-to-config) | A `STALLWAIT(CFG, PACK)` does not hold a write behind a RISC-V store to `Config` | The kernel library's source, with GCC and LLVM alike. No wrong answer known | no |

## Compilers

### FND-001: That clang makes an object file from a kernel proves almost nothing

SFPI's header `tensix_builtins.def` declares every Tensix builtin as an ordinary function. Clang without the port compiles each use into a call to a function that does not exist. The object file looks fine and can never link.

| | |
|---|---|
| Proof | `docs/repro/traps.py` shows the undefined call. With `spike/recursive_tbd/` clang accepts all five programs: the math program has 561,700 bytes with 33 different undefined Tensix functions, GCC's 6,140 bytes |
| Reported by | The first experiments; repeated by D1 |
| Repeated by the integrator | yes, 2026-12-27, with `docs/repro/traps.py` |
| Consequence | A kernel counts as built only when it links with no undefined function (REQ-008) |

### FND-003: One GCC switch for turning merging off does nothing

`-mno-tt-tensix-optimize-combine` is accepted, but a multiply and an add still become one `SFPMAD`. `-fdisable-tree-rvtt_combine` works.

| | |
|---|---|
| Proof | `docs/repro/traps.py`, MRG-110 |
| Reported by | The plan; repeated by D1 and S2 |
| Repeated by the integrator | yes, 2026-12-27, with `docs/repro/traps.py` |

### FND-007: Clang ignores the attribute that keeps tt-lab's functions small

Clang without the port warns that it ignores `[[gnu::optimize("Os")]]` and compiles without it. The programs may then not fit their memory.

| | |
|---|---|
| Concerns | `tt-lab`, which marks many functions with it (`packages/G3.md`) |
| Proof | `docs/repro/traps.py`, on a small function of our own |
| Reported by | The plan; the clang part repeated by D1 |
| Repeated by the integrator | yes, 2026-12-27, with `docs/repro/traps.py` |

### FND-008: Clang's front end already reads almost everything GCC does

Of 296 cached builds of Inkling kernels in the first experiment, both accepted 149, only GCC 2, only clang 2, and neither 143.

| | |
|---|---|
| Limits | Object files only, so FND-001 applies to all of them. Clang needed small changes to SFPI's headers. The 143 failed because that harness did not know the kernels' own settings |
| Proof | `spike/results.json`, counted again by `docs/repro/traps.py`. The builds themselves were not run again |
| Reported by | The first experiments |
| Repeated by the integrator | yes, 2026-12-27, with `docs/repro/traps.py` |

### FND-012: GCC crashes on `x && (y || z)`

A condition in `v_if` with an "or" to the right of an "and" stops GCC with an internal compiler error.

| | |
|---|---|
| Proof | `docs/repro/traps.py` at `-O2`. MSK-063 for every optimisation level |
| Reported by | S2; repeated by D1 at `-O2` |
| Repeated by the integrator | yes, 2026-12-27, with `docs/repro/traps.py` |
| Consequence | GCC cannot be the answer key for such programs. The program generator avoids them. LLVM may accept them |

### FND-013: GCC crashes on long `v_elseif` chains

A `v_if` with four `v_elseif` stops GCC with an internal compiler error at `-O2`. The same program builds at `-O3`.

| | |
|---|---|
| Proof | `docs/repro/traps.py`. MSK-064 has the limits for other levels |
| Reported by | S2; repeated by D1 at `-O2` and `-O3` |
| Repeated by the integrator | yes, 2026-12-27, with `docs/repro/traps.py` |

### FND-014: GCC crashes when a run-time integer is assigned inside a condition

`v_if (a < 0) { r = x; } v_endif`, with `x` an integer known only at run time, stops GCC with a segmentation fault.

| | |
|---|---|
| Proof | `docs/repro/traps.py`. MSK-065 has the cause |
| Reported by | S2; repeated by D1 |
| Repeated by the integrator | yes, 2026-12-27, with `docs/repro/traps.py` |

### FND-015: GCC does not notice when conditions are nested too deeply

The chip keeps saved masks on a stack of 8 entries. GCC compiles programs that need more, without a warning. 9 nested `v_if` work and 10 do not: on the simulator they stop with a stack overflow.

| | |
|---|---|
| Proof | `VectorUnit.md:200-224` gives the 8 entries and forbids pushing onto a full stack. On the simulator MSK-061, in [S2's check](../evidence/s2-20261227T212542Z-simulator-2f6cf6c.json) |
| Not shown | The card |
| Reported by | S2 |
| Repeated by the integrator | yes, 2026-12-27, with S2's check |
| Consequence | LLVM reports an error, see [ADR-013](decisions/ADR-013-mask-limits.md) |

### FND-016: A function called inside a `v_if` can switch all lanes back on

If a called function is not inlined and uses a condition itself, it ends by enabling all lanes. The rest of the caller's branch then writes
lanes it should not. GCC also assumes that calls keep the vector registers, though no function saves them.

| | |
|---|---|
| Proof | MSK-062, `checks/S2/sim/call_in_if.cc`, on the simulator in [S2's check](../evidence/s2-20261227T212542Z-simulator-2f6cf6c.json) |
| On the card | The same lanes are wrong (FND-020) |
| Reported by | S2 |
| Repeated by the integrator | yes, 2026-12-27, with S2's check |
| Consequence | LLVM reports an error, see [ADR-013](decisions/ADR-013-mask-limits.md) |

### FND-023: The assembler refuses some documented forms and accepts some reserved ones

`sfpaddi L1,1,2` uses a documented mode and is refused. `sfpaddi L1,1,4` uses a mode the documents do not define and is accepted. Other instructions have the same.

| | |
|---|---|
| Proof | `docs/repro/traps.py` for these two. `spec/instructions-notes.md` lists all cases, and `checks/hazards/encoding.py` tries them |
| Reported by | S1; the example repeated by D1 |
| Repeated by the integrator | yes, 2026-12-27, with `docs/repro/traps.py` |
| Consequence | `spec/instructions.yaml` keeps "what the assembler takes" apart from "what the chip does". LLVM writes the refused forms as plain words |

### FND-024: GCC writes an instruction that its own assembler refuses

If the result of `subvec_shflror1` or `subvec_shflshr1` is never used, GCC can write `SFPSHFT2 L8, L0, 0, 3`. The assembler accepts only L0 to L7 there, so the program does not build.

    b = subvec_shflror1(a); b = a * a;        // default flags are enough

| | |
|---|---|
| Cause | GCC removes unused instructions before it notices that this result is unused, and nothing removes them later (PAS-dce_4). Others left over in this way only cost time |
| Proof | `docs/repro/traps.py`; BLT-sfpshft2_subvec_shfl1 |
| Concerns | SFPI 7.67.0, 7.76.0 and 7.94.0. Two of Tenstorrent's compiler tests contain it, `tensix/delay-34602-bh` and `tensix/shft2-26462-bh`. They look at the assembly text only, so they pass (`reports/H1.md`) |
| Reported by | H1; explained by S2; repeated by D1 |
| Repeated by the integrator | 2026-12-28, with another program and all three versions, each at `-O1`, `-O2`, `-O3` and `-Os`: the assembler refuses all twelve. A trial, without a record |
| Consequence | LLVM should remove the instruction. In V2 four functions have no reference result and are judged only by whether they compile |

### FND-025: Tenstorrent's linker crashes on a call to a local absolute symbol

`ld` of SFPI 7.94.0 (binutils 2.44) ends with a segmentation fault when it shortens a `call` to a symbol that is both absolute and local. With the same symbol global it links.

| | |
|---|---|
| Proof | `docs/repro/traps.py`, with four lines of assembly |
| Reported by | H1, whose test wrapper made such a symbol; repeated by D1 |
| Repeated by the integrator | yes, 2026-12-27, with `docs/repro/traps.py` |
| Consequence | V2 switches this shortening off (`.option norelax`). LLVM's own linking has not met it |

### FND-027: GCC crashes on a jump from `v_else` back to before its `v_if`

GCC stops with an internal compiler error. Such a program is not valid, so it should get an ordinary error message.

| | |
|---|---|
| Proof | `docs/repro/traps.py`, at `-Os`. MSK-067 has the cause and shows it at every level. In one of GCC's own tests the right message came at `-O2`, because the optimisers change the jumps first |
| Reported by | H1; repeated by D1; explained by S2 |
| Repeated by the integrator | yes, 2026-12-27, with `docs/repro/traps.py` |

### FND-028: Three builtins do something else in GCC than the instruction or the name says

| Builtin | GCC | The documents or the name |
|---|---|---|
| `sfplz` | Takes modes 2, 4 and 6 as those that change the lane mask. So `lz(x, LZMode::IgnoreSign)` is refused outside a `v_if`, and mode 10 is deleted if nobody uses the number | 2, 6, 8, 10, 12 and 14 change it |
| `sfpwriteconfig_i` with a value known only at run time | Writes the register whose number is the mode: asked for register 15 with mode 2, it writes register 2. One of Tenstorrent's tests expects such a text | Writes the register that is named |
| `sfpreadconfig(9)` | Deletes the call if nobody uses the number, so the next draw gives another one | Draws a random number |

| | |
|---|---|
| Proof | `docs/repro/traps.py`, from GCC's output; BLT-sfplz, BLT-sfpwriteconfig_i, BLT-sfpreadconfig |
| On the card | GCC is wrong in `sfplz` with mode 10 and in `sfpwriteconfig_i` for register 15, in HW's run of the builtins ([log](log.md)). The rest was not tried |
| Reported by | S2, and H1 for the test; repeated by D1 |
| Repeated by the integrator | the examples, 2026-12-27, with [S2's check](../evidence/s2-20261227T212542Z-simulator-2f6cf6c.json) |
| Consequence | LLVM follows the instruction documents ([ADR-012](decisions/ADR-012-gcc-faults.md)). `spec/builtins.yaml` keeps both lists of modes |

### FND-029: Integer order wraps, and float `==` compares bits

GCC compares integers by subtracting, and the difference can wrap: `0x7fffffff > -1` is false as `vInt`. `vUInt` has no unsigned compare. Float
`==` is true for equal bits only, so `-0.0 == 0.0` is false and a NaN equals itself.

| | |
|---|---|
| Proof | MSK-022, MSK-024; `checks/S2/sim/int_order.cc` and `float_order.cc` on the simulator, in [S2's check](../evidence/s2-20261227T212542Z-simulator-2f6cf6c.json) |
| Reported by | S2 |
| Repeated by the integrator | yes, 2026-12-27, with S2's check |
| Consequence | LLVM must do the same. The spec treats this as the meaning of the language and not as a fault |

### FND-030: SFPI 7.67.0, which built two of the models, behaves differently from 7.94.0

| In 7.67.0 | |
|---|---|
| `setexp`, `setsgn`, division by a power of 2 | Write the wrong register if the value is known only at run time |
| `-a * -b + c` | Becomes `-(a * b) - c` |
| A transpose | Changes L4 to L7 without the register allocator knowing |
| Float compares | Subtract, so NaN and infinity compare differently |
| `x && (y \|\| z)` | Compiles. 7.94.0 stops (FND-012) |

| | |
|---|---|
| Concerns | Inkling and the Lottolabs Qwen, which are compared with 7.67.0 ([ADR-010](decisions/ADR-010-reference-compilers.md)). A difference there can come from one of these. Whether the models contain such code was not searched |
| Proof | PAS-sfpi767, PAS-sfpi767_5, PAS-sfpi767_6, PAS-sfpi767_7; `checks/S2/sim/sfpi-7.67/` on the simulator, in [S2's check](../evidence/s2-20261227T212542Z-simulator-2f6cf6c.json) |
| Reported by | S2 |
| Repeated by the integrator | yes, 2026-12-27, with S2's check |

## tt-metal

### FND-002: tt-metal's helper objects hold no machine code

Every kernel links with `substitutes.o`, `noc.o` and `tdma_xmov.o`. As shipped they hold only GCC's internal link-time data and 0 bytes of machine code. Only GCC can link them.

| | |
|---|---|
| Proof | `docs/repro/traps.py` reads the section tables |
| Reported by | The independent review of the plan; repeated by D1 |
| Repeated by the integrator | yes, 2026-12-27, with `docs/repro/traps.py` |
| Consequence | `checks/cc/helpers.sh` builds them from source with the compiler under test |

### FND-009: Old kernels in tt-metal's cache can make an LLVM run look correct

tt-metal keeps compiled kernels and reuses them. A run "with LLVM" may use kernels that GCC built earlier.

| | |
|---|---|
| Proof | Reasoned from how the cache works. No such false result has been recorded here |
| Reported by | The plan |
| Repeated by the integrator | no |
| Consequence | Checks start with an empty cache, and `checks/lib/binaries.py` reads the compiler name from every binary |

### FND-010: tt-metal's loader changes every kernel before it runs

The loader rewrites a kernel so that it runs from any address, and expects the way GCC loads addresses. The plan expected it to refuse or break LLVM's code. **That did not come true.**

| | |
|---|---|
| Proof | The step is `ElfFile::MakeExecuteInPlace` in tt-metal, and `checks/v5/loader.cpp` calls it |
| Reported by | The plan |
| Repeated by the integrator | 2026-12-28. All 10,971 kernels built by LLVM 2327fc593 [pass this step](../evidence/v5-20261228T151100Z-none-83fec01.json). LLVM's kernels have run on the card since (V6, V4a) |
| Leaves out | `tt-lab`'s 17 programs, which do not use tt-metal's loader |

### FND-011: Tenstorrent's kernel library tests never build a reader or writer

They cover the unpack, math and pack programs only. The programs that move data to and from memory have no test there.

| | |
|---|---|
| Proof | `KERNEL_COMPONENTS` in `tests/python_tests/helpers/test_config.py` of the tt-metal that Inkling uses is `unpack`, `math`, `pack`. BRISC gets the test program's own start code |
| Reported by | The plan |
| Repeated by the integrator | 2026-12-28, by reading that file. No source under `tests/sources` uses the data movement functions |
| Consequence | V4 has a second part, `checks/v4/metal.py`, with whole tt-metal programs |

### FND-018: The cached kernels of two models can be rebuilt bit for bit

All 11,009 cached programs of Inkling 2 Mini and the Lottolabs Qwen rebuild to the same bytes with SFPI 7.67.0. Their settings were recovered
from debug information. A later failure with LLVM is therefore not caused by wrong settings.

| | |
|---|---|
| Proof | H0's run of `checks/v5/run.py`, reported in commit `333a077`. No evidence file |
| Reported by | H0 |
| Repeated by the integrator | no |

## The chip and the simulator

### FND-004: A merged multiply-add gives other bits than a multiply followed by an add

`SFPMAD` keeps the product in more than 32-bit precision and rounds once. Two instructions round twice. Six other merge rules of GCC also change
result bits: in zero signs, NaN, values too small for a normal number, or the last bit (MRG-006, MRG-007, MRG-018 to MRG-020, MRG-023).

| | |
|---|---|
| Proof | `SFPMAD.md:73`. On the simulator MRG-017 and the table at the top of `spec/merging.md`, in [S2's check](../evidence/s2-20261227T212542Z-simulator-2f6cf6c.json) |
| Not shown | The card |
| Reported by | The plan; S2 |
| Repeated by the integrator | yes, 2026-12-27, with S2's check |
| Consequence | [ADR-008](decisions/ADR-008-multiply-add.md) |

### FND-005: The simulator does not show a missing vector wait

A program without its required waits after vector instructions still gives the right result on the simulator.

| | |
|---|---|
| Proof | H0's planted fault, [recorded](../evidence/v3.nowait-20261227T221332Z-simulator-d23bf33.json): V3 passes with every such wait removed |
| On the card | Missing waits do show: some rows in FND-019 ([recorded](../evidence/hazards-20261227T215253Z-card-8f8fb9e.json)), GCC's own in FND-038 |
| Reported by | H0 |
| Repeated by the integrator | no |
| Consequence | A passing simulator run says nothing about waits. The hazard checker and the card must (REQ-013) |

### FND-006: Five Inkling kernels use an instruction the simulator leaves out

`SFPLOADMACRO` starts several vector instructions at once. The simulator does not support it, and the container switches its use off with `TT_METAL_DISABLE_SFPLOADMACRO`.

| | |
|---|---|
| Concerns | Inkling: `attn_prefill_compute`, `eltwise_sfpu`, `glue_rows`, `glue_step`, `sdpa_flash_decode`. The Lottolabs Qwen: `sdpa`, `sdpa_flash_decode` |
| Proof | `docs/repro/traps.py` finds the five by disassembling the cached kernels, and D1 the two with the same search. The simulator file contains the text "explicitly out of scope: set TT_METAL_DISABLE_SFPLOADMACRO=1" |
| On the card | Two small programs do what the documents say: [seed 1](../evidence/v3-20261227T212812Z-card-1ec7512.json), [seed 2](../evidence/v3-20261227T212814Z-card-1ec7512.json), [seed 3](../evidence/v3-20261227T215126Z-card-02f7253.json). The kernels themselves were not run |
| Reported by | The plan; repeated by D1 |
| Repeated by the integrator | yes, 2026-12-27, with `docs/repro/traps.py` |
| Consequence | These kernels can be tested only on the card |

### FND-017: The chip can save vector registers to a stack in `Dst`

Mode `MOD0_FMT_INT32_ALL` of `SFPSTORE` and `SFPLOAD` copies all 32 lanes of a register to a stack in `Dst` and back. On the card it works as the documents say:

| Case | Result |
|---|---|
| Some lanes off | All 32 are saved and restored. An ordinary store beside it writes only the lanes that are on |
| Stack step 2, three saves to one address and three restores | Last in, first out |
| `Dst` set to 16-bit data | A save takes a 32-bit row, which covers two groups of 16-bit rows at twice the row number. At row 64 it left the 16-bit row 64 alone and overwrote 128 and 136 |

| | |
|---|---|
| Proof | `SFPSTORE.md:118-146`, `SFPLOAD.md:114-147`, `Dst.md`. `checks/hw/programs/stack_*.cc` on the card, [seed 1](../evidence/v3-20261227T212812Z-card-1ec7512.json), [2](../evidence/v3-20261227T212814Z-card-1ec7512.json), [3](../evidence/v3-20261227T215126Z-card-02f7253.json). `stack_rows16`, which shows both overwritten rows, ran with seed 3 only |
| Not shown | More than three levels, other rows, other settings of the stack's base address, a stack beside real tiles. The simulator refuses these programs |
| GCC | Does not use the mode: with 9 live vectors it stops with "too few lregs to hold live values" (`docs/repro/traps.py`) |
| Reported by | D1; the card results by HW |
| Repeated by the integrator | the GCC refusal and the documents, 2026-12-27. The card results: no |
| Consequence | Vector registers still never spill, because `Dst` belongs to the kernel, see [ADR-007](decisions/ADR-007-no-spilling.md) |

### FND-019: Some kernels lack a wait that the instruction documents ask for

S1's checker read the cached GCC-built kernels of Inkling and Qwen. All these places are in hand-written sequences. **We have seen no wrong result from the kernels themselves.** S1 found no missing wait between two instructions that GCC itself chose.

| Row | What the program does | Where | What the documents say |
|---|---|---|---|
| HAZ-083 | `RDCFG` writes a register, and the next instruction reads it | `llk_unpack_AB_matmul.h:79-80` and three more places in it | `RDCFG.md:58`: old or new value |
| HAZ-084 | `SETDMAREG` writes a register, `WRCFG` reads it, and nothing waits for the scalar unit between them | `cunpack_common.h:984-985`, `:1006-1007`; `llk_pack_common.h:246-261`, where the wait is for the packer only | `ScalarUnit.md:11`, `SETDMAREG.md:55`: wait for C0 |
| HAZ-021 | `SFPLOADMACRO` is the next vector instruction after a change of its settings | `ckernel_sfpu_recip.h:346`, `:352` | `SFPLOADMACRO.md:412`: `SFPNOP` between |
| HAZ-070 | Both banks of `SrcB` are cleared, and the other unpacker may be running | `llk_unpack_AB_custom_mm.h:257`, `:37` | `UNPACR_NOP.md:246-257`: wait before and after |
| HAZ-030 | 600 `SFPNOP` follow the seeding of the random generator | `ckernel.h:804-815` | `VectorUnit.md:310`: 800 cycles |

On the card, with small programs and one thread at work, 40,000 tries for each case, 400 for HAZ-030:

| Row | Without the wait | What that says about the kernels above |
|---|---|---|
| HAZ-021 | **Wrong every time.** The macro uses the old setting | In `ckernel_sfpu_recip.h` six instructions are recorded between the two without being run, so more time passes. That sequence was not tried |
| HAZ-030 | **Wrong every time up to 700 cycles.** Not seen from 750 on | The kernel library's own loop takes 1,821 to 1,825 cycles as built here, longer than the documents ask |
| HAZ-083 | Not seen, also with other work running | Not shown to fail, and not shown to be safe. The documents say "old or new" |
| HAZ-084 | After `MULDMAREG` with 0 or 1 `NOP` between: **the old value every time.** With 2 or 3: not seen. After `SETDMAREG`: not seen | The kernels use `SETDMAREG`. The row is real for slower instructions |
| HAZ-085 | `MULDMAREG` while another multiplication runs: **the scalar unit's value every time.** With a `NOP`, or idle units: not seen. After `SETDMAREG`: not seen | The kernels use `SETDMAREG` (FND-022) |

| | |
|---|---|
| Proof | The places: `reports/S1.md`. D1 read one for each row in Inkling's sources and in the documents. The card: `checks/hw/hazards/`, [first run](../evidence/hazards-20261227T215249Z-card-8f8fb9e.json), [second](../evidence/hazards-20261227T215253Z-card-8f8fb9e.json). With the wait no case went wrong |
| A failed run | [Two earlier ones](../evidence/hazards-20261227T215138Z-card-02f7253.json) had a wrong expected value for the `Misc` half of HAZ-021. HW corrected it from `Dst.md` |
| Other rows | [`reports/hw/baseline.md`](../reports/hw/baseline.md) has all. HAZ-070 is FND-036 |
| Reported by | The plan, as an expectation; the places by S1; the card results by HW |
| Repeated by the integrator | no |
| Consequence | LLVM inserts every wait in the table, also where no failure was seen. A wait missing in a GCC-built kernel is no reason to drop a row |

### FND-020: Some vector programs give other results than their source says, or crash GCC

| Form | GCC 7.94.0 | Entry |
|---|---|---|
| `v_and (x \|\| y)` after an earlier compare | Silent: turns lanes back on that were off | MSK-034 |
| A stored value, after the `Dst` counter moved | Silent: is reused | PAS-schedule_3 |
| Automatic replay | Silent: overwrites the program's own replay slots | PAS-replay_7 |
| A call inside a condition | Silent: loses registers and the mask | MSK-062 |
| `x && (y \|\| z)`, and three other common forms | Internal error | MSK-063 to MSK-066 |
| Some legal programs with a C++ `if` inside a condition | Refused | MSK-068 |

| | |
|---|---|
| All cases | `reports/S2.md` lists 22 for both versions (7.67.0: FND-030). 13 and 14 are normal behaviour, which LLVM follows (FND-004, FND-029). MSK-068 was met by chance, so the list cannot be taken as complete |
| Proof | `checks/S2/sim/`, `docs/repro/gcc-faults/`, and [S2's check](../evidence/s2-20261227T212542Z-simulator-2f6cf6c.json), made before cases 20 to 22 were added. `docs/repro/traps.py` shows MSK-066 |
| On the card | Eight cases: MSK-034, MSK-062, PAS-schedule_3, PAS-replay_7, PAS-sfpi767, PAS-sfpi767_5 to PAS-sfpi767_7. All 18 results equal the simulator's, ten of them wrong as they should be: [1](../evidence/gcc_faults-20261227T212748Z-card-1ec7512.json), [2](../evidence/gcc_faults-20261227T212756Z-card-1ec7512.json), [3](../evidence/gcc_faults-20261227T212803Z-card-1ec7512.json). The others were not tried there |
| Reported by | S2; the card results by HW |
| Repeated by the integrator | yes, 2026-12-27, on the simulator: MSK-034 and MSK-063 with independent programs, the others up to case 19 with S2's check. The card results: no |
| Consequence | LLVM does not copy them, see [ADR-012](decisions/ADR-012-gcc-faults.md) |

### FND-021: A shared test driver can hide wrong results on both sides

V3 runs many programs in one start. A program that leaves an address mode or the `Dst` counter changed makes later programs in the group
read and write the wrong places, with both compilers alike, so they still agree.

| | |
|---|---|
| Proof | `reports/H1.md`: the first lane result, 395 of 395 functions, was such a false pass |
| Reported by | H1 |
| Repeated by the integrator | the planted differences are found, 2026-12-27; the false pass itself was not repeated |
| Repaired | V3's driver sets this state before each program (`checks/H0/spoil/`). Every V2 run plants 96 differences and fails if V3 misses one ([all 96 found](../evidence/v2-20261227T213306Z-simulator-898d3f4.json)) |
| Consequence | Agreement between compilers alone proves little. Hand-written programs also need an expected result |

### FND-022: The instruction documents disagree with themselves in two places

| Question | One page | Another page | What the spec does |
|---|---|---|---|
| `SETDMAREG`, then `RDCFG` into the same register (HAZ-085) | `ScalarUnit.md:11`: a wait after every scalar instruction | `RDCFG.md:59` lists six instructions, and `SETDMAREG` is not among them | Keeps the stricter reading |
| Waiting for the mover | `XMOV.md:38`: condition C12, with no chip named | `STALLWAIT.md`: C12 is the mover on Wormhole (`:209`), the configuration unit on Blackhole (`:244`). The mover is C9 there (`:241`), which `:246` calls unsupported | Follows `STALLWAIT.md`, so it knows no supported wait |

| | |
|---|---|
| Concerns | The cached kernels have the first pair without a wait |
| Proof | The lines named. D1 read them all again |
| On the card | `SETDMAREG`: no wrong value without the wait in eight cases of 40,000 tries each. "Not seen" does not settle it. `MULDMAREG`, which both pages include: wrong every time while another multiplication ran ([recorded](../evidence/hazards-20261227T215253Z-card-8f8fb9e.json)) |
| Reported by | S1 |
| Repeated by the integrator | 2026-12-28, by reading the lines named. They say what is written here |

## Our own checks, Mojo, and faults found by random programs

### FND-026: V1 fails for some random seeds

`checks/v1/run.py --seed 3` ends with "SFPADD: no word found that Tenstorrent's disassembler reads", and `--seed 4` with the same for `SFPMUL`.
Some fields of these instructions allow one value only, and random words do not always hit it. A false alarm, not a false pass.

| | |
|---|---|
| Proof | Both seeds, run by D1 on commit `0950b44`. Seed 1 passes |
| Reported by | S1; repeated by D1 |
| Repeated by the integrator | the repair, 2026-12-27: seeds 3, 4 and a random one pass |
| Repaired | In `ad12884`. A V1 failure now means a real difference |

### FND-031: Comparing lanes does not show a write to the wrong configuration register

Most configuration registers have no effect on the lanes a test program stores. A compiler that writes the wrong one would pass.

| | |
|---|---|
| Proof | H1's planted fault "another configuration register is written", in `checks/v2/test.py` |
| Reported by | H1 |
| Repeated by the integrator | no |
| Consequence | V2 also counts `SFPCONFIG` for each register. What is written is compared for L11 to L14 only |

### FND-032: Mojo calculates constant floats on the host

Mojo works out constant expressions before LLVM starts, with the host's rounding. The chip rounds some operations differently, so the same
expression can have other bits when its inputs are constants.

| | |
|---|---|
| Proof | `mojo/test/const.mojo`, checked by `mojo/check.sh patched`: the probe finds no multiply and no add |
| Reported by | J1 |
| Repeated by the integrator | 2026-12-27, on a build from clean |
| Consequence | J2 must not compare constant expressions with results of the chip. No LLVM pass can change this |

### FND-033: Mojo permits merging for every float operation

Every float add, subtract and multiply from Mojo carries LLVM's `contract` flag, unless `-fp-mode contract=off` is given.

| | |
|---|---|
| Proof | `mojo/check.sh patched` |
| Reported by | J1 |
| Repeated by the integrator | the default, 2026-12-27, with another program: the probe reports `contract=2` |
| Consequence | [ADR-014](decisions/ADR-014-merge-permission.md) |

### FND-034: Two more silent wrong results in GCC, found by random programs

| Program | What happens | Entry |
|---|---|---|
| `v_and` in a loop inside `v_if`, followed by a plain assignment | Lanes that are off lose their value | MSK-048 |
| A variable without a value, first assigned two conditions deep and then in the outer `v_else` | The first value is lost | MSK-041 |

Both are legal programs, and a variant with the same meaning compiles rightly.

| | |
|---|---|
| Concerns | One `v_and` in a loop in tt-metal's Blackhole kernels, in `_sfpu_exp_`. It gives right results in the program tried, `docs/repro/gcc-faults/exp-loop/`. The second fault was not searched, it has no simple text pattern |
| Proof | `checks/v3/gen/found.py`, cases `loop_v_and` and `first_set_nested`: wrong on the simulator |
| Reported by | T1 |
| Repeated by the integrator | 2026-12-27, both |
| Consequence | LLVM must give the right result (ADR-012). The programs in `checks/S2/sim/meaning/` test it |

### FND-035: GCC writes a constant mantissa in the wrong place

`setman(v, 1)` becomes an `SFPSETMAN` with 1 in its immediate. The chip shifts that immediate left by 11, so the mantissa becomes 0x800 and
not 1. With the mantissa in a register the result is right.

| | |
|---|---|
| Concerns | Nobody HW could find. ttnn's kernels and `recursive_tbd` call `setman` with the constant 0 only, which is right either way. No compiled file it searched contains an `SFPSETMAN` |
| Proof | `checks/v3/gen/found.py`, case `setman_constant`. The simulator lacks this immediate |
| On the card | `3f800800` where the program means `3f800001`. The instruction does what its document says for the immediates 1, 2, 0x800 and 0xfff, in all 32 lanes. Record `generated-20261227T221532Z-card-20a80b8` |
| Reported by | T1 (the instruction), HW (the card) |
| Repeated by the integrator | the instruction only, 2026-12-27 |
| Consequence | LLVM uses the immediate only for a mantissa K whose low 11 bits are zero, as K >> 11. Every other constant goes through a register |

### FND-036: A Qwen kernel of Tenstorrent can give wrong results with 16 rows

`batched_experts_kernel`, in the vLLM build of Qwen (Lottolabs), lacks the two `STALLWAIT`s that HAZ-070 demands around its clear of `SrcB`. This is hand-written code, not a fault of GCC.

On the card, with the image's own kernel, its real sizes and random weights:

| Last clear of `SrcA` on that core | 16 rows | 1, 2, 4 or 8 rows | With the waits |
|---|---|---|---|
| Wrote ones | 300 of 300 calls wrong | none | none |
| Wrote minus infinity | 100 of 100 wrong | none | none |
| Wrote 0 | none | none | none |

| | |
|---|---|
| Concerns | No profile shipped with the model, by its settings: they allow 1 or 4 users, and 16 rows need more than 8. The fast Qwen (`tt-lab`) does not contain this kernel |
| How the state arises | Maximum reductions and top-k in the kernel library clear with minus infinity, so ordinary programs can leave it behind (HW, by reading). The document calls only the values 2 and 3 unsafe |
| How it ends | Not by `tt-smi -r`: 0 of 32 cores wrong before stays 0, 32 stays 32 (HW's session s29, commit `66c33de`). One clear of `SrcA` with zeros on each core cures it |
| Not shown | The state after power-on. The document calls a core unsafe that had no clear since the reset. For `tt-smi -r` that is not so |
| Proof | Records `haz_070-20261227T225332Z-card-7bde7e6`, `haz_070_state-20261227T225618Z-card-dbb6d56` and `haz_070-20261228T001317Z-card-bada325` |
| Reported by | S1 (the missing wait), HW (the wrong results) |
| Repeated by the integrator | no. The logs were read and match the records |
| Consequence | HAZ-070 is real. A test that sets the unsafe state must set it back, because it outlives the program and the device's closing |

### FND-037: A baseline from the simulator must not excuse failures on the card

V4a first excused on the card every test that fails with GCC on the simulator. GCC passes most of those on the card, so a broken LLVM would have passed too.

| | |
|---|---|
| Proof | `checks/v4/test_judge.py`: of 1,972 made-up failures the old rule excused 285, the new one none |
| Reported by | H0 |
| Repeated by the integrator | 2026-12-28, the rule as it is now: `checks/v4/test_judge.py`, 31 cases, 0 wrong. The count for the old rule was not made again |
| Repaired | In `ce3e8ac`. 15,240 of the 144,965 tests can be judged on the card only, so the card needs its own GCC baseline |

### FND-038: GCC leaves out a wait, and simple code gives wrong results on the card

`r = a * b; r = copysgn(c, r);` compiles to a multiplication directly followed by `SFPSETSGN` on the same register. The chip does not hold that instruction back, so it works on the old value.

| | |
|---|---|
| Forms | Sign (`SFPSETSGN`, HAZ-009), exponent (`SFPSETEXP`, HAZ-007) and mantissa (`SFPSETMAN`, HAZ-008) after every multiplication or addition. GCC's list of instructions that need a wait lacks these three (PAS-rtl_schedule) |
| More gaps, by S1's checker only | HAZ-003, 006, 014, 015, and every pair with a hand-written instruction, at the edge of a hand-written `REPLAY` or across a call (PAS-rtl_schedule_3 and _4) |
| Concerns | Nobody found: not one of 5,664 programs (both Qwen builds, Inkling, `recursive_tbd`), nor of about 18,000 from 139 of the 140 files of the kernel library tests, has such a pair chosen by the compiler |
| A hand-written pair | `_softmax_k_` (`ckernel_sfpu_softmax_k.h:139`, HAZ-010) lacks its wait. On the card it gives the same 320 words as with it |
| Proof | `checks/hw/late/` on the card: 134 and 132 of 448 result words wrong without the wait, none with it. A model that writes the result one instruction late predicts every word. On the simulator all are right |
| Records | `gcc_late-20261227T223507Z-card-8e053e1`, `gcc_late-20261227T223510Z-card-8e053e1` |
| Older releases | 7.67.0 and 7.76.0 give the same wrong results on the card |
| Reported by | HW, from random programs on the card |
| Repeated by the integrator | the missing wait, 2026-12-27, with other functions: `docs/repro/gcc-faults/late-wait/`. The wrong results were not repeated; the records and their program were read |
| Consequence | The simulator can pass code that is wrong on the card. LLVM covers all these rows (ADR-015), and its vector code counts as right only after S1's checker and the card |

### FND-039: Two merge rules in a row can turn +0 into -0

`-1.0f * (x + x)` with a tiny x means +0, and GCC gives -0. It first turns the product into a sign change (MRG-007) and then puts the sign into the sum (MRG-020). Both rules are documented, so LLVM follows them.

| | |
|---|---|
| Concerns | T1's generator, which did not know the two together and reported 1 of 10,000 programs as wrong |
| Proof | `checks/v3/gen/run.py --name cond_l3_d6_222c56a719dc --conditions 6`, seed 257524192 |
| Reported by | The integrator, 2026-12-27 |
| Repeated by the integrator | the program and GCC's instructions for it, 2026-12-27 |
| Consequence | MRG-006, 007, 017, 018 and 106 now state zeros and order, and the generator recognises such chains |
| Open when this was written | `cond_l6_d6_42ada4ba0c28` of the same seed, which the generator could not explain. With merging switched off GCC is right there too |

### FND-040: One test of LLVM itself fails with our default triple, with and without the port

`llvm/test/DebugInfo/Generic/debug-label-opt.ll` names no target, so it runs for `riscv32-unknown-unknown-elf` in our builds. Without
hardware multiply its last block ends in a tail call of `__mulsi3`, and the debug label after the product is lost.

| | |
|---|---|
| Passes | With `-mattr=+m`, and on `riscv64` |
| Proof | `llc -debug-only=isel` on the test, with LLVM `db8838093` without the port and with K1 merged: the same results in all four variants tried |
| Reported by | The integrator, 2026-12-27 |
| Repeated by the integrator | alone, 20 of 20 times with K1 merged, and once in each of the four variants with both builds, 2026-12-27 |
| Consequence | Two failures of LLVM's own suites are known and not ours: this one and `clang/test/CIR/Driver/analysis-warnings.c`, which needs the X86 target. Any other counts. No test is changed or skipped |

### FND-041: GCC reuses a value stored as F32, although the store changes denormals

A store as `F32` turns a denormal into a zero with the same sign (`SFPSTORE.md`, note on `MOD0_FMT_FP32`). GCC takes such a store for an exact copy
and uses the register instead of loading the value again. The program then goes on with the denormal. No message.

| | |
|---|---|
| Needs | An `F32` store and a load of the same place with at most two instructions between, and a denormal value |
| Concerns | Not surveyed |
| Cause | `rvtt_schedule` (PAS-schedule). Right with `-fdisable-tree-rvtt_schedule` |
| Proof | `docs/repro/gcc-faults/denormal-reuse/`, all four pairs of `F32` and `U32`, 12 of 32 lanes hold a denormal. After an `F32` store those 12 are wrong, for both kinds of load. After a `U32` store all are right |
| On the card | `checks/hw/denormal.py`: 24 of 256 words wrong and none with the pass off ([seed 1](../evidence/denormal_store-20261228T011634Z-card-5750e37.json), [2](../evidence/denormal_store-20261228T011637Z-card-5750e37.json), [3](../evidence/denormal_store-20261228T011640Z-card-5750e37.json)) |
| Reported by | The integrator, 2026-12-27, from T1's random programs, seed 608427948, `arith_l8_d6_04edf44abfb7` |
| Repeated by the integrator | with programs written by hand, 2026-12-27, on the simulator |
| Consequence | LLVM may reuse a value only after a store with mode 4 (ADR-012, C2). T1's generator makes the pattern in its fault mode only |

### FND-042: GCC reads a programmable constant too late, after the program has changed it

GCC treats L11 to L14 as constants that never change. No message.

| Program | What happens | Proof |
|---|---|---|
| `vFloat old = vConstFloatPrgm0;`, then a write to `vConstFloatPrgm0` | `old` has the new value | `docs/repro/gcc-faults/constant-read-late/`: GCC wrong in all 32 lanes at `-O1`, `-O2`, `-O3` and `-Os` |
| A loop that reads `vConstIntPrgm0` at the start of an iteration and changes it at the end, unrolled | GCC copies L12 once and uses the old copy after the next change | `docs/repro/gcc-faults/constant-unrolled/`: GCC wrong in 156 lanes |

| | |
|---|---|
| Proof | The two programs, on the simulator |
| Concerns | Not surveyed |
| LLVM | Right in both. It keeps the order of the program (`exchange` in `constant-register-uses.ll`) |
| On the card | [32 of 32 lanes](../evidence/constant_late-20261228T012233Z-card-749106c.json) hold the value after the change, first form |
| Reported by | The integrator, 2026-12-27, from a program that HW wrote; the second form B3 |
| Repeated by the integrator | yes, on the simulator, both forms |
| Consequence | A program of this kind differs from GCC without a fault of LLVM |

### FND-043: A vector instruction in another thread shifts the schedule of SFPLOADMACRO

The three Tensix threads share one vector unit. Delays that wait for elapsed instructions count down each time *a thread* issues an instruction to it (`SFPLOADMACRO.md:157`).

LLVM ended unpack and pack programs with an `SFPNOP`. That moved the schedule of the math thread on by one, and `ttnn.where` stored `cond ? cond : x` in one vector of 32 lanes for almost every tile.

| Unpack program, `where` on the card, 20 runs each | Right |
|---|---|
| GCC's | 20 |
| GCC's, with one `TTI_SFPNOP` at its end | 1 |
| LLVM's (85e6ca596), which ends with one `SFPNOP` | 0 |
| LLVM's, that `SFPNOP` replaced by a RISC-V `nop` | 20 |

| | |
|---|---|
| Concerned | Each LLVM program outside the math thread with an `SFPNOP`: in V5 (`tensix` 4555aff7b) 1,695 of 1,888 unpack and 1,705 of 1,888 pack programs, of GCC's none |
| Proof | `checks/hw/hazards/foreign.py` on the card (`hazards_foreign-20261228T023307Z`) |
| Why the simulator and the checker were silent | V4b builds with `TT_METAL_DISABLE_SFPLOADMACRO=1`, and the library then takes another path. The checker looks at one thread at a time, and there was one wait too many, not one missing |
| Repaired in LLVM | f6f9c4b59: an `SFPNOP` stands only next to an instruction that the compiler chose (`hazards/foreign-schedule.ll`). On the card `where` is right in [20 of 20 runs](../evidence/hazards_foreign-20261228T035147Z-card-36a35c8.json) with bb30de700 |
| Commits concerned | All without f6f9c4b59 |
| How it came in | First version |
| Still possible | The same shift inside the math thread, by an `SFPNOP` between a macro and what it schedules. The gate lists those programs without refusing them. `ternary` and `softmax` have more `SFPNOP` than GCC's in trisc1, and gave right results |
| Reported by | HW, 2026-12-27, from the card |
| Repeated by the integrator | not on the card. The count of programs is the integrator's |
| Consequence | A wait may be a vector instruction only in the thread that owns the vector unit. The gate refuses every other program with a vector instruction that GCC's lacks |

### FND-044: tt-metal does not load kernels with LLVM's jump tables, and V5 does not notice

LLVM wrote a jump table as absolute addresses (`R_RISCV_32` in `.rela.data`), GCC as differences (`R_RISCV_ADD32` and `SUB32`). tt-metal moves a kernel to another address and refuses the first form:
"unexpected dynamic relocations" (`tt_memory.cpp:88`).

| | |
|---|---|
| Concerned | 6 of 10,971 programs: `cq_prefetch`, `cq_dispatch` and `cq_dispatch_subordinate` in both model sets. GCC's all pass |
| Proof | V6 with every `brisc` kernel from 85e6ca596 stopped at `cq_prefetch` before anything ran (`v6-20261228T022919Z`) |
| Why V5 did not see it | `checks/v5/loader.cpp` stopped before the step in which the real loader packs the segments. It packs too now, with the library's own code |
| Repaired in LLVM | 4a2d37c9c: jump tables hold distances from their function, as GCC's do (`scalar/moved-code.ll`). With aeeb4e9eb the loader accepts all 10,971 (`v5-20261228T033459Z`), and [`recursive_tbd` ran with the three on the card](../evidence/v6-20261228T041913Z-card-a4864ac.json) and equals GCC, a trial |
| Reported by | HW, 2026-12-27, from the card |
| Repeated by the integrator | yes, with the complete loader step over all of V5, 2026-12-27 |
| Consequence | It stopped loudly and gave no wrong result |

### FND-045: `a * -1.0f` gives +0 from LLVM and -0 from GCC

Repaired. LLVM multiplied by -1 (`SFPMULI`). GCC changes the sign instead (`SFPMOV` with mode 1, MRG-007). For `a` = +0 the results differed in the sign of the zero. `-a` was right in both.

| | |
|---|---|
| Which one is right | Ordinary floating-point rules say -0. The chip's own multiply gives +0 for both zeros (table of MRG-007 in [`spec/merging.md`](../spec/merging.md)). So LLVM lacked a merge rule, and did not miscalculate. FND-039 is the same rule from GCC's side |
| Concerned | A program that multiplies by -1 and then looks at the sign of a zero, for example with a bit operation or by dividing. Not surveyed |
| Proof | V3 with c7fa02af7 and 66bcd8b21: 19 of 20 programs agree, and `const_float` differs in 4, 8 and 2 lanes for seeds 1, 2 and 3. It fails with 1bc2c722b, 85e6ca596 and fe381a876 too. Trials, without a record |
| Repaired in LLVM | C1's merge rules, 9c440f636. With 2327fc593 [21 of 21 agree](../evidence/v3-20261228T151137Z-simulator-83fec01-3.json), `const_float` among them |
| Reported by | D1, 2026-12-28 |
| Repeated by the integrator | no |

### FND-046: The stand-in for Tenstorrent's compiler gives a lone file to GCC without a message

Repaired. `checks/cc/riscv-tt-elf-g++` recognises a kernel by the options and paths that tt-metal uses. Any other file counted as `@firmware`, which the rules send to GCC. Whoever compiled a file of his own with it, to look at clang's instructions, saw GCC's.

| | |
|---|---|
| Concerned | People, not the checks. Those read the compiler's name from each finished program (`checks/lib/binaries.py`) |
| Proof | `docs/examples/vector/negate.cpp`, compiled by the script in a folder made with the rule `test`: the object names `GCC: (tenstorrent/sfpi:7.94.0[1099])` |
| Repaired | 57ba05b, 2026-12-28: an unknown file is an error that names it. `checks/cc/test_choice.sh` tries it. **A folder that was made before then still has the old script** |
| Reported by | D1, 2026-12-28 |
| Repeated by the integrator | 2026-12-28, the repair only: `checks/cc/test_choice.sh` passes with 15 command lines |

### FND-047: A table lookup could read its operand after the register had changed

SFPI's lookups take some operands in fixed registers. LLVM leaves out the move to such a register if the variable can live there itself.

It did not see a value that is calculated in that register behind the move and dies before the lookup, and the lookup read that value. No message.

| | |
|---|---|
| Instructions | `SFPLUT`, `SFPLUTFP32` and `SFPCONFIG` |
| Concerned | Every `tensix` from 4a33e0091 until bb30de700, so c7fa02af7, f6f9c4b59 and 66bcd8b21 too. **Do not use them on the card.** Nothing there did |
| Proof | `checks/v3/gen/run.py --seed 5154 --name cond_l2_d6_216fb4d9c083 --conditions 6`: wrong with c7fa02af7, right with bb30de700. Trials on the simulator. [All 6,000 programs of that seed](../evidence/v3.random-20261228T031521Z-simulator-eb4e941.json) with bb30de700: this one is not among the failures |
| Why the checks before the merge were silent | 4,500 random programs did not have the shape, and V5 runs nothing. T1 makes the shape frequent now |
| Repaired in LLVM | 829d18e09: every write between the move and the instruction counts, of any member of a register group (`vector/fixed-operand-reused.ll`) |
| How it came in | A change of B3's, 4a33e0091. Found after the merge |
| Reported by | B4, 2026-12-27, from 1 of 6,000 random programs |
| Repeated by the integrator | yes. 85e6ca596 and fe381a876 are right, c7fa02af7 is wrong. D1 repeated the last one, and the repair |

### FND-048: GCC overwrites a value after `x = x` in a C++ loop, and in a similar form its builds of one file differ

A variable is assigned to itself before and in a C++ loop, and a constant is stored in between. GCC 7.94.0 loads the constant into the register that still holds the variable, and stores the constant for it. No message.

| | |
|---|---|
| Concerns | Not surveyed for kernels |
| Cause | It needs both tree passes `rvtt_combine` and `rvtt_live`, and is right with either of them off. `-O1` is wrong like `-O2` |
| Proof | `checks/v3/gen/found.py`, case `loop_self_copy`: GCC wrong on the simulator, LLVM right. 30 of 30 builds are the same |
| Not shown | The card |
| Builds that differ | With `vFloat(-1.0f)` for `-vFloat(1.0f)`: an internal error in `insert_value_copy_on_edge` in 39 of 60 builds, a right object in 21. `ir_l2_d6_a8704b328d47`: the error in 50 of 60, a wrong object in 10 |
| How rare | None of 2,000 random programs, built 10 times each, had two outcomes, with GCC or LLVM (`checks/v3/gen/test_repeat.py`). T1 suspects address randomisation; not shown |
| Reported by | T1 and B3, 2026-12-27, from a random program |
| Repeated by the integrator | yes, 2026-12-28, on the simulator with LLVM 7a7ab88a8: the case in `found.py` is wrong with GCC and right with LLVM |
| Consequence | `checks/v3/gen/run.py` lets GCC build a program again if GCC's result looks wrong. More than one answer is "reference not repeatable" and no pass |

### FND-049: GCC does not see that an instruction which the program pushes itself changes the lanes, and LLVM moved code across one

A program can push an instruction past the compiler: with a store to `__instrn_buffer` (tt-metal's `TT_` macros), `ttinsn`, `.ttinsn` in assembly, or from the replay buffer. If it is an `SFPSETCC`, an
assignment behind it must keep the old value in the lanes that are off.

```cpp
vInt x = dst_reg[0]; vInt r = x + 1;
__instrn_buffer[0] = 0x7b000f06;     // SFPSETCC L15, 0, 6: only lane 0 stays on
r = x + 2;
__instrn_buffer[0] = 0x8a00300a;     // SFPENCC 3, 10: all lanes on
dst_reg[32] = r;                     // lane 0: x + 2, the others: x + 1
```

| | |
|---|---|
| GCC 7.94.0 | Drops `x + 1`, in every way to write the instruction. 31 lanes are wrong, without a message. Of 3,004 random programs of this kind it gets 489 wrong |
| Where GCC is right | It can be luck: the old value is still there if the new one gets its register. Of 32 variants that differ only in the order and number of their variables GCC gets 16 wrong, LLVM none (`checks/B4/luck.py`) |
| LLVM, repaired | Up to 9c8af26f7 it dropped the old value too, for a store only. Up to c340bbc06 it moved vector code across the store in programs that need more than 8 registers, 61 of 200 wrong. **`clang-tensix-aeeb4e9eb` has this** |
| Commits concerned | All without c340bbc06 |
| How it came in | First version |
| Concerns | No program of V5 (10,988). That says nothing about kernels that nobody has collected |
| Proof | `checks/B4/pushed.py`, which works out the meaning of each program itself: 0 of 3,004 wrong with LLVM ba682ab42, on the simulator |
| Not shown | The card |
| Reported by | B4, 2026-12-27 |
| Repeated by the integrator | yes, 2026-12-28, on the simulator with LLVM 5accf82fc and a new seed: 0 of 2,004 programs wrong with LLVM, 353 with GCC |
| Consequence | A kernel that is right only because GCC drops the old value gets another result from LLVM, the one that its source says. The repair costs registers: LLVM refuses more programs that need many ([ISS-003](testing.md#known-issues)) |

### FND-050: GCC gives a use of a constant before a C++ `if` the constant from inside the `if`

    vFloat x = -1.0f; dst_reg[35] = x; if (n) x = 0.0f; dst_reg[34] = x;     // stores 0.0 in dst_reg[35], also if the if does not run

No message, and every build is the same, at `-O1`, `-O2` and `-Os`.

| | |
|---|---|
| When | Both values are among 0.0, 1.0 and -1.0, and the variable is used before and after the `if` or a C++ loop. Right with any other constant, a load, `v_if`, or no use after it |
| Cause | `rvtt_live` leaves one register with two definitions, and `rvtt_unspec_prop` puts the wrong constant in its place. Right with either pass off |
| Releases | 7.94.0. 7.67.0 and 7.76.0, which the models use, make the same wrong store |
| Concerns | None of the math programs that we have: 690 of Inkling, 1,195 of Qwen, 1 of `recursive_tbd`, by GCC's dumps, a search without a record. tt-lab has no vector code from GCC |
| Not searched | The unpack and pack programs, tt-metal's other kernels, other models, other arguments of the same kernels |
| Proof | `checks/v3/gen/found.py`, case `constant_from_if`, on the simulator: GCC wrong, LLVM right |
| Not shown | The card |
| Reported by | T1, 2026-12-27, from `ir_l7_d6_7203b6fac13d` (seed 771603) |
| Repeated by the integrator | yes, 2026-12-28, on the simulator with LLVM 7a7ab88a8: the case in `found.py` is wrong with GCC and right with LLVM |
| Consequence | A difference from GCC in this form is GCC's fault (MSK-071) |

### FND-051: Neither a Tensix NOP nor a matrix instruction waits behind a vector writer that is held back

A NOP between a late vector write and a reader that the hardware does not see (HAZ-001 to HAZ-017) is enough only if the writer starts at once.

If the hardware holds the writer back, the NOP does not
fill the gap, and the reader takes the old value. An `SFPNOP` works in both cases.

Pairs with a wrong lane on the card, 2,000 tries for each pair in 32 lanes. Where a pair was wrong, 83 to 85 % of its lanes were:

| Writer | Nothing between | NOP | `INCRWC` or `SETRWC`, all 0 | SFPNOP | `STALLWAIT` for the idle vector unit |
|---|---|---|---|---|---|
| Starts at once | 30 of 30 | 0 of 30 | 0 of 30 | 0 of 30 | 0 of 30 |
| Held by an `SFPMUL` of a register that it reads | 30 of 30 | 30 of 30 | 30 of 30 | 0 of 30 | 0 of 30 |
| Held by an `SFPSWAP` of other registers | 30 of 30 | 30 of 30 | not run | 0 of 30 | not run |

| | |
|---|---|
| Why, a guess that fits | NOP goes to no execution unit, `SFPNOP` goes to the vector unit and queues behind the writer. The cycles fit that: a dependent `SFPMAD` behind an `SFPMUL` loses one, and a NOP and an `SFPMOV` behind it win it back |
| Proof | `checks/hw/hazards/nop.py --card`, [2026-12-28 03:53](../evidence/hazards_nop-20261228T035354Z-card-605536d.json), on two builds, pushed and replayed. With `--only waits` [04:28](../evidence/hazards_nop-20261228T042839Z-card-aa68850.json) |
| Other threads that send `SFPLOADI` | 0 of 29 plain pairs wrong with NOP. This is weak: nothing shows that their instructions fell inside a pair. "Not seen", and not "safe" |
| Open | With a held writer and other threads at work 11 of 29 pairs show almost exactly half the rate, with nothing between and with NOP alike. The reason is not known |
| Not measured | `SETC16` and instructions of other units |
| After a new random seed (HAZ-030) | With the vector unit idle NOP and `SFPNOP` do the same. Lanes of 32 without the seed at least once in 200 tries: 28 after 320 instructions, 10 after 608, 2 after 736, none after 768, 800 and 832 |
| Concerns | Code that waits with `TTI_NOP` for a vector result, and plain SFPI code with `dst_reg++` (FND-053). In V5's vector programs there is no such pair from LLVM, and one in GCC's, by hand, in tt-lab's `trisc1_pf` (B6) |
| Reported by | HW, 2026-12-28, for a question of B6 |
| Repeated by the integrator | no |
| Consequence | LLVM's pass keeps `SFPNOP` everywhere, and since e270b0934 it does not count other instructions as the wait ([its page](compiler/hazards.md)) |
| Commits of LLVM concerned | All without e270b0934. Until 6c91832b8 an instruction that nobody can read still counted as the wait. No program of V5 changed with either |
| How it came in | First version. The checker had the same mistake |

### FND-052: clang dropped the store of a byte when the structure was read as words

Repaired. tt-metal's `DEVICE_PRINT` of a tile stores the size in a byte of a record (`argument.pad = 64`, `device_print.h`) and then reads the record as `uint32_t`. The C++ standard does not define that.

GCC keeps the store. clang took the two for different objects and dropped the store, or moved a load in front of it. No message.

| | |
|---|---|
| What one saw | The host printed the tile wrongly or stopped with an error. So a program that ran right without prints could print wrong tiles |
| Repaired in LLVM | c6dec6087: the driver passes `-no-struct-path-tbaa` for `tt-bh` and `tt-bh-tensix` (`tensix-char-member.c`, `checks/B2/char_member.py`). It holds with link-time optimisation too |
| Commits concerned | All without c6dec6087 |
| How it came in | A rule of clang's that GCC does not have |
| **Two gaps** | `clang -cc1` called directly, and a processor chosen by `-march` without `-mcpu`. `checks/cc` passes `-fno-struct-path-tbaa` with every compile. Others have to do the same ([user guide](user-guide.md#2-a-toolchain-folder)) |
| Proof | `checks/v3/run.py checks/B2/char_member --expect checks/B2/char_member/expect.py`, on the simulator: 0 of 2 programs right with aeeb4e9eb, 2 of 2 with c6dec6087. V4a's `test_dprint_tile`: 9 of 9 fail with ecde96eb6. Trials, without a record |
| Reported by | B2, 2026-12-27, from V4a |
| Repeated by the integrator | yes, 2026-12-28: both programs right with fbd74d310 on the simulator, `checks/B2/char_member.py` passes |

Every LLVM compiler of this project before c6dec6087 is concerned. What was built with and without the repair:

| Programs | Differ | How |
|---|---|---|
| V5, 10,971 | 5, builds of `core_reader`, `reader_unary_pad_dims_split_rows_multicore` and `reader_unary_stick_layout_sharded_blocks_interleaved_start_id`, all on ncrisc | No store was missing. The first two read a byte again. The third is inlined differently |
| tt-lab, 17 | 7: `brisc_qwen38`, `_vc`, `_batch_mtp`, `_decode`, `_decode_vc`, `_prefill`, `_prefill_vc` | As many stores as before. Words of descriptors are read again, or stand in another place |
| tt-lab's `erisc_qb2`, built without `-mcpu` | no | A later version of it could be affected |
| `recursive_tbd` | none | So results from the card stand |
| Kernels with `DEVICE_PRINT` switched on | **not looked at** | Besides the headers and their test, `tilize_reader.cpp`, `tilize_writer.cpp` and `tilize_compute.cpp` of `moe_compute` name such a tile |

### FND-053: `dst_reg++` between a multiply-add and its reader removes the wait, in GCC and in LLVM

`dst_reg++` is an `INCRWC`. GCC counts it, and LLVM did until e270b0934, as the instruction between a late vector write and a reader the hardware does not see, and leaves out
the `SFPNOP`.

If the write is held back by the multiplication before it, the reader takes the old value (FND-051). No message.

    vFloat m = a * b;  vFloat s = m * b + a;  dst_reg++;  s = subvec_shflror1(s);        // sfpmul, sfpmad, ttincrwc, sfpshft2

| | |
|---|---|
| Proof | `checks/hw/increment/run.py --card`: [with GCC 7.94.0](../evidence/gcc_increment-20261228T051957Z-card-cab9b81.json) 32 of 32 lanes wrong in the second pass through the code, 64,000 of 64,000 in 2,000 passes. None with an `SFPNOP` by hand, and none without the `dst_reg++` |
| **The first pass was right in all 18 programs that have the fault** | The instructions then come from memory, slower than the hold. So a kernel or a test that runs the code once can pass |
| Forms, all wrong at `-O2`, `-O3` and `-Os` | The rotation of a row, `subvec_shflror1` (HAZ-011). An integer addition of the bits (HAZ-004). `vec_min_max`, an `SFPSWAP` (HAZ-010) |
| What comes out | What the register held before: GCC's program gives a * b moved by a lane, LLVM's a moved by a lane |
| LLVM, repaired | aeeb4e9eb [had it](../evidence/llvm_increment-20261228T052008Z-card-cab9b81.json). [26334d348](../evidence/llvm_increment-20261228T074037Z-card-56f98ec.json) and [e79706929](../evidence/llvm_increment-20261228T092346Z-card-3f42250.json) pass. `checks/hw/g1.sh` runs `increment`, so a compiler with the fault does not pass G1 |
| Commits concerned | All without e270b0934 |
| How it came in | First version. The checker had the same mistake |
| Older releases of GCC | 7.67.0 and 7.76.0 write the same instructions at `-O2`, `-O3` and `-Os`. Not run |
| Concerns | None of V5's programs, from GCC or LLVM, has such a pair. One by hand in tt-lab's `trisc1_pf` (FND-051) |
| Smallest program | `docs/repro/gcc-faults/increment-no-wait`, [through V3](../evidence/v3-20261228T051910Z-card-aedbf84.json), where failing is the fault. On the simulator it is right (FND-005) |
| Not shown | Other readers and writers than these. Other instructions than `INCRWC` between, except those in FND-051 |
| Workaround | `TTI_SFPNOP` behind the multiply-add, or `dst_reg++` behind the reader |
| Reported by | D1, 2026-12-28, by reading machine code. Measured by HW |
| Repeated by the integrator | no |

### FND-054: A store right behind a two-cycle vector instruction is held back too, and the matrix unit passes it

HAZ-048 names an `SFPSTORE` that waits for a late result. A store also waits behind an `SFPSWAP` or a two-cycle `SFPSHFT2` of other registers. A matrix unit instruction right behind the store then uses the rows of
`Dst` before the store has written them.

Wrong lanes of 128,000 on the card, with nothing between store and reader (2,000 tries, 32 lanes, two builds, pushed):

| In front of the store | `MOVA2D` | `MOVD2B` | `MOVD2A` | `MVMUL` |
|---|---|---|---|---|
| nothing | 0 | 0 | 0 | 0 |
| `SFPSWAP` of other registers | 127,876 | 125,752 | 125,880 | 121,370 |
| two-cycle `SFPSHFT2` of other registers | 127,498 | 125,500 | 126,504 | 121,498 |
| `SFPMAD` of the stored register (HAZ-048) | 119,380 | 126,750 | 127,000 | 116,396 |
| that `SFPMAD`, then the `SFPSWAP` | 118,878 | 127,122 | 127,248 | 100,250 |

| | |
|---|---|
| What helps | One instruction between, in every row: with a NOP, two NOPs, an `SFPNOP`, or `STALLWAIT` B6, C11 no lane was wrong, pushed or replayed |
| Proof | `checks/hw/hazards/held.py --card`, [2026-12-28 05:18](../evidence/hazards_held-20261228T051850Z-card-aedbf84.json) |
| What a 0 says | Not seen in 2,000 tries on this card. The vector unit was not used by other threads |
| Not shown | `ZEROACC` as the reader, `SFPLOADMACRO` as the holder, other two-cycle instructions |
| Reported by | B6, 2026-12-28, as a guess from the documents. Measured by HW |
| Repeated by the integrator | no |
| Consequence | HAZ-049 of `spec/hazards.md`, with the wait of HAZ-048. LLVM's pass and S1's checker have it |
| Commits of LLVM concerned | All without 46cab93ae |
| How it came in | First version. The checker had the same mistake |

### FND-055: GCC reuses a stored value although a call or an instruction written by hand has changed it

`dst_reg[1] = a; other(); b = dst_reg[1];` does not load again. GCC puts `a` in place of the load, also if `other()` stores to `dst_reg[1]`. No message.

| | |
|---|---|
| When | Store and load at the same place, both with format `F32`, `U32` or `I32`, and at most two Tensix instructions between. `vFloat` without a format is loaded again |
| What GCC misses in between | A call, through a pointer too. An instruction written by hand: `TTI_...`, `.ttinsn` in assembly, a word written to `instrn_buffer`. Assembly with a `memory` clobber, by the assembly only |
| Not affected | An inlined function. `dst_reg++`, a `v_if` or a C++ `if` between store and load |
| **The call need not store there** | The value can wait in a vector register that the function uses for its own work. Then the function's value comes out |
| Cause | `rvtt_schedule` (PAS-schedule) looks only at Tensix builtins. Right with `-fdisable-tree-rvtt_schedule` |
| Releases | 7.94.0. 7.76.0 makes the same assembly. 7.67.0 does not have the pass and loads again |
| Proof | `docs/repro/gcc-faults/reuse-over-call`, `callee_stores` and `callee_uses_register`, on the simulator: GCC wrong in 32 of 32 lanes in both, at `-O1`, `-O2`, `-O3` and `-Os`. LLVM 5db49ed92 right |
| On the card | Both programs wrong in 32 of 32 lanes with GCC, [seed 1](../evidence/v3-20261228T081345Z-card-0c88901.json) and [2](../evidence/v3-20261228T081348Z-card-0c88901.json) |
| Workaround | `dst_reg += 0;` directly before the load, or inlining (`sfpi_inline`), or `-fdisable-tree-rvtt_schedule` at compile and link. Another load format, a run-time index or a `memory` clobber does **not** help |
| Reported by | C1, 2026-12-28, from `bar` of GCC's test `sfpstore-51345` |
| Repeated by the integrator | 2026-12-28 on the simulator, LLVM 46cab93ae, seeds 910151, 910201, 910202, 910301: GCC wrong in both at all four levels, LLVM right. `dst_reg += 0;` is right at all four, the option at `-O2`. The counts below were not repeated |
| Consequence | LLVM has no such reuse yet. When C2 writes it, a call, assembly, `ttinsn` and a write to `instrn_buffer` must end the search |

How often the pass replaces a load, counted in GCC's own dump inside the link step (`f55/survey.py`, C1):

| Programs | Replaced |
|---|---|
| The models' compute kernels **as if** built with 7.94.0: 5,522 of 5,655, 1,452 of all these with vector code | None. 133 did not build |
| `recursive_tbd` with 7.94.0, 3 compute programs | None |
| tt-lab with 7.76.0, 17 programs | The pass does not run, they are built without the Tensix extension |
| Kernels of tt-metal in none of these sets, and the data movement programs | **Not counted** |

### FND-056: GCC stores a variable that it has set only inside a C++ `if`

A variable gets two values one after the other, is used in a C++ `if`, and gets a new value in an `if` inside that one. GCC moves the setting into the outer `if`. If that does not run, the register was never set.

    vFloat x = 1.0f; x = 0.0f;  if (n) { dst_reg[33] = x; if (m) x = 1.0f; }  dst_reg[32] = x;     // n = 0

| | |
|---|---|
| Silent | With the values 0 and 1, `vFloat` or `vInt`, which need no load |
| Not silent | With 0.5, a load, a product or a sum GCC stops with an internal error in `insert_value_copy_on_edge`: 13 of 3,257 random programs (seed 710110) |
| Cause | `rvtt_live`. Right with it off. FND-048 and FND-050 name the same pass |
| Concerns | No program of Inkling or Qwen, read by C1 in GCC's dumps for all 5,655 ([log](log.md)) |
| Proof | `docs/repro/gcc-faults/value-not-set/` on the simulator: GCC 7.94.0 wrong in 32 of 32 lanes, seeds 1 to 3, at `-O2` and `-O3`. `-O1` is right, `-Os` stops with an internal error. LLVM right |
| On the card | Wrong in 32 of 32 lanes with GCC 7.94.0, [seed 1](../evidence/v3-20261228T081341Z-card-0c88901.json) and [2](../evidence/v3-20261228T081343Z-card-0c88901.json) |
| Not shown | Other kernels, 7.76.0. 7.67.0 stops with the internal error on the random program |
| Workaround | Give the variable its value once, in its declaration |
| Reported by | B, `cond_l3_d6_5b7358302eab`, seed 710101 |
| Repeated by the integrator | 2026-12-28 on the simulator, LLVM 46cab93ae, seeds 910131, 910203 and 910301: the same at the four levels. With the value given once, in the declaration, GCC is right at all four |
| Consequence | None for LLVM. T1's generator knows it, because the reference can be wrong |

### FND-057: Behind `SFPENCC 3, 10` GCC and LLVM took all lanes for on, although `ROW_MASK` holds some off

A lane is off if its flag is off, or if the field `ROW_MASK` of `LaneConfig` says so. `SFPCONFIG` 15 writes that field. `SFPENCC 3, 10` sets all flags and does not touch it.

An assignment behind it must still
keep the old value in the lanes that `ROW_MASK` holds off.

```cpp
vInt x = dst_reg[0], r = x + 1;
__instrn_buffer[0] = 0x911000f1;     // SFPCONFIG 15, 0x1000, 1: lanes 0 to 7 go off
__builtin_rvtt_sfpencc(10, 3);
r = x + 2;                           // lanes 0 to 7 keep x + 1
```

| | |
|---|---|
| GCC 7.94.0 | Drops `x + 1`, also without any `SFPENCC 3, 10`, because it takes all lanes for on at the start of a function. It also drops a constant |
| LLVM, repaired | Dropped `x + 1`, and loaded a constant that is an old value where eight lanes do not get it. Repaired in 268d0370a and 3ad735a3b, with a name for the lanes that are left on (`Full`). **26334d348 still has it** |
| Commits concerned | All without 268d0370a |
| How it came in | Copied from GCC |
| Concerns | No program of V5. None of the 10,988 writes one of the bits 12 to 15 of `LaneConfig` |
| Proof | On the card, `checks/B4/rows` with LLVM d67e154c3: LLVM right in 4 of 4, GCC wrong in 3, in lanes 0 to 7 ([1](../evidence/v3-20261228T081350Z-card-0c88901.json), [2](../evidence/v3-20261228T081353Z-card-0c88901.json), [3](../evidence/v3-20261228T081355Z-card-0c88901.json)). The fourth, `store`, shows that the card has `ROW_MASK` |
| Without the `SFPENCC`, on the card | `no_sfpencc` of `checks/hw/rowmask`: GCC wrong in the 8 lanes, LLVM e79706929 right, [seed 1](../evidence/v3-20261228T092047Z-card-3f42250.json), [2](../evidence/v3-20261228T092059Z-card-3f42250.json), [3](../evidence/v3-20261228T092110Z-card-3f42250.json) |
| Reading the records | They say "fail" because of GCC |
| Not shown | That the older LLVM was wrong is known only from the code it makes. The simulator stops at such an `SFPCONFIG` |
| Workaround for GCC, right on the card | Put the second assignment into a `v_if`, or store both values to `Dst`: `put(0, x + 1)`, then `put(0, x + 2)` behind the `SFPCONFIG` (`in_v_if`, `both_stored`) |
| Reported by | B4, 2026-12-28, from `VectorUnit.md`, `SFPCONFIG.md` and `SFPENCC.md`. The form without `SFPENCC`: D1 |
| Repeated by the integrator | not possible without the card. HW ran B4's programs with a compiler built from a clean checkout of B4's commit |
| Consequence | What a function assumes about its caller is in MSK-002 |

### FND-058: GCC takes L11 for -1.0, although a program can change it

L11 holds -1.0 after a reset. `SFPCONFIG` changes it, and kernels do that in a function of their own. GCC still uses L11 wherever the source says -1.0. No message.

    set_l11_to_2();  vFloat x = 1.0f;  dst_reg[32] = -x;     // stores 2.0

| | |
|---|---|
| Wrong forms, 7.94.0 | A literal -1.0 as a value, in a sum, in a product with a sum and behind a condition; -(1.0); 0.0 - 1.0; and `x * L11`, where the program names L11 and gets -x |
| 7.67.0 | Wrong in `less` too, because it compares two floats by `y * L11 + x`. Right in `negated_one` and `read_register` |
| LLVM, repaired | Had it up to 46cab93ae: `negated_one`, `zero_minus_one`, `read_register`, and with the headers of 7.67.0 every comparison of two floats. Repaired in 3adbb3ce1 |
| Commits concerned | All without 3adbb3ce1. The first merged one with it is 277ea0b73 |
| How it came in | Copied from GCC |
| Cause | The rules MRG-005, MRG-007 and MRG-008 and the comparisons treat L11 as a constant |
| Concerns | No compute program of Inkling, Qwen or `recursive_tbd` in V5 has an `SFPCONFIG` into L11. `ckernel_sfpu_softmax_k.h` in tt-metal and `trisc_qsa.h` in tt-lab write it. No program is known in which that meets SFPI code with -1.0 |
| Proof | `docs/repro/gcc-faults/minus-one-changed`, 8 programs with L11 = 2.0 on the simulator: GCC 7.94.0 wrong in 7. The 7.67.0 run needs a wrapper (`l11/gxx-7.67`) |
| On the card | GCC 7.94.0 wrong in the same 7, LLVM e79706929 in none, [seed 1](../evidence/v3-20261228T092044Z-card-3f42250.json), [2](../evidence/v3-20261228T092056Z-card-3f42250.json), [3](../evidence/v3-20261228T092107Z-card-3f42250.json). The records say "fail" because of GCC |
| Workaround | `TTI_SFPCONFIG(0, 11, 1)` puts -1.0 back. Do it before any SFPI code runs |
| Reported by | The integrator, and T1 with `creg_l6_d6_828e88835e63`, 2026-12-28. The comparison: C1 |
| Repeated by the integrator | 2026-12-28 on the simulator, LLVM e79706929, seed 911001, at `-O1`, `-O2`, `-O3` and `-Os`: GCC wrong in the same 7 of 8, LLVM in none. 7.67.0 was not repeated |

### FND-059: GCC loses a value that is copied in a condition

If a variable without a first value is set in a `v_if` and copied to a second one there, and the second is also used in a C++ `if` before, GCC can store the old value for the first. No message.

    vInt x = 0, y;
    if (n) { v_if (x >= 9) { } v_endif; }
    v_if (x >= 0) { y = 1; x = y; } v_endif;
    dst_reg[33] = x;  dst_reg[32] = y;       // stores 0 for y, not 1

T1 tried 14 variants. The list is not complete: in the random program `x` was loaded.

| Result | Variant |
|---|---|
| Silent and wrong | Whether or not the C++ `if` runs, with `v_if` or `v_else`, and with `y` loaded |
| Internal error | Without the C++ `if`, with `x` loaded, or if `y` had a value |
| Right | Without the copy, with the copy behind `v_endif`, with `x = y + z`, or if only `x` is stored |

| | |
|---|---|
| Cause | `rvtt_live`. Right with it off. MSK-066 describes the same step, where GCC stops with an internal error. FND-048, FND-050 and FND-056 name the same pass |
| Proof | `docs/repro/gcc-faults/copied-then-lost` on the simulator: GCC 7.94.0 wrong in 32 of 32 lanes at `-O1`, `-O2`, `-O3` and `-Os`, LLVM right |
| Not shown | The card, 7.67.0 and 7.76.0. **Kernels were not searched** |
| Workaround | Put the copy behind `v_endif` |
| Reported by | T1, `mask_l3_d6_8fda33835b6f`, 1 of 10,000 programs, seed 1798446775 |
| Repeated by the integrator | 2026-12-28 on the simulator, LLVM e79706929, seeds 911301 and 911302, at the four levels and with the pass off |
| Consequence | None for LLVM. T1's checks know it, because the reference can be wrong |

### FND-060: GCC 7.67.0 turns lanes on again in an integer `a <= b` inside another condition

    vInt a = dst_reg[0], b = dst_reg[1], r = 3;
    v_if (b < 0) { v_if (a <= 0) { r = 1; } v_endif; } v_endif;      // r is also 1 where b >= 0

The same with `v_elseif (a <= b)` and no `v_else`. No message.

| | |
|---|---|
| Releases | 7.67.0, which Inkling and Qwen use. 7.76.0 and 7.94.0 are right |
| Forms | T1 tried 40: 7 of 20 with integers are wrong, 0 of 20 with floats |
| Cause | `SFPCOMPC` without an `SFPPUSHC` in front of it, PAS-sfpi767_10. MSK-034 is the same step for `v_and` |
| Concerns | None of the 5,655 cached compute programs of the two models: the integrator read the instructions that change the lanes, level by level, without a record. Instructions pushed at run time are not in that search |
| Proof | `docs/repro/gcc-faults/767-nested-le` on the simulator: 7.67.0 wrong in `nested_le` and `elseif_le`, right in `elseif_else`. LLVM right in all three |
| Not shown | The card |
| Workaround | A `v_else`, or a statement after the inner `v_endif` |
| Reported by | T1, 2026-12-28 |
| Repeated by the integrator | 2026-12-28 on the simulator, seeds 912601, 912602 and 912603, each at `-O1`, `-O2`, `-O3` and `-Os`; LLVM 9231e7c36. 7.76.0 with seed 912902 |
| Consequence | None for LLVM. A difference from a baseline built by 7.67.0 can be this |

### FND-061: `approx_recip(x, RecipMode::IfNegative)` tests the sign of `L0`, not of `x`

    vFloat a = dst_reg[0], x = dst_reg[1];
    dst_reg[20] = approx_recip(x, RecipMode::IfNegative);      // meant: |1/x| where x < 0, x elsewhere
    dst_reg[21] = a + x;                                       // keeps a in L0

GCC emits this with no message, and LLVM did until 4c000760d:

    sfpload L0,0      ; a
    sfpload L1,2      ; x
    sfparecip L2,L1,1 ; tests the sign of L0, which is a
    sfpstore L2,40

| | |
|---|---|
| Cause | The instruction tests `LReg[VB]` (`SFPARECIP.md:35`). GCC's assembler and builtin have no operand for `VB` and leave 0 there, which is `L0` (`spec/instructions-notes.md`) |
| Releases | GCC 7.94.0. Older ones were not tried |
| Concerns | Nobody found. No file of the ttnn wheel and none of tt-lab uses `RecipMode::IfNegative`, by a search for the name |
| Proof | On the card, `docs/repro/gcc-faults/recip-if-negative`: `program` is wrong in 13, 17 and 13 of 32 lanes for seeds 1 to 3, in the same lanes with GCC and LLVM 7fb40750f. `alone`, where `x` itself is in `L0`, is right |
| Records | `v3-20261228T102934Z-card-2b339a3.json`, `v3-20261228T102937Z-card-2b339a3.json`, `v3-20261228T102940Z-card-2b339a3.json` |
| LLVM, repaired | Since 4c000760d it puts `x` into `VB` (`vector/recip-if-negative.ll`), by a decision of the integrator. **The run on the card with it is open** |
| Commits concerned | All without 4c000760d, so e79706929 and d475164af too |
| Not shown | The simulator, which lacks mode 1 of `SFPARECIP`. So only the card can repeat it |
| Workaround | `v_if (x < 0) { y = approx_recip(x); } v_endif;` This was not run |
| Reported by | HW, 2026-12-28 |
| Repeated by the integrator | 2026-12-28, by the code only: with GCC 7.94.0 and with LLVM, at the four levels, the instruction in `program` has VB 0 and VC 1, and in `alone` VC 0 |

### FND-062: GCC 7.76.0 loses the minus sign of an integer constant

    vInt a = 0x8000;
    dst_reg[32].mode<DataLayout::I32>() = -a;      // stores 0x00008000, right is 0xffff8000

No message. All 32 lanes are wrong.

| | |
|---|---|
| When | The constant K loads with one `SFPLOADI`, and -K does not fit into 12 signed bits, such as 0x801, 0x7fff, 0x8000, 0xffff, 0x20000, -0x800. Others are right (T1, 23 constants and 22 forms) |
| Also a comparison of two integer constants | `v_if (vInt(5) < vInt(0x7fff))` is false in every lane, and so are forms with `<=` and `>=` that need the same difference (T1, 16 of 84 forms, `vInt` and `vUInt`). Right if one side is a variable |
| Cause | Not looked up. The code adds or stores K in place of -K |
| Releases | 7.76.0, tt-lab's. 7.67.0 and 7.94.0 are right |
| Concerns | Not tt-lab: no file of its source declares a `vInt` or uses `dst_reg`, because its own tool `tools/sfpu.py` writes the vector instructions |
| Proof | `docs/repro/gcc-faults/776-minus-constant` on the simulator: wrong in `negated`, `from_seven` (`7 - a`) and `added` (`b + (-a)`), right in `subtracted` (`b - a`) and `small`. For the comparisons `checks/v3/gen/test_old.py --sfpi 7.76.0`, which fails if GCC is not wrong there |
| Not shown | The card |
| Workaround | Write the negative constant, `vInt(-0x8000)`, or `b - a` |
| Reported by | T1, 2026-12-28, from `oarith_l4_d6_86eb85a9e1db`, and `ocond_l3_d6_6eb75d751574` for the comparison, seed 78051 |
| Repeated by the integrator | 2026-12-28 on the simulator, seed 913101, `-O1`, `-O2`, `-O3` and `-Os`; LLVM c6003bb2c. The comparison with `compared.cc`, LLVM d475164af |

### FND-063: GCC adds words to a hand-written recording and does not say so

    lltt::record(0, 4);                                     // the source has four words: load, multiply-add, rotate, store
    vFloat a = dst_reg[0], s = a * a + a;
    s = subvec_shflror1(s);  dst_reg[32] = s;
    lltt::replay(0, 4);                                     // stores nothing

GCC puts one `SFPNOP` before the rotation and one before the store, as the chip needs. The recording still asks for four words, so it ends before the store. That store runs once, too early, and the replay has none. No message.

| Form | GCC | LLVM |
|---|---|---|
| `inlined`: as above | Silent and wrong | An error |
| `called`: the same in a function that is not inlined | Silent and wrong | An error since 198de4cda805. **Up to d475164af silent and wrong** |
| `named`: `TTI_SFPNOP` at both places, a recording of six | Silent and wrong. It adds its own two, because it does not look at a `TTI_` word | Right |
| `counted`: the plain source and a recording of six | Right | An error |

| | |
|---|---|
| A second way | GCC does not see a recording written as `TTI_REPLAY`, and can put one of its own inside. `docs/repro/gcc-faults/recording-in-recording`: the simulator stops at the nested `REPLAY`, LLVM's program runs |
| Not only waits | Both compilers also copy a value, load a constant in two words, use one to five words for a condition, and join or drop instructions. Neither compares the length with what it emits |
| Concerns | No program of V5. No hand-written recording there, by GCC or LLVM, holds a vector instruction that the compiler chose |
| Commits of LLVM concerned | All without 198de4cda805, which came to `tensix` with fd202c712. So e79706929 and d475164af too |
| Proof | `docs/repro/gcc-faults/recording-gets-nop` on the simulator, at `-O1`, `-O2`, `-O3` and `-Os`: wrong in 32 of 32 lanes. 7.67.0 and 7.76.0 are wrong in the same programs |
| Not shown | The card |
| Workaround | Write everything between record and its end with `TTI_` macros, waits too, as the kernel library does |
| Reported by | B6, 2026-12-28 |
| Repeated by the integrator | 2026-12-28 on the simulator, seed 914301, with 7.67.0, 7.76.0 and 7.94.0 at the four levels, and LLVM 87a2c4fa2: as in the table |
| Consequence | LLVM warns about every recording in which it chose an instruction. The rule is PAS-replay_8 |

### FND-064: `-g` can change the code of LLVM

Repaired. Loop strength reduction asks ScalarEvolution about the value of each debug record in a loop, and `loop-term-fold` takes an instruction that ScalarEvolution remembers instead of making a new one. So a program
with `-g` can get other instructions than without. Both are right. No message.

| | |
|---|---|
| Whose fault | LLVM's own and not Tensix's. Two mistakes of the same kind were ours, in the scheduler and in the copy into a fixed register, and a third is possible by reading. None was the cause in V5 |
| Concerned | With d475164af 3 of 10,988 programs: two of tt-lab, and one `glue_step` of Inkling. They have as many bytes as before |
| Proof | `docs/repro/llvm-faults/debug-changes-code`, on generic RISC-V with `+m,+zba` |
| Repaired in LLVM | 622fb6812: the debug records have a ScalarEvolution of their own. 0 of 10,988 differ |
| Commits concerned | All without 622fb6812 |
| Guard | `checks/C1/debug.py`. `--quick` misses `glue_step`, so `--full` runs before a release |
| Not shown | Whether LLVM's newest version still has it. The pinned one is of 13 December 2026 |
| Reported by | B6 saw it, C1 found the cause, 2026-12-28 |
| Repeated by the integrator | 2026-12-28, the example on generic RISC-V: the compiler before the repair gives other code with the debug value, C1's repaired one the same |
| Consequence | A program can be built with `-g` to find its source lines, and be the one that runs |

### FND-065: LLVM stored nothing when the value was a programmable constant

Repaired. `SFPSTORE` of L12 to L15 is another instruction: it writes a part of a macro and nothing to `Dst`. LLVM named such a register directly in a store. No message.

| | |
|---|---|
| Commits concerned | All without 4fd285704, so 72df6accc too |
| How it came in | First version |
| Repaired in LLVM | 4fd285704: the constant is copied first (`skeleton/constant-register-uses.ll`, which fails without the change). No other instruction reads its operand from that field |
| Proof | The LLVM test above. No record of a run |
| Concerns | Not surveyed |
| Reported by | HW, 2026-12-28, while writing programs for the card |
| Repeated by the integrator | no |

### FND-066: Two builtins of `SFPSHFT2` moved the wrong vector

Repaired. `__builtin_rvtt_sfpshft2_subvec_copy4` and `__builtin_rvtt_sfpshft2_subvec_shfl1_copy4` take a, b, c and d, and move the lanes of d. The chip moves L0. LLVM put a to d into L0 to L3, so it moved a. No message.

| | |
|---|---|
| Commits concerned | All without 9231e7c36, so e79706929 too |
| How it came in | First version. A sentence in `spec/builtins.yaml` was wrong, and the code followed it. GCC's measured output below that sentence was right |
| Repaired in LLVM | 9231e7c36: d is in L0, a to c in L1 to L3 (`skeleton/groups.ll`) |
| Proof | On the card, V2's `dyn-bh` and `shft2-26462-bh`: [wrong with e79706929](../evidence/v2-20261228T093536Z-card-ea5fb19.json). `checks/hw/copy4`: [2 of 2 right with 9231e7c36](../evidence/v3-20261228T095637Z-card-a5d9561.json) |
| Why no check saw it | The simulator lacks both modes, and the check of the spec's examples compared GCC's text only. `checks/v3/builtins.py` compares the lanes since |
| Concerns | No caller in the four source trees, by a search (HW) |
| Reported by | HW, 2026-12-28, from the card |
| Repeated by the integrator | no |

### FND-067: A load of one half of a register lost the other half

Repaired. `__builtin_rvtt_sfpload_lv` with modes 14 and 15 writes one half of a register and has to keep the other. Where all lanes were on, LLVM dropped the old value. The other half was whatever the register held. No message.

| | |
|---|---|
| Commits concerned | All without 7fb40750f, so e79706929 and 9231e7c36 too |
| How it came in | First version. The instruction table said that the register is an input. The code followed that for the two such modes of `SFPLOADI` only |
| Repaired in LLVM | 7fb40750f (`mask/half-load.ll`) |
| Proof | On the card, seed 1: [55 lanes wrong with 9231e7c36](../evidence/v3-20261228T095714Z-card-a5d9561.json), [none with 7fb40750f](../evidence/v3-20261228T101545Z-card-15774ac.json). The records say "fail" because of other builtins |
| On the simulator | `checks/v3/programs/half_load.cc`: 64 lanes wrong before, none after |
| Why no check saw it | The example in the spec reads an odd address, which the simulator lacks |
| Concerns | No caller in SFPI or the kernel library, by a search (HW). Kernels that use these modes write the instruction themselves |
| Reported by | HW, 2026-12-28, from the card, with the new check of the builtins |
| Repeated by the integrator | no |

### FND-068: A register that raw code shares with SFPI can lose its value

A program can use L0 to L7 in raw code and hand values over with `l_reg[...]`. LLVM moved or overwrote such values. No message. **Not all of it is repaired on `tensix`.** The rules are in [`spec/interfaces.md`](../spec/interfaces.md), section 8, and what to avoid is in the [user guide](user-guide.md#registers-that-raw-code-shares-with-sfpi).

| Form | How it came in | Found by | Commits concerned |
|---|---|---|---|
| A value in fixed registers is moved or lost, also without a shortage of registers | First version | T1, 36 of 12,000 random programs | All without 4c000760d |
| Raw code between vector operations, two causes: behind `in_use()`, or over a C++ branch in the raw code | First version, seen by a new kind of test | T1, 60 of 3,007 | Up to 2327fc593. Repaired in 4740899c5946 |
| The reservation ends at a store (`sfpi/clobber`, ISS-002) | B3's repair of the first form | V2. The integrator overlooked it for three runs | From 4c000760d to 2327fc593. Repaired in 4740899c5946 |
| A constant for a configuration register overwrites a held one, and an internal error | A state of `pkg/B3` | T1, 14 of 3,004 and 3 | None on `tensix`. Repaired in 673412449 |

| | |
|---|---|
| Concerns | No real program is known that gave a wrong result, by searches without a record. The pattern of `sfpi/clobber` is in none of V5 |
| The first repair | Changed 48 of 10,988 programs of V5, and all were right before ([B3](../reports/B3.md), finding 13) |
| GCC | Breaks some of the rules too: wrong in 73 of the 142 programs that LLVM got wrong in the first sort ([log](log.md)) |
| Proof | [`random.raw` with 2327fc593](../evidence/v3.random-20261228T165501Z-simulator-6948358.json): 52 of 3,000 wrong. [`random.registers`](../evidence/v3.random-20261228T165120Z-simulator-6948358.json): none of 6,001 |
| Not shown | The card |
| Why the full runs did not show it | No random program of ours wrote such a register before `--lregs` and `--raw` |
| Reported by | T1 and B3, 2026-12-28 |
| Repeated by the integrator | The full runs. B3's branch: no |
| Repaired | 4740899c5946, merged on 2026-12-28. 0 wrong in all raw profiles since |

### FND-069: GCC does not hold a register over a statement without a vector result

`l_reg[0] = a; dst_reg[1] = 5; TTI_SFPSTORE(0, ...)` stores 5. GCC takes the held register for what the statement between needs for a moment. No message.

| The statement | What GCC puts into the held register |
|---|---|
| A constant is stored or compared | the constant |
| A configuration register is written | the L0 of `SFPCONFIG`, for a constant and for a variable |
| Two integers are compared | their difference |

| | |
|---|---|
| Concerns | Users of SFPI 7.94.0 whose raw code reads the register behind such a statement. Not searched in real programs |
| LLVM | Holds the register, by a rule of its own: [`spec/interfaces.md`](../spec/interfaces.md), section 8, point 1 |
| Proof | `checks/v3/gen/found.py --only config_over_held constant_over_held compare_over_held`, each with a variant that is right |
| In random programs | 248 of 3,000 of `run.py --lregs`, seed 1798477754. Each of them is right in GCC after a change that keeps the meaning and takes this form away |
| Reported by | T1, 2026-12-28 |
| Repeated by the integrator | yes, 2026-12-28, seed 914403: 287 of 3,000, all with this cause |

### FND-070: A `STALLWAIT(CFG, PACK)` does not hold a write behind a RISC-V store to `Config`

`set_packer_config` stores a configuration word from RISC-V, and `RMWCIB0` then changes one bit of the same word. The library puts `STALLWAIT(CFG, PACK)` between. It waits for the packer and not for the store, so the store can land last and take the bit away. No message.

| Between the store and `RMWCIB0` | On the card, tries that lost the bit |
|---|---|
| nothing | up to 62,290 of 400,000 |
| `STALLWAIT(CFG, PACK)`, as in the source | up to 59,864 of 400,000 |
| `STALLWAIT` C10, or the word read back | 0 of 400,000 in each case |
| what Inkling's `head_stream` has between the two | 0 of 400,000 in each case |
| nothing, Auto TTSync switched on | 0 of 400,000 in each case |

| | |
|---|---|
| Whose fault | The library's source: `cpack_common.h` and `llk_pack_common.h` of tt-metal. Both compilers keep the order as written |
| Row | HAZ-100. Its wait is right: C10, or reading the word back |
| Harm | None known. In the two places looked at, either enough stands between or both orders leave the same word |
| `RMWCIB0` | One step, as RMWCIB.md says: an old byte came back in no try. A planted one was counted |
| Proof | `checks/hazards/card/run.py --card --tries 200000 --seed 1`, evidence `b7_pairs-20261228T184418Z-card-e424fda`. It fails for these pairs, which is the finding |
| Not shown | Other chips. The counters stop at 65,535 for each build |
| Reported by | B7 wrote the program, HW ran it, 2026-12-28 |
| Repeated by the integrator | no |
