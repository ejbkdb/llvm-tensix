# Merging of vector instructions in GCC

Every rule by which Tenstorrent's GCC (SFPI 7.94.0, GCC 15.1.0, commit `386042cb60bc`) replaces a group of Tensix instructions by a
shorter one on Blackhole. Written for someone who cannot see GCC's source.

| About this page | |
|---|---|
| Pass | One pass does all of it: `rvtt_combine`. Its rules live in the file `rvtt.gc` |
| Place | after condition lowering and after the pass that decides about old lane values, and before instructions get registers |
| IDs, sources, confidence, examples, how to read the assembly | as in [`masks.md`](masks.md) |
| Rules that change bits | Seven of the rules active in tt-metal change result bits (last column of the next table). They are part of the meaning of a program, not only of its speed |

"Bits" was measured on the simulator:

| Check | What it runs |
|---|---|
| `checks/S2/run.sh` | a program for each of the rules MRG-006 to MRG-026 that tt-metal's flags allow (not MRG-008), with and without the pass, on random and special values |
| `checks/S2/merge_values.py` | also every combination of 16 special values for the rules of floats. It compares *which* results change with this table |

| ID | Pattern | Result | Bits |
|---|---|---|---|
| MRG-001 | integer `x + 0` | `x` | same |
| MRG-002 | `~~x` | `x` | same |
| MRG-003 | `-(-x)` | `x` | same |
| MRG-004 | `-(0.0)` | `0.0`, only with `-fno-signed-zeros` | changes, off in tt-metal |
| MRG-005 | `-(1.0)`, `-(-1.0)` | `-1.0`, `1.0` | same |
| MRG-006 | `x * 1.0` | `x` | **changes**: sign of zero, NaN, tiny values |
| MRG-007 | `x * -1.0` | `-x` | **changes**: sign of zero, NaN, tiny values |
| MRG-008 | `-1.0 * -1.0` | `1.0` | same |
| MRG-009 | `x * 0.0` | `0.0`, only with `-ffinite-math-only` | changes, off in tt-metal |
| MRG-010 | `x + 0.0` | `x`, only with `-fno-signed-zeros` | changes, off in tt-metal |
| MRG-011 | `x * -(k)`, k short constant | `SFPMULI` by -k | same |
| MRG-012 | `x * k` | `SFPMULI` | same |
| MRG-013 | `x + -(k)` | `SFPADDI` of -k | same |
| MRG-014 | `x + k` | `SFPADDI` | same |
| MRG-015 | `(-x) * y` | `SFPMUL`, sign bit | same |
| MRG-016 | `(-x) + y` | `SFPADD`, sign bit | same |
| MRG-017 | `x * y + z` | `SFPMAD` | **changes**: rounding, sign of zero, overflow, underflow |
| MRG-018 | `-(x * y) + z` | `SFPMAD` | **changes**: rounding, sign of zero, overflow, underflow |
| MRG-019 | `-(x * y)` | `SFPMUL`, sign bit | **changes**: sign of zero and NaN |
| MRG-020 | `-(x + y)` | `SFPADD`, both sign bits | **changes**: sign of zero and NaN |
| MRG-021 | `(-x) * y + z`, already `SFPMAD` | sign bit | same |
| MRG-022 | `x * y + (-z)`, already `SFPMAD` | sign bit | same |
| MRG-023 | `-(x * y + z)`, already `SFPMAD` | both sign bits | **changes**: sign of zero and NaN |
| MRG-024 | `x - y`, then "is it 0" | two `SFPLE` | same |
| MRG-025 | `x + k`, then "is it negative" | mask-setting `SFPIADD` | same |
| MRG-026 | exponent, then "is it negative" | mask-setting `SFPEXEXP` | same |
| MRG-027 | a loaded -1.0 in a sum or a multiply-add | GCC `L11`, LLVM `L10` and a sign bit | same |

"Sign bits" are the mode operand m:

| Instruction | Bit 0 negates | Bit 1 negates |
|---|---|---|
| `SFPMUL d, x, y, m` | the product | |
| `SFPADD d, x, y, m` | the first operand | the second |
| `SFPMAD d, x, y, z, m` | the product | z |

### Zeros

`SFPMUL` is a multiply-add with +0 as the summand, and -0 + +0 is +0. So a multiplication whose result is zero gives +0, whatever the signs of its operands.

There is one exception: a negative product of at least 2^-127 and below 2^-126 is not zero for the addition and is flushed afterwards, to -0.

| Rules of floats | Zeros |
|---|---|
| MRG-006, -007 | change the sign: they remove the multiplication |
| MRG-017, -018 | change it: they remove the multiplication's addition of +0 |
| MRG-019 | changes it: it moves a sign from behind the multiplication to before it |
| MRG-020, -023 | change it: they do the same with a sum, where +0 + -0 is +0 as well |
| The others (MRG-011 to -016, -021, -022) | keep every bit |

## How the pass works

These rules decide *whether* a pattern merges. They apply to every pattern below unless its entry says otherwise.

### MRG-101 Same basic block

All instructions of a pattern stand in one basic block. A loop body, or code after a C++ `if`, does not merge with what came before.
Other instructions in between do not matter, loads and stores included.

```cpp MRG-101
extern bool cond;
void f() {
  vFloat a = dst_reg[0], b = dst_reg[1], p = a * b;
  dst_reg[4] = b;
  vFloat c = dst_reg[5];
  dst_reg[6] = p + c;
  vFloat q = b * b;
  if (cond) { dst_reg[2] = q + a; }
}
```
```asm
SFPLOAD L2, 0, 0, 7
SFPLOAD L0, 2, 0, 7
SFPSTORE L0, 8, 0, 7
SFPLOAD L1, 10, 0, 7
SFPMAD L1, L2, L0, L1, 0
SFPSTORE L1, 12, 0, 7
SFPMUL L0, L0, L0, 0
lui a5,%hi(cond)
lbu a5,%lo(cond)(a5)
beq a5,zero,.L1
SFPADD L0, L0, L2, 0
SFPSTORE L0, 4, 0, 7
.L1:
```

