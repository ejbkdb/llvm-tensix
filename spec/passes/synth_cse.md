# rvtt_synth_cse: one calculation for copies of the same instruction

| Topic | Fact |
|---|---|
| Place | Tree pass 8 |
| Does nothing when | no builtin gets its sum from a join |
| With the pass off | Same results in our programs. GCC may stop with an internal error if such a join is left |
| GCC file | `gimple-rvtt-synth.cc` |

The general optimisers sometimes copy the calculation of PAS-synth_split into several paths that join before the instruction. A joined sum has no single opcode, so it must be made one again.

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-synth_cse Joined sums

| The sum of a builtin | What replaces it |
|---|---|
| is a join (PHI), and every way into it adds the same value x to a `synth_opcode` with the same id | The join is replaced by one `synth_opcode(id) + x`, placed after x is computed |
| One addition remains but its `synth_opcode` is a join with one id | Only that is replaced |

Example: none. We found no program in which the optimisers make such a join.


*Source:* GCC file `gimple-rvtt-synth.cc`; no example. *Confidence:* inferred. We tried loops, `switch`, jump threading and unswitching. The pass changed none of them.
