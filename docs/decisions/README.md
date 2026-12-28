# Decisions

Each design decision, with its evidence and what would reverse it. Agents do not reopen these. A change goes through the integrator, and the record then says what replaced it.

| In a record | Means |
|---|---|
| Documented | A reference says so |
| Measured | Someone ran it |
| Reasoned | It follows from something else, and nobody has tested it |
| Not recorded | No evidence was found |
| Alternatives | Weak: mostly not written down when the decisions were made. Only those that the repository shows |
| What would reverse it | Weak: in ADR-001 to ADR-011 D1 derived it from the stated reasons, and the integrator has not confirmed it |
| The instruction documents | [tt-isa-documentation](https://github.com/tenstorrent/tt-isa-documentation), revision `4ddee45f821523564a8736b3c59836c3d7c7e7c9`, folder `TensixTile/TensixCoprocessor` |

ADR-001 to ADR-011 were decided before these records existed. D1 wrote them on 2026-12-27 from the plan, the log, the commits and the instruction documents. Later ones were made during the work.

| Decision | In one line | Strongest support today |
|---|---|---|
| [ADR-001 Where the code goes](ADR-001-riscv-target.md) | LLVM's RISC-V target, as vendor extensions `xtttensixbh` and `xttzbkb`, CPUs `tt-bh` and `tt-bh-tensix`, at the commit Mojo pins, `db883809348f` | Reasoned. J1 built Mojo with a probe patch at this commit, by its [report](../../reports/J1.md). Mojo with the port itself has not been built |
| [ADR-002 Behaviour is ported, not GCC's text](ADR-002-no-gcc-text.md) | S2 alone reads GCC's source. The others work from S2's description, the Apache-licensed instruction documents and the GCC binary | Reasoned. No legal advice is recorded |
| [ADR-003 The lane mask is a register](ADR-003-mask-register.md) | Every masked instruction reads it and every `v_if` step writes it | Documented hardware behaviour. The design is in use: random programs with conditions show [no wrong lane on the simulator](../../evidence/masks.model-20261228T151100Z-simulator-83fec01.json) |
| [ADR-004 Plain arithmetic is pinned early](ADR-004-early-pinning.md) | A pass at the start of the pipeline turns it into Tensix operations that read the mask | Reasoned |
| [ADR-005 Compiler copies ignore the mask](ADR-005-all-lanes-copies.md) | They use the move that writes all lanes | Documented, and GCC does the same |
| [ADR-006 No recomputing of masked instructions](ADR-006-no-rematerialisation.md) | They are never computed again at a later point | Reasoned |
| [ADR-007 Vector registers never spill](ADR-007-no-spilling.md) | The compiler reports an error naming the function, as GCC does | `Dst` holds the kernel's own tiles. GCC also refuses. The chip could do it, as the card shows (FND-017) |
| [ADR-008 Merging multiply and add is correctness](ADR-008-multiply-add.md) | The merge rules equal GCC's exactly, because the merged form rounds differently | Documented, and measured on the simulator. LLVM has all the rules for Blackhole ([its page](../compiler/combine.md)) |
| [ADR-009 23 of GCC's 27 Tensix passes matter](ADR-009-passes.md) | The other four are for other chips or off by default | Measured with GCC, by S2 |
| [ADR-010 Reference compilers](ADR-010-reference-compilers.md) | SFPI 7.94.0, GCC 15.1.0, source commit `386042cb60bc`. Models against their own: 7.67.0 for Inkling and the Lottolabs Qwen, 7.76.0 for `tt-lab` | Measured by H0, not repeated by the integrator |
| [ADR-011 tt-metal's firmware stays GCC-built](ADR-011-firmware.md) | Only the five kernel programs change. `tt-lab` has no such split, so all of its chip code is built by LLVM | Reasoned, by the integrator. That the mix works is shown on the simulator and, as a trial, on the card |
| [ADR-012 Where GCC's output contradicts the program, LLVM follows the program](ADR-012-gcc-faults.md) | Only where the meaning is clear, and only for cases listed in `spec/`, each with a program that shows it | Measured on the simulator, and eight cases on the card |
| [ADR-013 Broken mask limits are compile errors](ADR-013-mask-limits.md) | More than 8 nested masks, or a call that is not inlined inside a condition | Documented, and measured on the simulator |
| [ADR-014 Merging plain arithmetic needs permission](ADR-014-merge-permission.md) | The multiply and the add both need LLVM's `contract` flag. SFPI builtins follow GCC's rules regardless | Flags measured with a probe. The merging is written (C1, [its page](../compiler/combine.md)) |
| [ADR-015 Waits next to hand-written instructions](ADR-015-waits-in-hand-written-code.md) | LLVM adds a wait if it chose at least one of the two instructions, never between two hand-written ones and never inside a hand-written `REPLAY`. The rows come from `spec/hazards.md` | GCC measured with S1's checker, three rows on the card. LLVM's pass is merged. [Its page](../compiler/hazards.md) names five places that it cannot see |
| [ADR-016 The optimiser leaves vector code where it is](ADR-016-optimiser-leaves-vector-code.md) | It does not join, sink or hoist vector operations | GCC and LLVM compared on three cases |