*Source:* GCC file `gimple-rvtt-combine.cc`; the example: the first pair merges across a store and a load, the second does not. *Confidence:* measured.

### MRG-102 No mask change in between

No instruction that changes which lanes are on, `popc`, `compc` and `SFPENCC` included, stands between an instruction of the pattern and the one that uses
its result. So `x * y` before a `v_if` does not merge with an addition inside it, although the lanes would allow it.

These do not stop a merge (measured by C1 with small programs):

| Instruction | Why |
|---|---|
| `SFPPUSHC` | It saves the mask and changes no lane. So in `p = x * y; v_if (p + z < 0)` the product and the sum merge, and that decides bits |
| Assembly, ordinary calls, `ttinsn`, `SFPCONFIG` and `INCRWC`, even if the assembly is an `SFPENCC` | GCC sees only its own mask builtins |

**LLVM differs on purpose in one case:** if the inner instruction keeps old lanes, it does not merge across assembly, calls, `ttinsn` or `SFPCONFIG`. The code
could turn lanes on, and GCC's result would then be wrong in them.

```cpp MRG-102
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
vFloat p = a * b, r = c, s = a * c;
v_if (c < 0.0f) { r = p + c; } v_endif;
dst_reg[3] = r;
dst_reg[4] = s + c;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L2, 2, 0, 7
SFPLOAD L1, 4, 0, 7
SFPMUL L2, L0, L2, 0
SFPMUL L0, L0, L1, 0
SFPGT L9, L1, 0, 1
SFPMOV L3, L1, 2
SFPADD L3, L2, L1, 0 # LV:L3
SFPENCC 3, 10
SFPSTORE L3, 6, 0, 7
SFPADD L0, L0, L1, 0
SFPSTORE L0, 8, 0, 7
```

*Source:* GCC file `gimple-rvtt-combine.cc`; the example. *Confidence:* measured.

### MRG-103 The intermediate result has no other use

The inner result, for example the product in `x * y + z`, is used by nothing else.

| Other use | What happens |
|---|---|
| any | nothing merges, not even one of the uses |
| the same value twice in one instruction, `p + p` | this also prevents the merge |
| the exceptions MRG-002, -003 and constants (MRG-104) | They merge. The inner instruction stays for its other users |

```cpp MRG-103
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
vFloat p = a * b;
dst_reg[3] = p + c;
dst_reg[4] = p;
vFloat q = b * c;
dst_reg[5] = q + q;
vFloat n = -a;
dst_reg[6] = n * b;
dst_reg[7] = n * c;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPLOAD L3, 4, 0, 7
SFPMUL L2, L0, L1, 0
SFPADD L4, L2, L3, 0
SFPSTORE L4, 6, 0, 7
SFPSTORE L2, 8, 0, 7
SFPMUL L2, L1, L3, 0
SFPADD L2, L2, L2, 0
SFPSTORE L2, 10, 0, 7
SFPMOV L0, L0, 1
SFPMUL L1, L0, L1, 0
SFPSTORE L1, 12, 0, 7
SFPMUL L0, L0, L3, 0
SFPSTORE L0, 14, 0, 7
```

*Source:* GCC file `gimple-rvtt-combine.cc`, `rvtt.gc`; the example. *Confidence:* measured.

### MRG-104 Constants may come from anywhere

The load of a constant (`SFPLOADI`, or a read of a constant register) that is part of a pattern may stand in another block, before a mask change,
and may have other uses.

The load must not itself keep old lanes: a variable that got the constant only in some lanes is not a constant.

```cpp MRG-104
extern bool cond;
void f() {
  vFloat a = dst_reg[0], k = 0.5f, m = a;
  if (cond) { dst_reg[1] = a * k; }
  v_if (a < 0.0f) { dst_reg[2] = a + k; m = 0.25f; } v_endif;
  dst_reg[3] = k;
  dst_reg[4] = a * m;
}
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOADI L2, 16128, 0
lui a5,%hi(cond)
lbu a5,%lo(cond)(a5)
beq a5,zero,.L1
SFPMOV L1, L0, 2
SFPMULI L1, 16128, 0
SFPSTORE L1, 2, 0, 7
.L1:
SFPGT L9, L0, 0, 1
SFPMOV L1, L0, 2
SFPADDI L1, 16128, 0
SFPSTORE L1, 4, 0, 7
SFPMOV L1, L0, 2
SFPLOADI L1, 16000, 0 # LV:L1
SFPENCC 3, 10
SFPSTORE L2, 6, 0, 7
SFPMUL L0, L0, L1, 0
SFPSTORE L0, 8, 0, 7
```

*Source:* GCC files `gimple-rvtt-combine.cc`, `rvtt.gc`; the example. *Confidence:* measured.

### MRG-105 Old lane values

| Which instruction keeps old lanes (`LV`) | What happens |
|---|---|
| the last one | The merged instruction keeps the same old value |
| an inner one | It may. It was written under the same mask as the last one (MRG-102), so nothing reads its other lanes |
| the last one, and its old value *is* the inner result, as in `r = a * b; r = r + c;` inside a condition | The merged instruction keeps what the inner one kept. If the inner one kept nothing, there is no merge |

**A constant that is also the old value** of the product or sum itself does not count as a constant, nor does the negation of such an old value. A second 1.0 in another variable counts.

This holds for MRG-006 to -008 and MRG-010 to -014, not for MRG-009 and not for the integer rules (measured by C1).

| Program | Result |
|---|---|
| `r = 1.0f; v_if (a < b) { r = r * c; } v_endif;` | keeps its `SFPMUL` |
| `r = 0.5f; v_if (a < b) { r = -r * c; } v_endif;` | `SFPMUL` mode 1 and no immediate |

```cpp MRG-105
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
vFloat r = c;
v_if (c < 0.0f) { r = a * b; r = r + c; } v_endif;
dst_reg[3] = r;
```
```asm
SFPLOAD L1, 0, 0, 7
SFPLOAD L2, 2, 0, 7
SFPLOAD L0, 4, 0, 7
SFPGT L9, L0, 0, 1
SFPMAD L0, L1, L2, L0, 0 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 6, 0, 7
```

