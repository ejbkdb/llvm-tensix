# Combine: several instructions become one

| | |
|---|---|
| File, place | `RISCVTensixCombine.cpp`, eighth, after Lanes. Not at `-O0` |
| Does | Merges a group of vector instructions into a shorter one, **where Tenstorrent's GCC does it, and in its order.** Many of these rules change bits |
| Relies on | Lanes: an old value that is undefined here is one that nobody reads. Pin: 0 and 1 are reads of a constant register |
| Leaves out | Shorter loads of constants, see [Constants](README.md#passes-that-do-nothing-yet) |
| Known fault | In `mulno2` of Tenstorrent's test `combine-46215` it merges and GCC does not, so the last bit differs ([ISS-006](../testing.md#known-issues)) |
| IDs | ADR-007, ADR-008, ADR-014; MRG-001 to MRG-027, MRG-101 to MRG-109; MSK-023 to MSK-025, MSK-045, MSK-046 |
| Tests | `combine/`, 12 files, with cases that must merge and cases that must not. `vector/muladd.ll`, `muladd-old-value.ll`, `compare-constant.ll`, `overwritten-operand.ll` |

## What it merges

The rules are in [`spec/merging.md`](../../spec/merging.md).

| Pattern | Becomes | Example of what can change |
|---|---|---|
| A multiply and an add | one `SFPMAD` | Rounded once and not twice ([ADR-008](../decisions/ADR-008-multiply-add.md)) |
| A change of sign and the instruction in front of or behind it | that instruction with another mode | The sign of a zero |
| A multiply by 1 or -1 | nothing, or a change of sign | `a * -1.0f` with `a` = +0 gives -0 as in GCC (MRG-007, [FND-045](../findings.md)) |
| A calculation and the test of its result | one instruction that also sets the lanes | |
| A short constant in a product or sum | an immediate | No bit |
| -1.0 in a sum | `L10` with the sign bit of the instruction, where GCC trusts `L11` (MRG-027, [FND-058](../findings.md)) | No bit |
| Four other ways to need fewer registers | | No bit |

## When it merges

- Both instructions are in one block, no change of the lanes stands between them, and nobody else uses what is merged. So [how a loop is unrolled](README.md#loops-with-vector-code) decides about rounding
- A rule that changes bits also needs LLVM's `contract` flag on the instructions ([ADR-014](../decisions/ADR-014-merge-permission.md))
- **Unlike GCC, on purpose:** a product or sum that keeps old lanes does not merge across assembly, calls, `ttinsn` or `SFPCONFIG`. That code can turn lanes on, and GCC's result is then wrong in them (MRG-102)

## Order

It looks at each instruction once, as the last one of a pattern, takes the first rule that fits, and looks at the result again until none fits.

All rules are in one pass because GCC does the same. A pass of its own for multiply and add gave other results ([report](../../reports/C1.md), part 1).