*Source:* GCC file `gimple-rvtt-combine.cc`; the example. *Confidence:* measured.

### MRG-106 Order of work

| Step | Order |
|---|---|
| Blocks | each once, in breadth-first order from the entry |
| Instructions in a block | from first to last. The pass never goes back |
| Patterns | The current instruction is the *last* one of a pattern, so a pattern is found when its final instruction is reached |
| Rules at one instruction | in the order of their IDs. The first that fits is applied. Then the pass starts again with the first rule at the new instruction, until none fits |
| The merged instruction | takes the place of the last one. For the next instruction it is an operand |
| MRG-011 to MRG-014 | are only noted at this point and carried out at the very end (MRG-108) |

So rules chain: `-(x * y) - z` needs three.

**Chains change bits that no single rule seems to.** Every step is right by its own entry, and what counts is all of them together. `-1.0 * (x + x)` is first
a sign change (MRG-007), then a sum with both signs flipped (MRG-020).

| `-1.0 * (x + x)`, x = +0, or tiny and positive | Gives |
|---|---|
| the program as written | +0 |
| MRG-007 alone | -0 |
| the chain, -0 + -0 (FND-039) | -0 |

A model of the merged program must apply the rules in this order, not compare with one rule at a time.

```cpp MRG-106/times_minus_1
vFloat a = dst_reg[0];
dst_reg[1] = -1.0f * (a + a);
```
```asm
SFPLOAD L0, 0, 0, 7
SFPADD L0, L0, L0, 3
SFPSTORE L0, 2, 0, 7
```
```cpp MRG-106
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
dst_reg[3] = -(a * b) - c;
dst_reg[4] = -(c - a * b);
dst_reg[5] = -a + b * c;
```
```asm
SFPLOAD L2, 0, 0, 7
SFPLOAD L0, 2, 0, 7
SFPLOAD L1, 4, 0, 7
SFPMAD L3, L2, L0, L1, 3
SFPSTORE L3, 6, 0, 7
SFPMAD L3, L2, L0, L1, 2
SFPSTORE L3, 8, 0, 7
SFPMAD L0, L0, L1, L2, 2
SFPSTORE L0, 10, 0, 7
```

*Source:* GCC files `gimple-rvtt-combine.cc`, `rvtt.gc`; the examples; simulator runs of `checks/S2/sim/merge/106_times_minus_1_of_sum.cc`. *Confidence:* measured.

### MRG-107 Which operand is tried first

In a product or a sum, the inner result may be either operand. The first operand is tried first, then the second. This changes bits, so the order must be kept.

| `a * b + c * d` | What happens |
|---|---|
| normally | The *left* product is merged and the right one is rounded on its own |
| the left one cannot merge (MRG-103) | the right one is merged |

`first` and `second` refer to the builtin's operands, which SFPI passes in source order, with these exceptions:

| Source | Operands |
|---|---|
| `x - y` | `x + (-y)` |
| `k * x` and `k + x` with a scalar k | `x * k` and `x + k` |

```cpp MRG-107
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2], d = dst_reg[3];
dst_reg[4] = a * b + c * d;
vFloat p = a * c;
dst_reg[5] = p + b * d;
dst_reg[6] = p;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPLOAD L4, 4, 0, 7
SFPLOAD L3, 6, 0, 7
SFPMUL L2, L4, L3, 0
SFPMAD L2, L0, L1, L2, 0
SFPSTORE L2, 8, 0, 7
SFPMUL L0, L0, L4, 0
SFPMAD L1, L1, L3, L0, 0
SFPSTORE L1, 10, 0, 7
SFPSTORE L0, 12, 0, 7
```

*Source:* GCC file `gimple-rvtt-combine.cc`; SFPI `sfpi_funcs.h`; the example. *Confidence:* measured.

### MRG-108 Multiply-add wins over a short constant

`SFPMULI` and `SFPADDI` (MRG-011 to MRG-014) are formed last.

| Rule | Effect | Example |
|---|---|---|
| The product or sum has been merged into an `SFPMAD` by then | The note is void, and the constant stays a loaded register | `x * 0.5 + y` and `x * y + 0.5` are one `SFPMAD` each and never `SFPMULI` with `SFPADD` |
| The sign rules MRG-015, -016, -019 and -020 are the opposite | They do *not* apply to a product or sum that is noted for a short constant | `-x * 0.5` is `SFPMOV` with sign, then `SFPMULI` |

```cpp MRG-108
vFloat a = dst_reg[0], b = dst_reg[1];
dst_reg[1] = a * 0.5f + b;
dst_reg[2] = a * b + 0.5f;
dst_reg[3] = -a * 0.5f;
dst_reg[4] = -(a * 0.5f);
dst_reg[5] = -a + 0.5f;
dst_reg[6] = -(a + 0.5f);
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPLOADI L2, 16128, 0
SFPMAD L2, L0, L2, L1, 0
SFPSTORE L2, 2, 0, 7
SFPLOADI L2, 16128, 0
SFPMAD L1, L0, L1, L2, 0
SFPSTORE L1, 4, 0, 7
SFPMOV L1, L0, 1
SFPMULI L1, 16128, 0
SFPSTORE L1, 6, 0, 7
SFPMOV L1, L0, 2
SFPMULI L1, 16128, 0
SFPMOV L1, L1, 1
SFPSTORE L1, 8, 0, 7
SFPMOV L1, L0, 1
SFPADDI L1, 16128, 0
SFPSTORE L1, 10, 0, 7
SFPADDI L0, 16128, 0
SFPMOV L0, L0, 1
SFPSTORE L0, 12, 0, 7
```

*Source:* GCC files `gimple-rvtt-combine.cc`, `rvtt.gc`; the example. *Confidence:* measured.

### MRG-109 The register pressure hint

| Topic | Fact |
|---|---|
| What gives the hint | An object of SFPI's class `lreg_pressure` calls `__builtin_rvtt_lreg_pressure(1)` when created and `(0)` when it goes out of scope. The count of these follows the control flow |
| While the count is above 0 | a product or sum that is noted for a short constant does not merge into `SFPMAD` |
| Effect | It saves the register of the constant, and changes rounding |
| Products and sums without such a note | merge as always |

```cpp MRG-109
vFloat a = dst_reg[0], b = dst_reg[1];
{
  lreg_pressure high;
  dst_reg[1] = a * 0.5f + b;
  dst_reg[2] = a * b + 0.5f;
  dst_reg[3] = a * b + a;
}
dst_reg[4] = a * 0.5f + b;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPMOV L2, L0, 2
SFPMULI L2, 16128, 0
SFPADD L2, L2, L1, 0
SFPSTORE L2, 2, 0, 7
SFPMUL L2, L0, L1, 0
SFPADDI L2, 16128, 0
SFPSTORE L2, 4, 0, 7
SFPMAD L2, L0, L1, L0, 0
SFPSTORE L2, 6, 0, 7
SFPLOADI L2, 16128, 0
SFPMAD L0, L0, L2, L1, 0
SFPSTORE L0, 8, 0, 7
```

*Source:* GCC file `gimple-rvtt-combine.cc`; SFPI `sfpi.h`; the example. *Confidence:* measured.

### MRG-110 Switches

| Switch | Effect on the pass |
|---|---|
| `-O1`, `-O2`, `-O3`, `-Os` | It runs at all of them alike |
| `-ffp-contract=off` | It does not stop MRG-017: it concerns only C++ floating point, and these are builtins |
| `-mno-tt-tensix-optimize-combine` | is accepted and does nothing |
| `-fdisable-tree-rvtt_combine` | turns the whole pass off |

All switches are in [`passes/overview.md`](passes/overview.md).

```cpp MRG-110 -mno-tt-tensix-optimize-combine -ffp-contract=off
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
dst_reg[3] = a * b + c;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPLOAD L2, 4, 0, 7
SFPMAD L0, L0, L1, L2, 0
SFPSTORE L0, 6, 0, 7
```
```cpp MRG-110/O1 -O1
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
dst_reg[3] = a * b + c;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPLOAD L2, 4, 0, 7
SFPMAD L0, L0, L1, L2, 0
SFPSTORE L0, 6, 0, 7
```
```cpp MRG-110/off -fdisable-tree-rvtt_combine
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
dst_reg[3] = a * b + c;
dst_reg[4] = a * 0.5f;
```
```asm
SFPLOAD L1, 0, 0, 7
SFPLOAD L0, 2, 0, 7
SFPLOAD L2, 4, 0, 7
SFPMUL L0, L1, L0, 0
SFPADD L0, L0, L2, 0
SFPSTORE L0, 6, 0, 7
SFPLOADI L0, 16128, 0
SFPMUL L1, L1, L0, 0
SFPSTORE L1, 8, 0, 7
```

*Source:* GCC files `gimple-rvtt-combine.cc`, `../riscv.opt`; the examples. *Confidence:* measured.

## The rules

### MRG-001 Integer addition of 0

`SFPIADD` with immediate 0 that does not set the mask gives its input.

```cpp MRG-001
vInt a = dst_reg[0];
dst_reg[1] = a + 0;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPSTORE L0, 2, 4, 7
```

*Source:* GCC file `rvtt.gc`; the example. *Confidence:* measured.

### MRG-002 Double bit inversion

`SFPNOT` of `SFPNOT` gives the original. The inner result may have other uses.

```cpp MRG-002
vInt a = dst_reg[0], n = ~a;
dst_reg[1] = ~n;
dst_reg[2] = n;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPNOT L1, L0
SFPSTORE L0, 2, 4, 7
SFPSTORE L1, 4, 4, 7
```

*Source:* GCC file `rvtt.gc`; the example. *Confidence:* measured.

### MRG-003 Double sign change

`SFPMOV` mode 1 of `SFPMOV` mode 1 gives the original. The inner result may have other uses.

```cpp MRG-003
vFloat a = dst_reg[0], n = -a;
dst_reg[1] = -n;
dst_reg[2] = n;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPMOV L1, L0, 1
SFPSTORE L0, 2, 0, 7
SFPSTORE L1, 4, 0, 7
```

*Source:* GCC file `rvtt.gc`; the example. *Confidence:* measured.

### MRG-004 Sign change of zero

`SFPMOV` mode 1 of `L9` gives `L9`. Only when signed zeros do not count. tt-metal passes `-fsigned-zeros`, so the first form below is what it gets.

```cpp MRG-004
vFloat z = 0.0f;
dst_reg[1] = -z;
```
```asm
SFPMOV L0, L9, 1
SFPSTORE L0, 2, 0, 7
```
```cpp MRG-004/applies -ffast-math
vFloat z = 0.0f;
dst_reg[1] = -z;
```
```asm
SFPSTORE L9, 2, 0, 7
```

*Source:* GCC file `rvtt.gc`; the example. *Confidence:* measured.

### MRG-005 Sign change of 1.0 and -1.0

| | GCC | LLVM |
|---|---|---|
| `-(1.0)` | `L11`. It trusts that `L11` still holds -1.0, but a program can change it (FND-058) | keeps the change of sign on purpose, `SFPMOV` mode 1 of `L10` |
| `-(-1.0)` | `L10` | `L10` |

As an operand of a sum or a product LLVM's change of sign becomes a sign bit (MRG-015, MRG-016, MRG-021) and costs nothing.

```cpp MRG-005
vFloat o = 1.0f, m = -1.0f;
dst_reg[1] = -o;
dst_reg[2] = -m;
```
```asm
SFPSTORE L11, 2, 0, 7
SFPSTORE L10, 4, 0, 7
```

*Source:* GCC file `rvtt.gc`; the example. *Confidence:* measured.

### MRG-006 Times 1.0

`SFPMUL` mode 0 with `L10` as either operand gives the other operand (not if that 1.0 is also the old value, MRG-105).

A real multiplication would turn -0 and all values below 2^-126 into +0, and every NaN into the standard one. The merged form keeps them.

```cpp MRG-006
vFloat a = dst_reg[0], one = 1.0f;
dst_reg[1] = a * 1.0f;
dst_reg[2] = one * a;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPSTORE L0, 2, 0, 7
SFPSTORE L0, 4, 0, 7
```

*Source:* GCC file `rvtt.gc`; the example; simulator runs of `checks/S2/sim/merge/006_times_1.cc` by `sim.py` and `merge_values.py`. *Confidence:* measured.

### MRG-007 Times -1.0

`SFPMUL` mode 0 of x and -1.0 becomes `SFPMOV` mode 1.

| -1.0 is | GCC | LLVM |
|---|---|---|
| a loaded one or `-(1.0)` | merges | merges |
| `L11` | merges too | does not on purpose, because `L11` is what the program has put there (FND-058): a zero, a tiny value and a NaN then have the bits of the multiplication |

Merged, the sign of every value changes, zeros, tiny values and NaN included:

| x | multiplied | merged |
|---|---|---|
| +0 | +0 | -0 |
| -0 | +0 | +0 |
| below 2^-126, with sign s | +0 | the same value, with the other sign |
| NaN | the standard NaN | the same NaN, with the other sign |

```cpp MRG-007
vFloat a = dst_reg[0];
dst_reg[1] = a * -1.0f;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPMOV L0, L0, 1
SFPSTORE L0, 2, 0, 7
```

| With the headers of SFPI 7.67.0 | Fact |
|---|---|
| GCC 7.67.0, the compiler of Inkling and Qwen | does not have this rule: it multiplies (T1) |
| LLVM | applies it with those headers too, by a decision of the integrator |
| Why that is allowed | None of the 5,655 compute programs of the two models multiplies by -1.0, 1,221 multiply at all |
| A new kernel with `x * -1.0f` | gives other bits there for zeros, tiny values and NaN than the model's own compiler |

*Source:* GCC file `rvtt.gc`; the example; simulator runs of `checks/S2/sim/merge/007_times_minus_1.cc` by `sim.py` and `merge_values.py`. *Confidence:* measured.

### MRG-008 -1.0 times -1.0

A loaded -1.0, or `-(1.0)`, times itself gives `L10`. GCC does it with `L11` too, LLVM does not on purpose (FND-058). MRG-007 does not match here, because its x would be the constant itself.

```cpp MRG-008
vFloat m = -1.0f;
dst_reg[1] = m * m;
```
```asm
SFPSTORE L10, 2, 0, 7
```

*Source:* GCC file `rvtt.gc`; the example. *Confidence:* measured.

### MRG-009 Times 0.0

`SFPMUL` mode 0 with `L9` gives `L9`. Only with `-ffinite-math-only`. tt-metal passes `-fno-finite-math-only`.

```cpp MRG-009
vFloat a = dst_reg[0];
dst_reg[1] = a * 0.0f;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPMUL L0, L0, L9, 0
SFPSTORE L0, 2, 0, 7
```
```cpp MRG-009/applies -ffinite-math-only
vFloat a = dst_reg[0];
dst_reg[1] = a * 0.0f;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPSTORE L9, 2, 0, 7
```

*Source:* GCC file `rvtt.gc`; the example. *Confidence:* measured.

### MRG-010 Plus 0.0

`SFPADD` mode 0 with `L9` gives the other operand. Only when signed zeros do not count.

```cpp MRG-010
vFloat a = dst_reg[0];
dst_reg[1] = a + 0.0f;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPADD L0, L0, L9, 0
SFPSTORE L0, 2, 0, 7
```
```cpp MRG-010/applies -ffast-math
vFloat a = dst_reg[0];
dst_reg[1] = a + 0.0f;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPSTORE L0, 2, 0, 7
```

*Source:* GCC file `rvtt.gc`; the example. *Confidence:* measured.

### MRG-011 Times a negated short constant

`x * -(k)` where k was loaded by one `SFPLOADI` mode 0 (a constant whose low 16 bits are 0), the product has mode 0 and k is known at compile time: `SFPMULI` with the sign of k flipped.

```cpp MRG-011
vFloat a = dst_reg[0], k = 0.375f;
dst_reg[1] = a * -k;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPMULI L0, 48832, 0
SFPSTORE L0, 2, 0, 7
```

*Source:* GCC file `rvtt.gc`; the example; simulator run `checks/S2/sim/merge/011_muli_negated.cc`. *Confidence:* measured.

### MRG-012 Times a short constant

`x * k` with k as in MRG-011 becomes `SFPMULI`. The immediate is the high 16 bits of k. `SFPMULI` overwrites x, so a copy is made if x is still needed.

| Constant | Counts |
|---|---|
| loaded in another way: two-part loads, `SFPLOADI` mode 1, constant registers | no |
| known only at run time | only if every use of it is turned into `SFPMULI`, or every use into `SFPADDI`. The instruction is then built at run time |

Whether or not that happens in the end, a k known only at run time keeps the rules for signs away as a known one does (MRG-108).

```cpp MRG-012
vFloat a = dst_reg[0];
dst_reg[1] = a * 0.5f;
dst_reg[2] = a * 0.1f;
dst_reg[3] = a * 1.001953125f;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPMOV L1, L0, 2
SFPMULI L1, 16128, 0
SFPSTORE L1, 2, 0, 7
SFPLOADI L1, 52429, 2
SFPLOADI L1, 15820, 8 # LV:L1
SFPMUL L1, L0, L1, 0
SFPSTORE L1, 4, 0, 7
SFPLOADI L1, 15362, 1
SFPMUL L0, L0, L1, 0
SFPSTORE L0, 6, 0, 7
```
```cpp MRG-012/run-time
void f(int x, int y) {
  vFloat a = dst_reg[0], b = dst_reg[1], k = sFloat16b(x), m = sFloat16b(y);
  dst_reg[2] = a * k;
  dst_reg[3] = b * k;
  dst_reg[4] = a * m;
  dst_reg[5] = b + m;
}
```
```asm
SFPLOAD L1, 0, 0, 7
SFPLOAD L0, 2, 0, 7
slli a0,a0,16
zext.h a1,a1
li a5, 1946157104 # 1:74000030
srli a0,a0,8
add a0,a0,a5
li a5, 1897922560 # 2:71200000
add a1,a1,a5
lui a5,%hi(__instrn_buffer)
addi a5,a5,%lo(__instrn_buffer)
sw a1, 0(a5) # 2:SFPLOADI L2, -, 0
SFPMOV L3, L1, 2
sw a0, 0(a5) # 1:SFPMULI L3, -, 0
SFPSTORE L3, 4, 0, 7
SFPMOV L3, L0, 2
sw a0, 0(a5) # 1:SFPMULI L3, -, 0
SFPSTORE L3, 6, 0, 7
SFPMUL L1, L1, L2, 0
SFPSTORE L1, 8, 0, 7
SFPADD L0, L0, L2, 0
SFPSTORE L0, 10, 0, 7
```

*Source:* GCC file `rvtt.gc`; the example; simulator run `checks/S2/sim/merge/012_muli.cc`. *Confidence:* measured.

### MRG-013 Plus a negated short constant

As MRG-011, for a sum of mode 0 and `SFPADDI`.

```cpp MRG-013
vFloat a = dst_reg[0], k = 0.375f;
dst_reg[1] = a + -k;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPADDI L0, 48832, 0
SFPSTORE L0, 2, 0, 7
```

*Source:* GCC file `rvtt.gc`; the example; simulator run `checks/S2/sim/merge/013_addi_negated.cc`. *Confidence:* measured.

### MRG-014 Plus a short constant

As MRG-012, for a sum of mode 0 and `SFPADDI`.

```cpp MRG-014
vFloat a = dst_reg[0];
dst_reg[1] = a + 0.5f;
dst_reg[2] = a - 0.5f;
dst_reg[3] = a - 1.0f;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPMOV L1, L0, 2
SFPADDI L1, 16128, 0
SFPSTORE L1, 2, 0, 7
SFPMOV L1, L0, 2
SFPADDI L1, 48896, 0
SFPSTORE L1, 4, 0, 7
SFPADD L0, L0, L11, 0
SFPSTORE L0, 6, 0, 7
```

*Source:* GCC file `rvtt.gc`; the example; simulator run `checks/S2/sim/merge/014_addi.cc`. *Confidence:* measured.

### MRG-015 Product with a negated operand

`(-x) * y` or `y * (-x)`: the product of x and y with sign bit 0 flipped. Not if the product is noted for `SFPMULI` (MRG-108).

```cpp MRG-015
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
dst_reg[3] = -a * b;
dst_reg[4] = -a * -b;
```
```asm
SFPLOAD L1, 0, 0, 7
SFPLOAD L0, 2, 0, 7
SFPLOAD L2, 4, 0, 7
SFPMUL L2, L1, L0, 1
SFPSTORE L2, 6, 0, 7
SFPMUL L0, L0, L1, 0
SFPSTORE L0, 8, 0, 7
```

*Source:* GCC file `rvtt.gc`; the example; simulator run `checks/S2/sim/merge/015_neg_mul.cc`. *Confidence:* measured.

### MRG-016 Sum with a negated operand

`(-x) + y` or `y + (-x)`: the sum with x first, y second, and the sign bit of x flipped. If x was the second operand, the two sign bits the sum already had trade places first.

Not if the sum is noted for `SFPADDI` (MRG-108). `a - b` is of this form and becomes `SFPADD b, a, 1`.

```cpp MRG-016
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
dst_reg[3] = a - b;
dst_reg[4] = -a + b;
dst_reg[5] = -a - b;
```
```asm
SFPLOAD L1, 0, 0, 7
SFPLOAD L0, 2, 0, 7
SFPLOAD L2, 4, 0, 7
SFPADD L2, L0, L1, 1
SFPSTORE L2, 6, 0, 7
SFPADD L2, L1, L0, 1
SFPSTORE L2, 8, 0, 7
SFPADD L0, L0, L1, 3
SFPSTORE L0, 10, 0, 7
```

*Source:* GCC file `rvtt.gc`; the example; simulator run `checks/S2/sim/merge/016_neg_add.cc`. *Confidence:* measured.

### MRG-017 Multiply-add

`x * y + z` or `z + x * y`: `SFPMAD x, y, z`.

| Bit of its mode | Is |
|---|---|
| 0 | bit 0 of the product, flipped if the sum negated the product |
| 1 | the sum's sign bit for z |

The bits differ in four ways. The last three are all because the product never exists on its own:

| Difference | Merged | Separately |
|---|---|---|
| Rounding | rounded differently by the chip, in the last bit of about 5% of the lanes in our runs | |
| Sign of zero | a product of -0 plus z = -0 is -0 | the product is +0, and the sum too |
| Overflow | a product beyond the range, plus an infinity of the other sign, is that infinity | infinity minus infinity, a NaN |
| Underflow | a product below 2^-126 is still added | it is 0. `2^-126 * 1.5 * 0.5 + 2^-126 * 1.5` differs by a third |

```cpp MRG-017
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
dst_reg[3] = a * b + c;
dst_reg[4] = c + a * b;
dst_reg[5] = c - a * b;
dst_reg[6] = a * b - c;
dst_reg[7] = a * a + a;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPLOAD L2, 4, 0, 7
SFPMAD L3, L0, L1, L2, 0
SFPSTORE L3, 6, 0, 7
SFPMAD L3, L0, L1, L2, 0
SFPSTORE L3, 8, 0, 7
SFPMAD L3, L0, L1, L2, 1
SFPSTORE L3, 10, 0, 7
SFPMAD L1, L0, L1, L2, 2
SFPSTORE L1, 12, 0, 7
SFPMAD L0, L0, L0, L0, 0
SFPSTORE L0, 14, 0, 7
```

*Source:* GCC file `rvtt.gc`; the example; simulator runs of `checks/S2/sim/merge/017_mul_add.cc` by `sim.py` and `merge_values.py`. *Confidence:* measured.

### MRG-018 Multiply-add with a negated product

`-(x * y) + z` where the sign change is a separate `SFPMOV`. The result is as MRG-017 with bit 0 flipped. The bits differ in the same ways. It is needed only where MRG-019 did not apply first, that is, for a product noted for a short constant.

```cpp MRG-018
vFloat a = dst_reg[0], b = dst_reg[1];
dst_reg[2] = -(a * 0.5f) + b;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L2, 2, 0, 7
SFPLOADI L1, 16128, 0
SFPMAD L0, L0, L1, L2, 1
SFPSTORE L0, 4, 0, 7
```

*Source:* GCC file `rvtt.gc`; the example; simulator runs of `checks/S2/sim/merge/018_neg_mul_add.cc` by `sim.py` and `merge_values.py`. *Confidence:* measured.

### MRG-019 Negated product

`-(x * y)`: the product with bit 0 flipped. Not if it is noted for `SFPMULI`.

| Result | Merged | With a separate sign change |
|---|---|---|
| zero | +0, whatever the sign bits | -0 |
| NaN | the standard NaN, whatever the sign bits | a NaN with the sign set |
| flushed from the range 2^-127 to 2^-126 | the same both ways | the same both ways |

```cpp MRG-019
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
dst_reg[3] = -(a * b);
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPLOAD L2, 4, 0, 7
SFPMUL L0, L0, L1, 1
SFPSTORE L0, 6, 0, 7
```

*Source:* GCC file `rvtt.gc`; the example; simulator runs of `checks/S2/sim/merge/019_neg_of_mul.cc` by `sim.py` and `merge_values.py`. *Confidence:* measured.

### MRG-020 Negated sum

`-(x + y)`: the sum with both sign bits flipped. Not if it is noted for `SFPADDI`. `-(x - x)` gives +0 merged and -0 otherwise. NaN as in MRG-019.

```cpp MRG-020
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
dst_reg[3] = -(a + b);
dst_reg[4] = -(a - b);
```
```asm
SFPLOAD L1, 0, 0, 7
SFPLOAD L0, 2, 0, 7
SFPLOAD L2, 4, 0, 7
SFPADD L2, L1, L0, 3
SFPSTORE L2, 6, 0, 7
SFPADD L0, L0, L1, 2
SFPSTORE L0, 8, 0, 7
```

*Source:* GCC file `rvtt.gc`; the example; simulator runs of `checks/S2/sim/merge/020_neg_of_add.cc` by `sim.py` and `merge_values.py`. *Confidence:* measured.

### MRG-021 Multiply-add with a negated factor

`SFPMAD` with `-x` as either factor: bit 0 flipped. From SFPI code MRG-015 usually comes first, so the example uses the builtin.

```cpp MRG-021
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
vFloat n = -a;
vFloat r = __builtin_rvtt_sfpmad(b.get(), n.get(), c.get(), 0);
dst_reg[3] = r;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPLOAD L2, 4, 0, 7
SFPMAD L0, L0, L1, L2, 1
SFPSTORE L0, 6, 0, 7
```

*Source:* GCC file `rvtt.gc`; the example; simulator run `checks/S2/sim/merge/021_neg_in_mad.cc`. *Confidence:* measured.

### MRG-022 Multiply-add with a negated summand

`SFPMAD` with `-z` as the summand: bit 1 flipped. From SFPI code MRG-016 usually comes first.

```cpp MRG-022
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
vFloat n = -c;
vFloat r = __builtin_rvtt_sfpmad(a.get(), b.get(), n.get(), 0);
dst_reg[3] = r;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPLOAD L2, 4, 0, 7
SFPMAD L0, L0, L1, L2, 2
SFPSTORE L0, 6, 0, 7
```

*Source:* GCC file `rvtt.gc`; the example; simulator run `checks/S2/sim/merge/022_mad_minus_c.cc`. *Confidence:* measured.

### MRG-023 Negated multiply-add

`-(x * y + z)`: both bits flipped. Differs for zero and NaN as MRG-020.

```cpp MRG-023
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
dst_reg[3] = -(a * b + c);
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPLOAD L2, 4, 0, 7
SFPMAD L0, L0, L1, L2, 3
SFPSTORE L0, 6, 0, 7
```

*Source:* GCC file `rvtt.gc`; the example; simulator runs of `checks/S2/sim/merge/023_neg_of_mad.cc` by `sim.py` and `merge_values.py`. *Confidence:* measured.

### MRG-024 Equality of two vectors

`d = x - y` by `SFPIADD` that does not set the mask, then `SFPSETCC d, 0, 6`: `SFPLE y, x, 0, 1`, then `SFPLE x, y, 0, 1`.

d must have no other use and must not keep old lanes. There is no such rule for "not equal", nor for a subtraction with an immediate.

```cpp MRG-024
vInt a = dst_reg[0], b = dst_reg[1], r = 0;
v_if (a == b) { r = 1; } v_endif;
v_if (a != b) { r = 2; } v_endif;
vInt d = a - b;
v_if (d == 0) { r = d; } v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L2, 0, 4, 7
SFPLOAD L0, 2, 4, 7
SFPLE L0, L2, 0, 1
SFPLE L2, L0, 0, 1
SFPMOV L1, L9, 2
SFPLOADI L1, 1, 2 # LV:L1
SFPENCC 3, 10
SFPMOV L3, L0, 2
SFPIADD L3, L2, 0, 6
SFPSETCC L3, 0, 2
SFPLOADI L1, 2, 2 # LV:L1
SFPENCC 3, 10
SFPIADD L0, L2, 0, 6
SFPSETCC L0, 0, 6
SFPMOV L1, L0, 0 # LV:L1
SFPENCC 3, 10
SFPSTORE L1, 4, 4, 7
```

*Source:* GCC file `rvtt.gc`; the example; simulator run `checks/S2/sim/merge/024_equal.cc`. *Confidence:* measured.

### MRG-025 Sign of an addition with an immediate

`d = x + k` by `SFPIADD` with immediate, mask not set, then `SFPSETCC d, 0, 0` or `SFPSETCC d, 0, 4`: the addition sets the mask itself, with mode 1 or 9, at the place of the `SFPSETCC`.

| Other use of d | |
|---|---|
| behind the `SFPSETCC` | allowed. It gets the value from the new place |
| between the two | prevents the merge |

```cpp MRG-025
vInt a = dst_reg[0], r = 0, d = a + 5;
v_if (d < 0) { r = d; } v_endif;
dst_reg[1] = r;
vInt e = a - 9;
v_if (e >= 0) { r = 7; } v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L1, 0, 4, 7
SFPIADD L2, L1, 5, 1
SFPMOV L0, L9, 2
SFPMOV L0, L2, 0 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 2, 4, 7
SFPIADD L1, L1, -9, 9
SFPLOADI L0, 7, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```

*Source:* GCC file `rvtt.gc`; the example; simulator run `checks/S2/sim/merge/025_add_sign.cc`. *Confidence:* measured.

### MRG-026 Sign of an exponent

`e = SFPEXEXP x` in mode 0 or 1, then `SFPSETCC e, 0, 0` or `SFPSETCC e, 0, 4`: `SFPEXEXP` with mode bit 1 set, and bit 3 as well for "not negative". e may have other uses.

```cpp MRG-026
vFloat a = dst_reg[0];
vInt r = 0, e = exexp(a);
v_if (e < 0) { r = 1; } v_endif;
v_if (exexp(a) >= 0) { r = e; } v_endif;
dst_reg[1] = r;
```
```asm
SFPLOAD L1, 0, 0, 7
SFPEXEXP L2, L1, 2
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPENCC 3, 10
SFPEXEXP L1, L1, 10
SFPMOV L0, L2, 0 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 2, 4, 7
```

*Source:* GCC file `rvtt.gc`; the example; simulator run `checks/S2/sim/merge/026_exponent_sign.cc`. *Confidence:* measured.

### MRG-027 A loaded -1.0 in a sum

| | GCC | LLVM |
|---|---|---|
| A loaded -1.0 | is taken from `L11` wherever it stands (PAS-immload_shorten_2), so it costs neither a load nor a register | does not come from `L11`, because a program can change it (FND-058) |
| In `SFPADD` and `SFPMAD` | the same | LLVM takes `L10`, which is always 1.0, and flips the sign bit |
| Elsewhere | the same | stays a load |

| LLVM's rule | |
|---|---|
| Bit 1 | for the last summand |
| Bit 0 | for the first summand of `SFPADD` and for a factor of `SFPMAD` |
| Also for | every loaded constant whose negative is in `L8`, `L9` or `L10`, -0.0 for example, and a `-(1.0)` that MRG-016, -021 and -022 leave because it has other uses |
| Order | after all other rules, and after the immediates (MRG-108) |
| Not meant | a plain product with -1.0: that is MRG-007, and other bits |

No bit changes, so it needs no permission to merge (ADR-014):

| Operand | Why |
|---|---|
| any | The hardware flips the bit of an operand before it calculates (SFPMAD.md, functional model). So `L10` with bit 1 *is* -1.0 |
| a factor | `MAD` uses the signs of the two factors only as `(a ^ b) >> 31`, and its tests for zero, denormal, infinity and NaN leave the sign out (VectorUnitMAD.md). So it does not matter which of the two has it |

| How often | |
|---|---|
| V5 | one of the 10,988 programs, `recursive_tbd`'s math program, eight times and always -0.0 (counted) |
| Kernel library | `Cos` with 32-bit `Dst` needs it: nine values are alive there, and with -1.0 in a register LLVM refuses the program |

```cpp MRG-027
vFloat a = dst_reg[0], b = dst_reg[1];
dst_reg[2] = a * b + -1.0f;
dst_reg[3] = a + -1.0f;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPMAD L1, L0, L1, L11, 0
SFPSTORE L1, 4, 0, 7
SFPADD L0, L0, L11, 0
SFPSTORE L0, 6, 0, 7
```
LLVM: `SFPMAD L1, L0, L1, L10, 2` and `SFPADD L0, L0, L10, 2`.

*Source:* the example, for GCC; `checks/C1/minus_one.py`, on the simulator, for the bits. *Confidence:* measured.

## What GCC does not merge

Checked with the binary, so that nobody adds it by mistake:

| Not merged | |
|---|---|
| Floats | a product with a product, two sums, `x + x` |
| Integers | additions with each other, shifts with each other, bit operations with constants |
| General optimisation | GCC's general optimisers do not look into these builtins at all: equal calculations are not shared, and `x * y` in a loop is not moved out |

### MRG-120 No general optimisation of vector code

```cpp MRG-120
extern int n;
void f() {
  vFloat a = dst_reg[0], b = dst_reg[1];
  vInt i = dst_reg[2];
  dst_reg[3] = a * b;
  dst_reg[4] = a * b;
  dst_reg[5] = (a + b) + a;
  dst_reg[6] = (i + 3) + 4;
  dst_reg[8] = (i << 2) << 3;
  dst_reg[9] = (i & 12) & 4;
  for (int k = 0; k < n; k++) { dst_reg[7] = a * a; }
}
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L2, 2, 0, 7
SFPLOAD L1, 4, 4, 7
SFPMUL L3, L0, L2, 0
SFPSTORE L3, 6, 0, 7
SFPMUL L3, L0, L2, 0
SFPSTORE L3, 8, 0, 7
SFPADD L2, L0, L2, 0
SFPADD L2, L2, L0, 0
SFPSTORE L2, 10, 0, 7
SFPIADD L2, L1, 3, 5
SFPIADD L2, L2, 4, 5
SFPSTORE L2, 12, 4, 7
SFPSHFT L2, L1, 2, 7
SFPSHFT L2, L2, 3, 7
SFPSTORE L2, 16, 4, 7
SFPLOADI L2, 12, 2
SFPAND L1, L1, L2, 1
SFPLOADI L2, 4, 2
SFPAND L1, L1, L2, 1
SFPSTORE L1, 18, 4, 7
lui a5,%hi(n)
lw a4,%lo(n)(a5)
ble a4,zero,.L1
li a5,0
.L2:
SFPMUL L1, L0, L0, 0
SFPSTORE L1, 14, 0, 7
addi a5,a5,1
bne a5,a4,.L2
.L1:
```

*Source:* the example. *Confidence:* measured.
