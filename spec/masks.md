# Lane masks in GCC

How Tenstorrent's GCC (SFPI 7.94.0, GCC 15.1.0, commit `386042cb60bc`) turns `v_if` and friends into mask instructions for
Blackhole, which old lane values it keeps, and which lanes end up undefined. Written for someone who cannot see GCC's source.

| About this page | |
|---|---|
| Rules | One rule per ID. IDs never change. A rule states its source and its confidence |
| Confidence | `documented`, `measured` (seen in the output of the GCC binary, or on the simulator where it says so) or `inferred` |
| "GCC file" | names the source file at that commit, in `gcc/config/riscv/tt/` |
| "SFPI" | means the headers of 7.94.0 |
| Examples | Every one was written for this project. `./dev.sh S2 check` compiles each again and compares the output |
| Flags of the examples | `-mcpu=tt-bh-tensix -O2 -ffast-math -fno-finite-math-only -fsigned-zeros -fno-associative-math`, as tt-metal passes, unless the example names others |
| `dst_reg[i]` | is row pair `2*i` of the `Dst` register |

## Reading GCC's assembly

| Text | Meaning |
|---|---|
| `L0` to `L7` | The 8 vector registers |
| `L9`, `L10`, `L11` | Constant registers 0, 1.0 and -1.0. `L11` is programmable. GCC takes it to hold -1.0, LLVM does not (FND-058). |
| `# LV:L0` | The instruction must keep the old value of `L0` in lanes that are off. GCC's allocator tied the old value to `L0`. Without the comment nobody needs those lanes. The encoding is the same either way. |
| `SFPGT d, c, 0, 1` | Mask becomes `d > c` in the lanes that are on. `d` is the *first* operand. `d` is not written with mode 1. |
| `SFPLE d, c, 0, 1` | The same for `d <= c`. |
| `SFPSETCC r, 0, m` | Mask becomes `r < 0` (m=0), `r != 0` (2), `r >= 0` (4) or `r == 0` (6), on the 32 bits as an integer. |
| `SFPIADD d, c, 0, m` | `d = c + d`, or `c - d` when bit 1 of m is set. m bits 2 and 3 clear: the mask becomes `result < 0`. Bit 3 set: `result >= 0`. Bit 2 set: mask unchanged. |
| `SFPIADD d, c, imm, m` | m has bit 0 set: `d = c + imm`. Mask bits as above, so 1 is `< 0`, 9 is `>= 0`, 5 leaves the mask. |
| `SFPMOV d, s, 2` | Copies *all* lanes, whatever the mask. Every copy made by the register allocator is this form. |
| `SFPMOV d, s, 0` | Copies only the lanes that are on. |
| `SFPENCC 3, 10` | All lanes on. |
| `SFPLOAD d, 2*i, f, 7` | Loads `dst_reg[i]`. The format f is 0 for `vFloat` and 4 for the integer types. `SFPSTORE s, 2*i, f, 7` stores. |
| `SFPLOADI d, n, 0` | Loads a constant: n is the high half of a float (16256 is 1.0, 16384 is 2.0). |
| `SFPLOADI d, n, 2` | n is a 16-bit unsigned integer. |
| `SFPLOADI d, n, 4` | The same n is sign extended, so 63488 is -2048. |
| `SFPLOADI d, n, 2`, then `SFPLOADI d, n, 8` | Other constants take two, first the low half, then the high half. The second one carries an `LV` mark, because it keeps the low half. |
| `SFPMUL d, a, b, 0` | `d = a * b`, floats. |

The vector instructions stand in the order of the source, with these exceptions:

| Instruction | Place |
|---|---|
| The load of a constant | just before its first use, also in a loop |
| `SFPMOV r, L9, 2` for a variable that starts as 0 | can come later, just before the first instruction that changes r |
| Two instructions that a rule of [`merging.md`](merging.md) joins, such as a product and a sum | one instruction |

There are no wait instructions in these examples.

## The model

### MSK-001 State

Each lane has one mask bit and a stack of 8 saved mask bits. A lane is on when its bit is set. Every vector instruction writes only
the lanes that are on, except `SFPMOV` with mode 2 and the cross-lane and configuration instructions listed in the instruction table.

| Instruction | Effect in every lane |
|---|---|
| Compare (`SFPSETCC`, `SFPGT`, `SFPLE`, `SFPIADD`, `SFPEXEXP`, `SFPLZ` in a mask-setting mode) | If the lane is on: bit = result of the compare. If it is off: it stays off. So a compare can only turn lanes off. |
| `SFPPUSHC 0` | Push the bit. |
| `SFPPOPC 0` | Bit = popped value. |
| `SFPCOMPC` | Bit = top of stack AND NOT bit. With an empty stack the top counts as 1. The stack does not change. |
| `SFPENCC 3, 10` | Bit = 1. The stack does not change. |

*Source:* instruction documents, `TensixCoprocessor/VectorUnit.md`, "Lane Predication Masks", and the pages of the instructions named.
*Confidence:* documented. Example: none. The simulator runs behind the other rules depend on it.

### MSK-002 Entry and exit of a function

A function that uses conditions assumes all lanes on and an empty stack when it starts, and leaves the same state. GCC neither
saves nor checks the caller's mask. See MSK-062 for a call made inside a condition.

"All lanes on" includes `ROW_MASK` = 0. That is a field of `LaneConfig`, which `SFPCONFIG` 15 writes and which holds lanes off whatever `SFPENCC` does.

LLVM and GCC assume that a function finds and leaves it 0, and neither reports a function that calls another one or returns with it set.

That tt-metal keeps to it is measured only for V5: all 1,370 programs with vector code contain
`SFPCONFIG 15, 0, 1`, and none of the 10,988 sets the field (B4, LLVM 4f7c0da7e).

*Source:* `VectorUnit.md` (`IsLaneEnabled`), `SFPCONFIG.md` (`LaneConfig`), `SFPENCC.md`. *Confidence:* documented; the assumption about callers is inferred.

```cpp MSK-002
vInt a = dst_reg[0];
v_if (a < 0) { dst_reg[1] = a; } v_endif;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPSETCC L0, 0, 0
SFPSTORE L0, 2, 4, 7
SFPENCC 3, 10
```

*Source:* GCC file `gimple-rvtt-cc.cc`; the example. *Confidence:* measured.

## From macros to mask builtins

The macros of `sfpi.h` make builtin calls. `pushc`, `compc` and `popc` below are `__builtin_rvtt_sfppushc(0)`, `sfpcompc()` and
`sfppopc(0)`.

The boolean expression is a tree of `sfpxcmp` and `sfpxlogic` calls, joined to its `v_if` by `sfpxpred` and `sfpxcond`.
GCC's pass `rvtt_vif` replaces the tree by real compares (MSK-020 to MSK-033). `sfpxpred` and `sfpxcond` disappear.

### MSK-010 `v_if (x) { body }`

`pushc`, compares for `x`, body.

```cpp MSK-010 out=tree:rvtt_vif
vInt a = dst_reg[0], r = 0;
v_if (a < 0) { r = 1; } v_endif;
dst_reg[1] = r;
```
```text
<bb 2>:
_13 = sfpload (0B, 0, 0, 0, 4, 7);
_12 = sfpreadlreg (9);
sfppushc (0);
_11 = sfpxpred (21, 0);
_10 = sfpreadlreg (9);
sfpsetcc (_13, 0);
_5 = sfpxcond (0, _11, 0);
_4 = sfploadi (0B, 1, 0, 0, 2);
_3 = sfpassign_lv (_12, _4);
sfpxpred (16, _5);
sfppopc (0);
sfpstore (0B, _3, 2, 0, 0, 4, 7);
```

*Source:* SFPI `sfpi.h`, `sfpi_funcs.h`; the example. *Confidence:* measured.

### MSK-011 `v_elseif (x) { body }`

`compc`, `pushc`, compares for `x`, body. The chain therefore goes one level deeper on the stack with each `v_elseif`.

```cpp MSK-011
vInt a = dst_reg[0], r = 100;
v_if (a == 0) { r = 7; } v_elseif (a < 5) { r = 1; } v_elseif (a < 9) { r = 2; } v_else { r = 50; } v_endif;
dst_reg[1] = r;
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOADI L0, 100, 2
SFPSETCC L1, 0, 6
SFPLOADI L0, 7, 2 # LV:L0
SFPCOMPC
SFPPUSHC 0
SFPIADD L2, L1, -5, 1
SFPLOADI L0, 1, 2 # LV:L0
SFPCOMPC
SFPPUSHC 0
SFPIADD L1, L1, -9, 1
SFPLOADI L0, 2, 2 # LV:L0
SFPCOMPC
SFPLOADI L0, 50, 2 # LV:L0
SFPPOPC 0
SFPPOPC 0
SFPENCC 3, 10
SFPSTORE L0, 2, 4, 7
```

*Source:* SFPI `sfpi.h`, `sfpi_funcs.h`; the example. *Confidence:* measured.

### MSK-012 `v_else { body }`

`compc`, body. No push. The lanes that are on are those that were on at the innermost `pushc` of this chain and are off now.

```cpp MSK-012
vInt a = dst_reg[0], r = 0;
v_if (a < 0) { r = 1; } v_else { r = 2; } v_endif;
dst_reg[1] = r;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPSETCC L0, 0, 0
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPCOMPC
SFPLOADI L0, 2, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 2, 4, 7
```

*Source:* SFPI `sfpi.h`, `sfpi_funcs.h`; the example. *Confidence:* measured.

### MSK-013 `v_endif` and `v_endblock`

One `popc` for each `pushc` of the chain: 1 plus the number of `v_elseif`. The headers write this as a loop over a counter that GCC must
unroll completely. See MSK-064 for what happens when it does not.

```cpp MSK-013 -fdisable-tree-rvtt_cc
vInt a = dst_reg[0], r = 0;
v_if (a < 0) { r = 1; } v_elseif (a < 5) { r = 2; } v_endif;
dst_reg[1] = r;
```
```asm
SFPLOAD L1, 0, 4, 7
SFPPUSHC 0
SFPSETCC L1, 0, 0
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPCOMPC
SFPPUSHC 0
SFPIADD L1, L1, -5, 1
SFPLOADI L0, 2, 2 # LV:L0
SFPPOPC 0
SFPPOPC 0
SFPSTORE L0, 2, 4, 7
```

*Source:* SFPI `sfpi_funcs.h`; the example, with the clean-up of MSK-050 turned off. *Confidence:* measured.

### MSK-014 `v_block { ... v_and (x); ... } v_endblock`

`v_block` is a `pushc` alone. `v_and (x)` is only the compares for `x`: no push, no `compc`. It turns more lanes off for the rest of the
block. `v_and` works the same inside `v_if`, `v_elseif` and `v_else`. If x contains `||`, or `&&` under `!`, see MSK-034.

```cpp MSK-014
vInt a = dst_reg[0], b = dst_reg[1], r = 0;
v_block {
  v_and (a < 0);
  r = 1;
  v_and (b < 0);
  r = 2;
} v_endblock;
dst_reg[2] = r;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPLOAD L1, 2, 4, 7
SFPSETCC L0, 0, 0
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPSETCC L1, 0, 0
SFPLOADI L0, 2, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```

*Source:* SFPI `sfpi.h`; the example. *Confidence:* measured.

### MSK-015 `v_else` after `v_and`

`v_else` inverts the mask as it is, so lanes turned off by a `v_and` in the first branch take the `v_else` branch too. In the
example `r = 2` where `!(a < 0 && b < 0)`.

```cpp MSK-015
vInt a = dst_reg[0], b = dst_reg[1], r = 0;
v_if (a < 0) { v_and (b < 0); r = 1; } v_else { r = 2; } v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L0, 2, 4, 7
SFPSETCC L1, 0, 0
SFPSETCC L0, 0, 0
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPCOMPC
SFPLOADI L0, 2, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```

*Source:* follows from MSK-001, MSK-012 and MSK-014; the example; simulator run `checks/S2/sim/else_after_and.cc`. *Confidence:* measured.

### MSK-016 Nesting

An inner `v_if` does the same again inside the outer body. Its compares see only the lanes the outer condition left on.

```cpp MSK-016
vInt a = dst_reg[0], b = dst_reg[1], r = 0;
v_if (a < 0) { r = 1; v_if (b < 0) { r = 2; } v_else { r = 3; } v_endif; r = r + 10; } v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPLOAD L1, 2, 4, 7
SFPSETCC L0, 0, 0
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPPUSHC 0
SFPSETCC L1, 0, 0
SFPLOADI L0, 2, 2 # LV:L0
SFPCOMPC
SFPLOADI L0, 3, 2 # LV:L0
SFPPOPC 0
SFPIADD L0, L0, 10, 5 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```

*Source:* the example. *Confidence:* measured.

## Compares

A compare is lowered at the place in the instruction stream where the source evaluated it. In this section `zero` means the vector is a
direct read of constant register 9. A constant 0 written in the source becomes that before this pass runs.

### MSK-020 Order of floats and sign-magnitude integers

For `vFloat` and `vSMag`, with x and y the operands:

| Source | Instruction |
|---|---|
| `x > y` | `SFPGT x, y, 0, 1` |
| `x <= y` | `SFPLE x, y, 0, 1` |
| `x < y` | `SFPGT y, x, 0, 1` |
| `x >= y` | `SFPLE y, x, 0, 1` |

| Constant | In the instruction |
|---|---|
| 0, 1.0 and -1.0 | `L9`, `L10` and `L11`, as either operand. LLVM loads -1.0, because a program can change `L11` (FND-058) |
| others | are loaded into a register first, integers for `vSMag` in sign-magnitude form: -3 is 0x80000003 |

There is no subtraction and no use of `SFPSETCC`, also not for compares with 0.

```cpp MSK-020
vFloat a = dst_reg[0], b = dst_reg[1], r = 0.0f;
v_if (a > b) { r = 2.0f; } v_endif;
v_if (a <= b) { r = 3.0f; } v_endif;
v_if (a < b) { r = 4.0f; } v_endif;
v_if (a >= b) { r = 5.0f; } v_endif;
v_if (a < 0.0f) { r = 6.0f; } v_endif;
v_if (a > 1.0f) { r = 7.0f; } v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L1, 0, 0, 7
SFPLOAD L2, 2, 0, 7
SFPGT L1, L2, 0, 1
SFPMOV L0, L9, 2
SFPLOADI L0, 16384, 0 # LV:L0
SFPENCC 3, 10
SFPLE L1, L2, 0, 1
SFPLOADI L0, 16448, 0 # LV:L0
SFPENCC 3, 10
SFPGT L2, L1, 0, 1
SFPLOADI L0, 16512, 0 # LV:L0
SFPENCC 3, 10
SFPLE L2, L1, 0, 1
SFPLOADI L0, 16544, 0 # LV:L0
SFPENCC 3, 10
SFPGT L9, L1, 0, 1
SFPLOADI L0, 16576, 0 # LV:L0
SFPENCC 3, 10
SFPGT L1, L10, 0, 1
SFPLOADI L0, 16608, 0 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 0, 7
```
```cpp MSK-020/smag
vSMag a = dst_reg[0], b = dst_reg[1];
vInt r = 0;
v_if (a < b) { r = 1; } v_endif;
v_if (a >= 0) { r = 2; } v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L0, 2, 4, 7
SFPGT L0, L1, 0, 1
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPENCC 3, 10
SFPLE L9, L1, 0, 1
SFPLOADI L0, 2, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```
```cpp MSK-020/smag_constant
vSMag a = dst_reg[0];
vInt r = 1;
v_if (a < 3) { r = 2; } v_endif;
v_if (a > -3) { r = 3; } v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L2, 0, 4, 7
SFPLOADI L0, 1, 2
SFPLOADI L1, 3, 2
SFPGT L1, L2, 0, 1
SFPLOADI L0, 2, 2 # LV:L0
SFPENCC 3, 10
SFPLOADI L1, 3, 2
SFPLOADI L1, 32768, 8 # LV:L1
SFPGT L2, L1, 0, 1
SFPLOADI L0, 3, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```

*Source:* GCC file `gimple-rvtt-pred.cc`; the examples. *Confidence:* measured.

### MSK-021 Zero signs and NaN in float order

The two instructions order the bit patterns: -NaN < -infinity < ... < -0.0 < +0.0 < ... < +infinity < +NaN. So `-0.0 < 0.0` is true,
`-0.0 >= 0.0` is false, and a positive NaN is greater than everything. This differs from IEEE 754 and must be kept.

*Source:* instruction documents, `SFPGT.md` and `SFPLE.md`; simulator run `checks/S2/sim/float_order.cc`. *Confidence:* measured.
Example: none here, it is in the simulator run.

### MSK-022 Equality, all types

`x == y` and `x != y` compare the 32 bits, for floats too: `-0.0 == 0.0` is false, and a NaN equals itself.

GCC forms `x - y` as an integer and tests it: `==` uses `SFPSETCC` 6, `!=` uses 2.

| Operands | What becomes of it |
|---|---|
| `==` between two vectors | Rule MRG-024 replaces the pair afterwards by `SFPLE y, x` and then `SFPLE x, y`, which is true for equal bits only. The two `SFPLE` need no copy |
| `!=` between two vectors | keeps the subtraction |
| One operand is zero | no subtraction |
| One is an integer constant c from -2047 to 2048, also for `vSMag` | The subtraction is `SFPIADD` with the immediate -c (`PAS-immload_combine`), and MRG-024 does not apply |
| Other constants | are treated like a vector: loaded, or read from `L10` or `L11` for 1.0 and -1.0 (LLVM loads -1.0, FND-058) |

The subtraction writes over its second operand, so `!=` with 1.0 first copies `L10` to a free register.

```cpp MSK-022
vFloat a = dst_reg[0], b = dst_reg[1], r = 0.0f;
v_if (a == b) { r = 2.0f; } v_endif;
v_if (a != b) { r = 3.0f; } v_endif;
v_if (a == 0.0f) { r = 4.0f; } v_endif;
v_if (0.0f != a) { r = 5.0f; } v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L1, 0, 0, 7
SFPLOAD L2, 2, 0, 7
SFPLE L2, L1, 0, 1
SFPLE L1, L2, 0, 1
SFPMOV L0, L9, 2
SFPLOADI L0, 16384, 0 # LV:L0
SFPENCC 3, 10
SFPIADD L2, L1, 0, 6
SFPSETCC L2, 0, 2
SFPLOADI L0, 16448, 0 # LV:L0
SFPENCC 3, 10
SFPSETCC L1, 0, 6
SFPLOADI L0, 16512, 0 # LV:L0
SFPENCC 3, 10
SFPSETCC L1, 0, 2
SFPLOADI L0, 16544, 0 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 0, 7
```
```cpp MSK-022/int
vInt a = dst_reg[0], b = dst_reg[1], r = 0;
v_if (a == b) { r = 1; } v_endif;
v_if (a == 5) { r = 2; } v_endif;
v_if (a != -5) { r = 3; } v_endif;
v_if (a != 5000) { r = 4; } v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L0, 2, 4, 7
SFPLE L0, L1, 0, 1
SFPLE L1, L0, 0, 1
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPENCC 3, 10
SFPIADD L2, L1, -5, 5
SFPSETCC L2, 0, 6
SFPLOADI L0, 2, 2 # LV:L0
SFPENCC 3, 10
SFPIADD L2, L1, 5, 5
SFPSETCC L2, 0, 2
SFPLOADI L0, 3, 2 # LV:L0
SFPENCC 3, 10
SFPLOADI L2, 5000, 2
SFPIADD L2, L1, 0, 6
SFPSETCC L2, 0, 2
SFPLOADI L0, 4, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```
```cpp MSK-022/constant
vFloat a = dst_reg[0], r = 0.0f;
v_if (a == 1.0f) { r = 2.0f; } v_endif;
v_if (a != -1.0f) { r = 3.0f; } v_endif;
v_if (a == 2.5f) { r = 4.0f; } v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L1, 0, 0, 7
SFPLE L10, L1, 0, 1
SFPLE L1, L10, 0, 1
SFPMOV L0, L9, 2
SFPLOADI L0, 16384, 0 # LV:L0
SFPENCC 3, 10
SFPMOV L2, L11, 2
SFPIADD L2, L1, 0, 6
SFPSETCC L2, 0, 2
SFPLOADI L0, 16448, 0 # LV:L0
SFPENCC 3, 10
SFPLOADI L2, 16416, 0
SFPLE L2, L1, 0, 1
SFPLE L1, L2, 0, 1
SFPLOADI L0, 16512, 0 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 0, 7
```
```cpp MSK-022/limits
vInt a = dst_reg[0], r = 0;
v_if (a == 2048) { r = 1; } v_endif;
v_if (a == 2049) { r = 2; } v_endif;
v_if (a == -2047) { r = 3; } v_endif;
v_if (a == -2048) { r = 4; } v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L1, 0, 4, 7
SFPIADD L0, L1, -2048, 5
SFPSETCC L0, 0, 6
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPENCC 3, 10
SFPLOADI L2, 2049, 2
SFPLE L2, L1, 0, 1
SFPLE L1, L2, 0, 1
SFPLOADI L0, 2, 2 # LV:L0
SFPENCC 3, 10
SFPIADD L2, L1, 2047, 5
SFPSETCC L2, 0, 6
SFPLOADI L0, 3, 2 # LV:L0
SFPENCC 3, 10
SFPLOADI L2, 63488, 4
SFPLE L2, L1, 0, 1
SFPLE L1, L2, 0, 1
SFPLOADI L0, 4, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```

*Source:* GCC files `gimple-rvtt-pred.cc`, `rvtt.gc`; the examples; simulator run `checks/S2/sim/float_order.cc`. *Confidence:* measured.

### MSK-023 Order of `vInt` and `vUInt`

GCC subtracts and uses the sign of the difference. The mask-setting form of `SFPIADD` does both.

| Source | Done as | Lanes that stay on | A constant c in place of y |
|---|---|---|---|
| `x < y` | `x - y < 0` | sign bit of `x - y` is 1 | from -2047 to 2048: the immediate -c is used. Others are loaded |
| `x >= y` | `x - y >= 0` | sign bit of `x - y` is 0 | the same |
| `x > y` | `y < x` | sign bit of `y - x` is 1 | any but 0 is loaded |
| `x <= y` | `y >= x` | sign bit of `y - x` is 0 | the same |

```cpp MSK-023
vInt a = dst_reg[0], b = dst_reg[1], r = 0;
v_if (a < b) { r = 1; } v_endif;
v_if (a >= b) { r = 2; } v_endif;
v_if (a > b) { r = 3; } v_endif;
v_if (a <= b) { r = 4; } v_endif;
v_if (a < 5) { r = 5; } v_endif;
v_if (a >= 5) { r = 6; } v_endif;
v_if (a > 5) { r = 7; } v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L2, 2, 4, 7
SFPMOV L0, L2, 2
SFPIADD L0, L1, 0, 2
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPENCC 3, 10
SFPMOV L3, L2, 2
SFPIADD L3, L1, 0, 10
SFPLOADI L0, 2, 2 # LV:L0
SFPENCC 3, 10
SFPMOV L3, L1, 2
SFPIADD L3, L2, 0, 2
SFPLOADI L0, 3, 2 # LV:L0
SFPENCC 3, 10
SFPMOV L3, L1, 2
SFPIADD L3, L2, 0, 10
SFPLOADI L0, 4, 2 # LV:L0
SFPENCC 3, 10
SFPIADD L2, L1, -5, 1
SFPLOADI L0, 5, 2 # LV:L0
SFPENCC 3, 10
SFPIADD L2, L1, -5, 9
SFPLOADI L0, 6, 2 # LV:L0
SFPENCC 3, 10
SFPLOADI L2, 5, 2
SFPIADD L1, L2, 0, 2
SFPLOADI L0, 7, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```

*Source:* GCC file `gimple-rvtt-pred.cc`; the example. *Confidence:* measured.

### MSK-024 The difference may wrap

The subtraction wraps at 32 bits, and GCC ignores that. When x and y are 2^31 or more apart the result is the opposite of the true one.

| Type | Example |
|---|---|
| `vInt` | `0x7fffffff > -1` is false |
| `vUInt` | There is no unsigned compare at all, the rules are those of `vInt`. So `x < y` is wrong whenever the values are 2^31 or more apart, and `x < 0u` is true for x of 2^31 and above |

`nearby(x)` promises that this does not happen. On Blackhole it changes nothing.

LLVM must give the same lanes, because check V3 compares them.

```cpp MSK-024
vUInt a = dst_reg[0], b = dst_reg[1], r = 0u;
v_if (a < b) { r = 1u; } v_endif;
v_if (a < 0u) { r = 2u; } v_endif;
v_if (nearby(a < b)) { r = 3u; } v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L2, 0, 4, 7
SFPLOAD L1, 2, 4, 7
SFPMOV L0, L1, 2
SFPIADD L0, L2, 0, 2
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPENCC 3, 10
SFPSETCC L2, 0, 0
SFPLOADI L0, 2, 2 # LV:L0
SFPENCC 3, 10
SFPIADD L1, L2, 0, 2
SFPLOADI L0, 3, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```

*Source:* GCC file `gimple-rvtt-pred.cc`; the example; simulator run `checks/S2/sim/int_order.cc`. *Confidence:* measured.

### MSK-025 `vInt` and `vUInt` against zero

| Source | Instruction | The same as |
|---|---|---|
| `x < 0` | `SFPSETCC x, 0, 0` | `0 > x` |
| `x >= 0` | `SFPSETCC x, 0, 4` | |
| `x > 0` and `x <= 0` | There is no such short form: after swapping, zero is the first operand, so they are the sign of `0 - x` | `0 < x` is the same as `x > 0` |

Hence `x > 0` is true for `x = 0x80000000`.

```cpp MSK-025
vInt a = dst_reg[0], r = 0;
v_if (a < 0) { r = 1; } v_endif;
v_if (a >= 0) { r = 2; } v_endif;
v_if (a > 0) { r = 3; } v_endif;
v_if (a <= 0) { r = 4; } v_endif;
v_if (0 > a) { r = 5; } v_endif;
dst_reg[1] = r;
```
```asm
SFPLOAD L1, 0, 4, 7
SFPSETCC L1, 0, 0
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPENCC 3, 10
SFPSETCC L1, 0, 4
SFPLOADI L0, 2, 2 # LV:L0
SFPENCC 3, 10
SFPMOV L2, L1, 2
SFPIADD L2, L9, 0, 2
SFPLOADI L0, 3, 2 # LV:L0
SFPENCC 3, 10
SFPMOV L2, L1, 2
SFPIADD L2, L9, 0, 10
SFPLOADI L0, 4, 2 # LV:L0
SFPENCC 3, 10
SFPSETCC L1, 0, 0
SFPLOADI L0, 5, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 2, 4, 7
```

*Source:* GCC file `gimple-rvtt-pred.cc`; the example; simulator run `checks/S2/sim/int_order.cc`. *Confidence:* measured.

### MSK-026 An integer vector as a condition

`v_if (x)` with a `vInt`, `vUInt` or `vSMag` means `x != 0`. A `vFloat` is not accepted.

```cpp MSK-026
vInt a = dst_reg[0], r = 0;
v_if (a) { r = 1; } v_endif;
v_if ((a & 6) == 0) { r = 2; } v_endif;
dst_reg[1] = r;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPSETCC L0, 0, 2
SFPMOV L1, L9, 2
SFPLOADI L1, 1, 2 # LV:L1
SFPENCC 3, 10
SFPLOADI L2, 6, 2
SFPAND L0, L0, L2, 1
SFPSETCC L0, 0, 6
SFPMOV L0, L1, 2
SFPLOADI L0, 2, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 2, 4, 7
```

*Source:* SFPI `sfpi_funcs.h`; the example. *Confidence:* measured.

### MSK-027 Arithmetic inside a condition

Operands are computed where the source has them. In `x && f(y)` the compare of `x` comes first, so `f(y)` is computed only in the lanes
where `x` holds. Its other lanes are undefined, and nothing reads them.

```cpp MSK-027
vInt a = dst_reg[0], b = dst_reg[1], r = 0;
v_if (a < 0 && ((b + 3) & a) < 0) { r = 1; } v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L0, 2, 4, 7
SFPSETCC L1, 0, 0
SFPIADD L0, L0, 3, 5
SFPAND L0, L0, L1, 1
SFPSETCC L0, 0, 0
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```

*Source:* GCC file `gimple-rvtt-pred.cc`; the example. *Confidence:* measured.

## Boolean expressions

The hardware can only turn lanes off, so AND is a sequence of compares and OR needs `compc`. GCC walks the tree from the root with a
flag "negate", off at first, and each node reports "complemented" to its parent. The next rules give the walk.

### MSK-030 `!x`

No instruction. The walk goes on into `x` with the flag "negate" flipped, and reports what `x` reports. A compare under "negate" uses the
opposite operator: `<` and `>=`, `==` and `!=`, `>` and `<=` swap.

```cpp MSK-030
vFloat a = dst_reg[0], b = dst_reg[1], r = 0.0f;
v_if (!(a < b)) { r = 2.0f; } v_endif;
v_if (!(a == 0.0f)) { r = 3.0f; } v_endif;
v_if (!!(a > b)) { r = 4.0f; } v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L1, 0, 0, 7
SFPLOAD L2, 2, 0, 7
SFPLE L2, L1, 0, 1
SFPMOV L0, L9, 2
SFPLOADI L0, 16384, 0 # LV:L0
SFPENCC 3, 10
SFPSETCC L1, 0, 2
SFPLOADI L0, 16448, 0 # LV:L0
SFPENCC 3, 10
SFPGT L1, L2, 0, 1
SFPLOADI L0, 16512, 0 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 0, 7
```

*Source:* GCC file `gimple-rvtt-pred.cc`; the example. *Confidence:* measured. Note for NaN: `!(a < b)` is exactly `a >= b` here, because the
order of MSK-021 is total.

### MSK-031 `x && y`, and `x || y` under "negate"

Code for `x`, then code for `y`, both with the same flag. Under "negate" this is right for OR, as `!(x || y)` is `!x && !y`.
The node reports "complemented" if `x` did.

```cpp MSK-031
vInt a = dst_reg[0], b = dst_reg[1], r = 0;
v_if (a < 0 && b < 0) { r = 1; } v_endif;
v_if (!(a < 0 || b < 0)) { r = 2; } v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L2, 0, 4, 7
SFPLOAD L1, 2, 4, 7
SFPSETCC L2, 0, 0
SFPSETCC L1, 0, 0
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPENCC 3, 10
SFPSETCC L2, 0, 4
SFPSETCC L1, 0, 4
SFPLOADI L0, 2, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```

*Source:* GCC file `gimple-rvtt-pred.cc`; the example. *Confidence:* measured.

### MSK-032 `x || y`, and `x && y` under "negate"

Flip "negate", code for `x`, code for `y`, then `compc`. The node reports "complemented".

```cpp MSK-032
vInt a = dst_reg[0], b = dst_reg[1], r = 0;
v_if (a < 0 || b < 0) { r = 1; } v_endif;
v_if (!(a < 0 && b < 0)) { r = 2; } v_endif;
v_if ((a < 0 || b < 0) && a != -7) { r = 3; } v_endif;
v_if (a < 0 || b < 0 || a == 9) { r = 4; } v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPLOAD L2, 2, 4, 7
SFPSETCC L0, 0, 4
SFPSETCC L2, 0, 4
SFPCOMPC
SFPMOV L1, L9, 2
SFPLOADI L1, 1, 2 # LV:L1
SFPENCC 3, 10
SFPSETCC L0, 0, 0
SFPSETCC L2, 0, 0
SFPCOMPC
SFPLOADI L1, 2, 2 # LV:L1
SFPENCC 3, 10
SFPSETCC L0, 0, 4
SFPSETCC L2, 0, 4
SFPCOMPC
SFPIADD L3, L0, 7, 5
SFPSETCC L3, 0, 2
SFPLOADI L1, 3, 2 # LV:L1
SFPENCC 3, 10
SFPSETCC L0, 0, 4
SFPSETCC L2, 0, 4
SFPIADD L0, L0, -9, 5
SFPSETCC L0, 0, 2
SFPCOMPC
SFPMOV L0, L1, 2
SFPLOADI L0, 4, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```

*Source:* GCC file `gimple-rvtt-pred.cc`; the example. *Confidence:* measured. The last two lines show that nothing extra is needed when the
complemented part is on the *left*, and that a chain of `||` needs only one `compc`.

### MSK-033 A complemented part on the right

`compc` works against the last push. If the right side `y` of any AND or OR node reports "complemented", its `compc` would undo what the
left side `x` did. So GCC puts a fence around `y` and carries its result over in a vector:

1. before the first compare of `y`: `SFPLOADI t, 1, 4` (in the lanes `x` left on), then `SFPPUSHC 0`;
2. the code for `y`;
3. `SFPLOADI t, 0, 4`, keeping old lanes, so `t` is 0 where `y` holds; `SFPPOPC 0`, back to the lanes of `x`; `SFPSETCC t, 0, 6`.

The `compc` of the node itself, if it has one, follows. The fence of an inner node lies inside the fence of an outer one.

This happens for `x && (y || z)`, `x || (y && z)`, `(w || x) && (y || z)` and so on, but not for `x || (y || z)`.

**GCC 7.94.0 builds no program that needs a fence.** Most crash it, some end in an error (MSK-063).

The example is its own dump just before the crash. In that dump the call
`sfpxcmp` that should have been removed is still there, and that is the reason. Leave it out. SFPI 7.67.0 emits the sequence above.

```cpp MSK-033 out=tree:rvtt_vif
vFloat a = dst_reg[0], b = dst_reg[1], r = 0.0f;
v_if (a != 0.0f && (a < 1.0f || b < 2.0f)) { r = 6.0f; } v_endif;
dst_reg[2] = r;
```
```text
<bb 2>:
_26 = sfpload (0B, 0, 0, 0, 0, 7);
_25 = sfpload (0B, 2, 0, 0, 0, 7);
_24 = sfpreadlreg (9);
sfppushc (0);
_23 = sfpxpred (21, 0);
_22 = sfpreadlreg (9);
sfpsetcc (_26, 2);
_17 = sfpreadlreg (10);
_2 = sfploadi (0B, 1, 0, 0, 4);
sfppushc (0);
_15 = sfpxcmp (_26, _17, 48);
sfple (_17, _26, 1);
_12 = sfploadi (0B, 16384, 0, 0, 0);
sfple (_12, _25, 1);
sfpcompc ();
_27 = sfploadi_lv (0B, _2, 0, 0, 0, 4);
sfppopc (0);
sfpsetcc (_27, 6);
_5 = sfpxcond (0, _23, 0);
_4 = sfploadi (0B, 16576, 0, 0, 0);
_3 = sfpassign_lv (_24, _4);
sfpxpred (16, _5);
sfppopc (0);
sfpstore (0B, _3, 4, 0, 0, 0, 7);
```

*Source:* GCC file `gimple-rvtt-pred.cc`; the example; the output of 7.67.0. *Confidence:* inferred for 7.94.0, because no complete program
can be built.

### MSK-034 `v_and (x || y)` turns lanes on again

MSK-033 puts a fence only inside the expression of one `v_and`. An expression that ends in `compc` (MSK-032) gets none for the compares that came
before it at the same level.

Its `compc` works against the last push, so lanes that the `v_if` or an earlier `v_and` turned off come
back on if they were on at that push. The lanes are wrong without a message.

| Form | Lanes |
|---|---|
| the example | wrong: `r = 1` also where `a < 0` |
| a first `v_and` in a `v_block` | right |
| an inner `v_if (x \|\| y)`, which has its own push | right |

```cpp MSK-034
vInt a = dst_reg[0], b = dst_reg[1], r = 0;
v_block {
  v_and (a >= 0);
  v_and (b < 0 || a == 5);
  r = 1;
} v_endblock;
dst_reg[2] = r;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPLOAD L1, 2, 4, 7
SFPSETCC L0, 0, 4
SFPSETCC L1, 0, 4
SFPIADD L0, L0, -5, 5
SFPSETCC L0, 0, 2
SFPCOMPC
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```
```cpp MSK-034/in_if
vInt a = dst_reg[0], b = dst_reg[1], r = 0;
v_if (a >= 0) { v_and (!(b < 0 && a < 9)); r = 1; } v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPLOAD L1, 2, 4, 7
SFPSETCC L0, 0, 4
SFPSETCC L1, 0, 0
SFPIADD L0, L0, -9, 1
SFPCOMPC
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```
```cpp MSK-034/old sfpi=7.67
vInt a = dst_reg[0], b = dst_reg[1], r = 0;
v_block { v_and (a >= 0); v_and (b < 0 || a == 5); r = 1; } v_endblock;
dst_reg[2] = r;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPLOAD L1, 2, 4, 7
SFPSETCC L0, 0, 4
SFPSETCC L1, 0, 4
SFPIADD L0, L0, -5, 5
SFPSETCC L0, 0, 2
SFPCOMPC
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```
In 7.67.0 `a <= b` ends in `SFPCOMPC` too, for integers and for floats:

| Form | 7.67.0 | 7.76.0 and 7.94.0 |
|---|---|---|
| `v_and (a <= b)` | the same fault wherever a condition came before it | right |
| `v_if (a <= b)` inside another one | can go wrong as well, for another reason: PAS-sfpi767_10, FND-060 | right (FND-060) |

```cpp MSK-034/old_le sfpi=7.67
vInt a = dst_reg[0], b = dst_reg[1], r = 0;
v_block { v_and (b < 0); v_and (a <= b); r = 1; } v_endblock;
dst_reg[2] = r;
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L0, 2, 4, 7
SFPSETCC L0, 0, 0
SFPIADD L0, L1, 0, 10
SFPSETCC L0, 0, 2
SFPCOMPC
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```

*Source:* follows from MSK-014 and MSK-032; the examples; simulator run `checks/S2/sim/and_or.cc`. *Confidence:* measured. A fence as in MSK-033 would be
right.

## Which old lane values are kept

### MSK-040 Every assignment to an existing variable may keep old lanes

`operator=` of the vector classes passes the old value along: `x = v` is `x = sfpassign_lv(old x, v)`, meaning v in the lanes that are on,
old x in the others. Creating a variable, `vInt x = v`, does not.

GCC then removes the old value where it can show that no lane needs
it (MSK-041, MSK-042) and merges the rest into the instruction that made `v` (MSK-045).

```cpp MSK-040 -fdisable-tree-rvtt_live
vInt a = dst_reg[0], x = a + 1;
x = a + 2;
dst_reg[1] = x;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPIADD L1, L0, 1, 5
SFPIADD L0, L0, 2, 5
SFPMOV L1, L0, 0 # LV:L1
SFPSTORE L1, 2, 4, 7
```

*Source:* SFPI `sfpi_classes.h`; the example, with the pass that removes the old value turned off. *Confidence:* measured.

Behind an instruction that the program pushes itself and that turns lanes off, an assignment keeps the old value in those lanes, also outside
of every `v_if`. GCC drops it. Its result is right only if the new value gets the register of the old one.

*Source:* `checks/B4/luck.py`: 32 variants of one program, of which GCC gets 16 wrong and LLVM none, on the simulator (FND-049). *Confidence:* measured.

### MSK-041 When the old value is dropped

Give every instruction a pair (d, g), following the program from its start with d = 0, g = 0:

| Step | Effect on the pair |
|---|---|
| a compare that sets the mask, and `compc` | d goes up by 1 for the instructions after it |
| `pushc` | Save the pair. If there was a `popc` since the last `pushc`, take a new number for g, one more than the highest so far. Otherwise g becomes that highest number |
| `popc` | back to the saved pair |

The highest number starts at 0, so the first `pushc` gives 0.

For `x = v` at (d2, g2), find where the old value of x was *created*, at (d1, g1): go back through earlier assignments of x to the first one that has
no old value itself.

If the search meets a join of two control paths (a loop, or a C++ `if`), take (0, 0) for the creation.

**The old value is dropped exactly when d2 <= d1 and g2 <= g1.**

| So an old value is | |
|---|---|
| always dropped | outside all conditions |
| dropped | for a second assignment in the same branch |
| kept | in every inner condition, in every later condition and in `v_else` |

**GCC fault: the first value can get lost.** The rule should mean that no lane that is off now was on when x was created. That does not follow.

When an inner condition ends, d and g go back, and further steps of the outer condition count d up again without a new g. So d2 can
reach only as far as d1 although the lanes are others.

Lanes that are off now lose the value of x exactly when all of this holds:

| # | Condition | Exactly |
|---|---|---|
| 1 | x was declared without a value, and first set in a condition that has ended since | that condition was inside one that is still open |
| 2 | After that end, the open condition itself took a step, a `v_else` or a `v_and` | The assignment is not inside a `v_if`, `v_elseif` or `v_block` opened since. One that was opened and has ended again changes nothing |
| 3 | The open condition has taken no more steps in all (compares and `compc`) than were counted when x was first set | inner ones included |

| Topic | Fact |
|---|---|
| Message | none from GCC |
| How to avoid it | A value at the declaration: x is then created at (0, 0) |
| With tree pass `rvtt_live` off | all cases below are right |
| LLVM | must keep the value (ADR-012) |
| Shown on the simulator | `checks/S2/sim/meaning/first_set_nested.cc` shows the wrong lanes |

```cpp MSK-041
vInt a = dst_reg[0], b = dst_reg[1], r;
v_if (a < 0) {
  r = a + 1;
  v_if (b < 0) { r = b + 2; } v_endif;
  r = r + 3;
} v_endif;
v_if (b < 0) { r = b + 4; } v_endif;
r = r + 5;
dst_reg[2] = r;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPLOAD L1, 2, 4, 7
SFPSETCC L0, 0, 0
SFPIADD L0, L0, 1, 5
SFPPUSHC 0
SFPSETCC L1, 0, 0
SFPIADD L0, L1, 2, 5 # LV:L0
SFPPOPC 0
SFPIADD L0, L0, 3, 5
SFPENCC 3, 10
SFPSETCC L1, 0, 0
SFPIADD L0, L1, 4, 5 # LV:L0
SFPENCC 3, 10
SFPIADD L0, L0, 5, 5
SFPSTORE L0, 4, 4, 7
```
```cpp MSK-041/join
extern bool c;
void f() {
  vInt a = dst_reg[0], b = dst_reg[1], r = b + 4;
  v_if (a < 0) {
    r = a + 1;
    if (c) { r = b + 3; }
  } v_endif;
  dst_reg[2] = r;
}
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L2, 2, 4, 7
SFPIADD L0, L2, 4, 5
SFPSETCC L1, 0, 0
SFPIADD L0, L1, 1, 5 # LV:L0
lui a5,%hi(c)
lbu a5,%lo(c)(a5)
beq a5,zero,.L1
SFPIADD L0, L2, 3, 5 # LV:L0
.L1:
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```

The fault: 7 is lost where `a < 0` and `b < 0`. The 9 has no `LV`.

```cpp MSK-041/lost_else
vInt a = dst_reg[0], b = dst_reg[1], x;
v_if (a < 0) { v_if (b < 0) { x = 7; } v_endif; } v_else { x = 9; } v_endif;
dst_reg[2] = x;
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L0, 2, 4, 7
SFPSETCC L1, 0, 0
SFPPUSHC 0
SFPSETCC L0, 0, 0
SFPLOADI L0, 7, 2
SFPPOPC 0
SFPCOMPC
SFPLOADI L0, 9, 2
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```
```cpp MSK-041/lost_and
vInt a = dst_reg[0], b = dst_reg[1], c = dst_reg[2], x;
v_if (a < 0) { v_if (b < 0) { x = 7; } v_endif; v_and (c < 0); x = 9; } v_endif;
dst_reg[2] = x;
```
```asm
SFPLOAD L2, 0, 4, 7
SFPLOAD L1, 2, 4, 7
SFPLOAD L0, 4, 4, 7
SFPSETCC L2, 0, 0
SFPPUSHC 0
SFPSETCC L1, 0, 0
SFPLOADI L1, 7, 2
SFPPOPC 0
SFPSETCC L0, 0, 0
SFPLOADI L0, 9, 2
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```

One step more than condition 3 allows, and the value is kept. So it is with a value at the declaration.

```cpp MSK-041/kept_step
vInt a = dst_reg[0], b = dst_reg[1], c = dst_reg[2], x;
v_if (a < 0) { v_if (b < 0) { x = 7; } v_endif; } v_else { v_and (c < 0); x = 9; } v_endif;
dst_reg[2] = x;
```
```asm
SFPLOAD L2, 0, 4, 7
SFPLOAD L0, 2, 4, 7
SFPLOAD L1, 4, 4, 7
SFPSETCC L2, 0, 0
SFPPUSHC 0
SFPSETCC L0, 0, 0
SFPLOADI L0, 7, 2
SFPPOPC 0
SFPCOMPC
SFPSETCC L1, 0, 0
SFPLOADI L0, 9, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```
```cpp MSK-041/kept_elseif
vInt a = dst_reg[0], b = dst_reg[1], c = dst_reg[2], x;
v_if (a < 0) { v_if (b < 0) { x = 7; } v_endif; } v_elseif (c < 0) { x = 9; } v_endif;
dst_reg[2] = x;
```
```asm
SFPLOAD L2, 0, 4, 7
SFPLOAD L0, 2, 4, 7
SFPLOAD L1, 4, 4, 7
SFPSETCC L2, 0, 0
SFPPUSHC 0
SFPSETCC L0, 0, 0
SFPLOADI L0, 7, 2
SFPPOPC 0
SFPCOMPC
SFPSETCC L1, 0, 0
SFPLOADI L0, 9, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```
```cpp MSK-041/kept_declared
vInt a = dst_reg[0], b = dst_reg[1], x = 0;
v_if (a < 0) { v_if (b < 0) { x = 7; } v_endif; } v_else { x = 9; } v_endif;
dst_reg[2] = x;
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L0, 2, 4, 7
SFPSETCC L1, 0, 0
SFPPUSHC 0
SFPSETCC L0, 0, 0
SFPMOV L0, L9, 2
SFPLOADI L0, 7, 2 # LV:L0
SFPPOPC 0
SFPCOMPC
SFPLOADI L0, 9, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```

*Source:* GCC file `gimple-rvtt-live.cc`; the examples. *Confidence:* measured. Keeping more than this is correct but slower.
Dropping more is wrong.

### MSK-042 A variable without a value

`vInt x;` holds "no value".

| Assignment | Old value |
|---|---|
| The first, wherever it stands | It has nothing to keep and drops the old value. The lanes that were off then stay undefined until something writes them. GCC gives no warning |
| A later one | must keep what the first one wrote. GCC does not always do that (MSK-041) |
| The first, a plain copy, `x = a` | No instruction is left of it: x and `a` become one value, so x holds `a` in every lane |

After such a copy x counts for MSK-041 as created where `a` was. If `a` changes later, the compiler gives the new `a` another register.

```cpp MSK-042
vInt a = dst_reg[0], r;
v_if (a < 0) { r = 1; } v_endif;
dst_reg[1] = r;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPSETCC L0, 0, 0
SFPLOADI L0, 1, 2
SFPENCC 3, 10
SFPSTORE L0, 2, 4, 7
```
```cpp MSK-042/copy
vInt a = dst_reg[0], b = dst_reg[1], r;
v_if (a < 0) { r = a; } v_endif;
a = a + 1;
v_if (b < 0) { r = b + 1; } v_endif;
dst_reg[2] = r;
dst_reg[3] = a;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPLOAD L1, 2, 4, 7
SFPSETCC L0, 0, 0
SFPENCC 3, 10
SFPIADD L2, L0, 1, 5
SFPSETCC L1, 0, 0
SFPIADD L0, L1, 1, 5 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
SFPSTORE L2, 6, 4, 7
```

*Source:* GCC file `gimple-rvtt-noval.cc`; the example. *Confidence:* measured. Here the lanes that are off
come out as `a`, because `r` got the register of `a`. That is chance, not a rule.

### MSK-043 Which lanes are undefined

A lane of a variable or intermediate result is defined if some instruction that wrote the value had the lane on, or if the value was
kept from a lane that was defined. All others are undefined and hold whatever the register held. In particular:

- a variable declared without a value, in lanes no assignment reached (MSK-042);
- a value computed inside a condition, also one stored in a variable declared there, in the lanes that were off;
- an operand computed inside a condition's expression, in the lanes already turned off (MSK-027).

SFPI programs can read an undefined lane only through a variable declared without a value. Storing is masked too: `dst_reg[i] = x`
inside a condition leaves the other lanes of `Dst` as they were.

```cpp MSK-043
vInt a = dst_reg[0], r = 0;
v_if (a < 0) { vInt t = a + 1; r = t & 7; dst_reg[2] = t; } v_endif;
dst_reg[1] = r;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPSETCC L0, 0, 0
SFPIADD L0, L0, 1, 5
SFPLOADI L2, 7, 2
SFPMOV L1, L9, 2
SFPAND L1, L0, L2, 1 # LV:L1
SFPSTORE L0, 4, 4, 7
SFPENCC 3, 10
SFPSTORE L1, 2, 4, 7
```

*Source:* follows from MSK-001 and MSK-041; the example, where the first `SFPIADD` has no `LV` mark. *Confidence:* measured.

### MSK-044 Loops

A loop around or inside a condition needs no extra rule, except when it holds a `v_and` (MSK-048).

| In a loop | What happens |
|---|---|
| A variable carried round the loop | It meets a join, so MSK-041 keeps its old value in every masked assignment |
| An assignment outside all conditions | It still drops the old value, also in a loop |
| A constant used in the loop | is loaded in the loop, each time round; it is not moved in front |

```cpp MSK-044
extern int n;
void f() {
  vInt a = dst_reg[0], r = 0;
  for (int i = 0; i < n; i++) {
    v_if (a < 0) { r = r + a; a = a + 9; } v_endif;
  }
  dst_reg[1] = r;
}
```
```asm
SFPLOAD L0, 0, 4, 7
SFPLOADI L1, 0, 0
lui a5,%hi(n)
lw a4,%lo(n)(a5)
ble a4,zero,.L1
li a5,0
.L2:
SFPSETCC L0, 0, 0
SFPIADD L1, L0, 0, 4 # LV:L1
SFPIADD L0, L0, 9, 5 # LV:L0
SFPENCC 3, 10
addi a5,a5,1
bne a5,a4,.L2
.L1:
SFPSTORE L1, 2, 4, 7
```
```cpp MSK-044/inside
extern int n;
void f() {
  vInt a = dst_reg[0], r = 0;
  v_if (a < 0) {
    for (int i = 0; i < n; i++) { r = r + a; a = a ^ r; }
  } v_endif;
  dst_reg[1] = r;
}
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOADI L0, 0, 0
SFPSETCC L1, 0, 0
lui a5,%hi(n)
lw a4,%lo(n)(a5)
ble a4,zero,.L1
li a5,0
.L2:
SFPIADD L0, L1, 0, 4 # LV:L0
SFPXOR L1, L0 # LV:L1
addi a5,a5,1
bne a5,a4,.L2
.L1:
SFPENCC 3, 10
SFPSTORE L0, 2, 4, 7
```
```cpp MSK-044/constant
extern int n;
void f() {
  vFloat a = dst_reg[0], r = 0.0f;
  for (int i = 0; i < n; i++) {
    v_if (a < 2.5f) { r = 1.0f; } v_else { r = 3.5f; } v_endif;
    a = a - 0.5f;
  }
  dst_reg[1] = r;
}
```
```asm
SFPLOAD L1, 0, 0, 7
SFPLOADI L0, 0, 0
lui a5,%hi(n)
lw a4,%lo(n)(a5)
ble a4,zero,.L1
li a5,0
.L2:
SFPLOADI L2, 16416, 0
SFPGT L2, L1, 0, 1
SFPMOV L0, L10, 0 # LV:L0
SFPCOMPC
SFPLOADI L0, 16480, 0 # LV:L0
SFPENCC 3, 10
SFPADDI L1, 48896, 0
addi a5,a5,1
bne a5,a4,.L2
.L1:
SFPSTORE L0, 2, 0, 7
```

*Source:* GCC file `gimple-rvtt-live.cc`; the examples. *Confidence:* measured.

### MSK-045 The masked instruction, or a masked move

| The kept assignment `x = v` | GCC emits |
|---|---|
| The one instruction that made `v` stands just before it, and none of the cases below applies | nothing more: that instruction takes over the old value and writes x itself |
| All other cases | `SFPMOV x, v, 0` |

The other cases are:

- another instruction stands between
- `v` is a variable made earlier
- `v` is a constant register, which includes the constants 0, 1.0 and -1.0 written in the source
- `v` is a constant that takes two instructions to load, also if the second of them stands just before the assignment

It does not matter whether `v` has a name: `vInt t = a + 1; x = t;` gives the same as `x = a + 1;`. GCC forgets to check that `v` is not used
again later (MSK-066).

```cpp MSK-045
vInt a = dst_reg[0], b = dst_reg[1], x = a, y = 3, z = 4;
v_if (a < 0) { x = b + 7; y = b; z = 0x23456789; } v_endif;
dst_reg[2] = x;
dst_reg[3] = y;
dst_reg[4] = z;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPLOAD L3, 2, 4, 7
SFPLOADI L2, 3, 2
SFPLOADI L1, 4, 2
SFPSETCC L0, 0, 0
SFPIADD L0, L3, 7, 5 # LV:L0
SFPMOV L2, L3, 0 # LV:L2
SFPLOADI L3, 26505, 2
SFPLOADI L3, 9029, 8 # LV:L3
SFPMOV L1, L3, 0 # LV:L1
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
SFPSTORE L2, 6, 4, 7
SFPSTORE L1, 8, 4, 7
```
```cpp MSK-045/named
vInt a = dst_reg[0], x = 3, y = 4;
vFloat z = 2.0f;
v_if (a < 0) {
  vInt t = a + 1;
  x = t;
  vInt u = a + 2;
  dst_reg[4] = a;
  y = u;
  z = 1.0f;
} v_endif;
dst_reg[1] = x;
dst_reg[2] = y;
dst_reg[3] = z;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPLOADI L3, 3, 2
SFPLOADI L2, 4, 2
SFPLOADI L1, 16384, 0
SFPSETCC L0, 0, 0
SFPIADD L3, L0, 1, 5 # LV:L3
SFPIADD L4, L0, 2, 5
SFPSTORE L0, 8, 4, 7
SFPMOV L2, L4, 0 # LV:L2
SFPMOV L0, L1, 2
SFPMOV L0, L10, 0 # LV:L0
SFPENCC 3, 10
SFPSTORE L3, 2, 4, 7
SFPSTORE L2, 4, 4, 7
SFPSTORE L0, 6, 0, 7
```

*Source:* GCC file `gimple-rvtt-live.cc`; the example. *Confidence:* measured.

### MSK-046 Instructions that overwrite an operand

`SFPIADD` with two vectors, `SFPXOR`, `SFPSHFT` by a vector, `SFPMULI`, `SFPADDI` and the vector forms of `SFPSETEXP`, `SFPSETMAN` and
`SFPSETSGN` write over one of their operands.

| Such an instruction must also keep an old value | What GCC does |
|---|---|
| that is not the operand which the instruction writes over | It first copies that operand into the old value with a masked `SFPMOV`, then does the operation on it |
| that is the *other* operand, for `SFPXOR` and the addition | The two operands trade places and no move is needed |
| `x = a - b`: `SFPIADD` for `c - d` writes over d | The masked move brings b into x |
| `x = a - b`, the old value of x is b | No move is needed |
| `x = a - b`, the old value of x is `a` | `a` must first be copied elsewhere |

```cpp MSK-046
vInt a = dst_reg[0], b = dst_reg[1], x = 5, y = b, z = a;
v_if (a < 0) { x = a ^ b; y = a + b; z = a - b; } v_endif;
dst_reg[2] = x;
dst_reg[3] = y;
dst_reg[4] = z;
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L2, 2, 4, 7
SFPLOADI L0, 5, 2
SFPSETCC L1, 0, 0
SFPMOV L0, L1, 0 # LV:L0
SFPXOR L0, L2 # LV:L0
SFPMOV L4, L2, 2
SFPIADD L4, L1, 0, 4 # LV:L4
SFPMOV L3, L1, 2
SFPMOV L3, L2, 0 # LV:L3
SFPMOV L2, L3, 2
SFPIADD L2, L1, 0, 6 # LV:L2
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
SFPSTORE L4, 6, 4, 7
SFPSTORE L2, 8, 4, 7
```
```cpp MSK-046/subtract
vInt a = dst_reg[0], b = dst_reg[1], x = 7, z = b;
v_if (a < 0) { x = a - b; } v_endif;
v_if (a < 2) { z = a - z; } v_endif;
dst_reg[2] = x;
dst_reg[3] = z;
```
```asm
SFPLOAD L2, 0, 4, 7
SFPLOAD L0, 2, 4, 7
SFPLOADI L1, 7, 2
SFPSETCC L2, 0, 0
SFPMOV L1, L0, 0 # LV:L1
SFPIADD L1, L2, 0, 6 # LV:L1
SFPENCC 3, 10
SFPIADD L3, L2, -2, 1
SFPIADD L0, L2, 0, 6 # LV:L0
SFPENCC 3, 10
SFPSTORE L1, 4, 4, 7
SFPSTORE L0, 6, 4, 7
```

*Source:* GCC files `rvtt.md`, `rvtt.cc`; the example. *Confidence:* measured.

### MSK-047 Copies made by the compiler

A copy that GCC's register allocator adds is always `SFPMOV d, s, 2`, in all lanes, also inside a condition. A masked copy there would lose
the lanes that are off. The first line with mode 2 below is such a copy.

```cpp MSK-047
vInt a = dst_reg[0], b = dst_reg[1], x = a;
v_if (a < 0) { x = b + 1; } v_endif;
dst_reg[2] = x;
dst_reg[3] = a;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPLOAD L2, 2, 4, 7
SFPSETCC L0, 0, 0
SFPMOV L1, L0, 2
SFPIADD L1, L2, 1, 5 # LV:L1
SFPENCC 3, 10
SFPSTORE L1, 4, 4, 7
SFPSTORE L0, 6, 4, 7
```

*Source:* GCC file `rvtt.md`; the example. *Confidence:* measured.

### MSK-048 `v_and` in a loop loses old values

**GCC fault.** A `v_and` stays in force when the loop goes round, so each round starts with fewer lanes on.

`rvtt_live` visits the first part of the body again for the next round, sees more steps than the first time, and marks every assignment there. The mark is
meant to keep the old value, but it makes the pass drop it.

An assignment loses its old value, whatever MSK-041 says, exactly when all of this holds:

| # | Condition | Exactly |
|---|---|---|
| 1 | The loop is still a loop when the pass runs | An unrolled one is right |
| 2 | Some `v_and` in the loop is not inside a `v_if` or `v_block` that is itself in the loop | It may come before or after the assignment |
| 3 | The assignment stands in the first part of the body: from its start to the first C++ branch or inner loop | If an inner loop starts there, its own first part counts for both. Assignments inside a complete `v_if` in that part are hit too |

| Topic | Fact |
|---|---|
| Lanes that are off | then hold whatever the register of the result held before |
| An assignment that reads the old value, such as `x = x + 1` | can come out right by luck, because result and old value share a register |
| Assignments behind a C++ branch in the body, or after the loop | are right |
| A complete `v_if` in place of the `v_and` | is right too: that is the way to avoid the fault |
| 7.67.0 and 7.76.0 | have the same fault |
| Which of these loops GCC accepts at all | MSK-060 |
| LLVM | must keep the value (ADR-012) |
| Shown on the simulator | `checks/S2/sim/meaning/loop_v_and.cc` shows the wrong lanes |

```cpp MSK-048
extern int n;
void f() {
  vInt a = dst_reg[0], b = dst_reg[1], x = dst_reg[2];
  v_if (a < 0) { int i = 0; do { v_and (b < 0); x = b + 1; } while (++i < n); } v_endif;
  dst_reg[3] = x;
}
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L0, 2, 4, 7
SFPLOAD L2, 4, 4, 7
SFPSETCC L1, 0, 0
lui a5,%hi(n)
lw a4,%lo(n)(a5)
li a5,0
.L1:
SFPSETCC L0, 0, 0
SFPIADD L1, L0, 1, 5
addi a5,a5,1
bgt a4,a5,.L1
SFPENCC 3, 10
SFPSTORE L1, 6, 4, 7
```

A `v_if` next to the `v_and`: `t = b` has no `LV`, so `t` is wrong where `c >= 0`.

```cpp MSK-048/inner_if
extern int n;
void f() {
  vInt a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
  v_if (a < 0) {
    int i = 0;
    do { vInt t = a; v_if (c < 0) { t = b; } v_endif; dst_reg[3] = t; v_and (b < 0); } while (++i < n);
  } v_endif;
}
```
```asm
SFPLOAD L2, 0, 4, 7
SFPLOAD L0, 2, 4, 7
SFPLOAD L1, 4, 4, 7
SFPSETCC L2, 0, 0
lui a5,%hi(n)
lw a4,%lo(n)(a5)
li a5,0
.L1:
SFPPUSHC 0
SFPSETCC L1, 0, 0
SFPPOPC 0
SFPSTORE L0, 6, 4, 7
SFPSETCC L0, 0, 0
addi a5,a5,1
bgt a4,a5,.L1
SFPENCC 3, 10
```

Behind a C++ branch the old value stays:

```cpp MSK-048/behind_branch
extern int n;
extern volatile bool q;
void f() {
  vInt a = dst_reg[0], b = dst_reg[1], x = dst_reg[2];
  v_if (a < 0) { int i = 0; do { v_and (b < 0); if (q) dst_reg[4] = a; x = b + 1; } while (++i < n); } v_endif;
  dst_reg[3] = x;
}
```
```asm
SFPLOAD L2, 0, 4, 7
SFPLOAD L1, 2, 4, 7
SFPLOAD L0, 4, 4, 7
SFPSETCC L2, 0, 0
lui a5,%hi(n)
lw a2,%lo(n)(a5)
lui a3,%hi(q)
li a5,0
.L1:
SFPSETCC L1, 0, 0
lbu a4,%lo(q)(a3)
beq a4,zero,.L2
SFPSTORE L2, 8, 4, 7
.L2:
SFPIADD L0, L1, 1, 5 # LV:L0
addi a5,a5,1
bgt a2,a5,.L1
SFPENCC 3, 10
SFPSTORE L0, 6, 4, 7
```

With a complete `v_if` it is right:

```cpp MSK-048/v_if
extern int n;
void f() {
  vInt a = dst_reg[0], b = dst_reg[1], x = dst_reg[2];
  v_if (a < 0) { int i = 0; do { v_if (b < 0) { x = b + 1; } v_endif; } while (++i < n); } v_endif;
  dst_reg[3] = x;
}
```
```asm
SFPLOAD L2, 0, 4, 7
SFPLOAD L1, 2, 4, 7
SFPLOAD L0, 4, 4, 7
SFPSETCC L2, 0, 0
lui a5,%hi(n)
lw a4,%lo(n)(a5)
li a5,0
.L1:
SFPPUSHC 0
SFPSETCC L1, 0, 0
SFPIADD L0, L1, 1, 5 # LV:L0
SFPPOPC 0
addi a5,a5,1
bgt a4,a5,.L1
SFPENCC 3, 10
SFPSTORE L0, 6, 4, 7
```

*Source:* GCC file `gimple-rvtt-live.cc`; the examples. *Confidence:* measured.

## Clean-up of mask instructions

Pass `rvtt_cc` does two things and nothing else. It never removes a compare, a `compc`, or a condition with an empty body.

### MSK-050 The outermost push

The outermost `pushc` is removed, and the matching `popc` becomes `SFPENCC 3, 10`. This relies on MSK-002: outside, all lanes are on.

`compc` at this level then works against an empty stack, which counts as all lanes on. A condition whose results nobody uses still leaves its
compare and the `SFPENCC`.

```cpp MSK-050
vInt a = dst_reg[0], r = 0;
v_if (a < 0) { r = 1; } v_else { r = 2; } v_endif;
dst_reg[1] = r;
v_if (a < 5) { r = 3; } v_endif;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPSETCC L0, 0, 0
SFPMOV L1, L9, 2
SFPLOADI L1, 1, 2 # LV:L1
SFPCOMPC
SFPLOADI L1, 2, 2 # LV:L1
SFPENCC 3, 10
SFPSTORE L1, 2, 4, 7
SFPIADD L0, L0, -5, 1
SFPENCC 3, 10
```

*Source:* GCC file `gimple-rvtt-cc.cc`; the example. *Confidence:* measured.

### MSK-051 An inner condition at the end of the outer one

An inner `pushc` and `popc` are both removed when all of these hold:

| # | Condition |
|---|---|
| 1 | Between the inner `popc` and the next outer `popc` there is no Tensix instruction and no call |
| 2 | There is no `compc` between the inner `pushc` and `popc` at the inner level, so no `v_else`, no `v_elseif` and no `\|\|` written at that level |
| 3 | The inner `pushc`, the inner `popc` and the outer `popc` are in one basic block |

The outer `popc` or `SFPENCC` then ends both. The rule is applied again to the level above.

For condition 2, the push that a `v_elseif` makes for itself is a level of its own. It goes if nothing at that level has a `compc`. The push of the `v_if` in front of it
stays, if that is an inner one.

```cpp MSK-051
vInt a = dst_reg[0], b = dst_reg[1], r = 0;
v_if (a < 0) { r = 1; v_if (b < 0) { r = 2; v_if (b < a) { r = 3; } v_endif; } v_endif; } v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L2, 2, 4, 7
SFPSETCC L1, 0, 0
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPSETCC L2, 0, 0
SFPLOADI L0, 2, 2 # LV:L0
SFPIADD L1, L2, 0, 2
SFPLOADI L0, 3, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```
```cpp MSK-051/not
vInt a = dst_reg[0], b = dst_reg[1], r = 0;
v_if (a < 0) { v_if (b < 0 || b == 9) { r = 2; } v_endif; } v_endif;
v_if (a < 0) { v_if (b < 0) { r = 3; } v_endif; r = r + 1; } v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L2, 0, 4, 7
SFPLOAD L1, 2, 4, 7
SFPSETCC L2, 0, 0
SFPPUSHC 0
SFPSETCC L1, 0, 4
SFPIADD L0, L1, -9, 5
SFPSETCC L0, 0, 2
SFPCOMPC
SFPMOV L0, L9, 2
SFPLOADI L0, 2, 2 # LV:L0
SFPPOPC 0
SFPENCC 3, 10
SFPSETCC L2, 0, 0
SFPPUSHC 0
SFPSETCC L1, 0, 0
SFPLOADI L0, 3, 2 # LV:L0
SFPPOPC 0
SFPIADD L0, L0, 1, 5 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```
```cpp MSK-051/elseif
vInt a = dst_reg[0], b = dst_reg[1], r = 0;
v_if (b < 0) {
  v_if (a < 0) { r = 1; } v_elseif (a < 5) { r = 2; } v_endif;
} v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L0, 2, 4, 7
SFPSETCC L0, 0, 0
SFPPUSHC 0
SFPSETCC L1, 0, 0
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPCOMPC
SFPIADD L1, L1, -5, 1
SFPLOADI L0, 2, 2 # LV:L0
SFPPOPC 0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```

*Source:* GCC file `gimple-rvtt-cc.cc`; the examples. *Confidence:* measured.

## Limits and errors

### MSK-060 Control flow

The steps of one `v_if` must follow each other in one order on every path. GCC rejects a program that jumps out of or into a condition, has a `v_and`
under a C++ `if` inside the condition, or returns from inside.

| A `v_and` in a loop inside the condition | GCC 7.94.0 |
|---|---|
| GCC can see that it runs at least once on every path through the loop: in a `do while`, or in a `for` with a constant number of rounds | accepts it, also several in a row |
| in a loop that may run zero times, such as `for (int i = 0; i < n; i++)` | rejects it. A test of `n > 0` in front helps if the optimiser uses it |
| behind a `break` or `continue` | rejects it |

The reason for both refusals: the next step then has two possible steps before it.

An accepted loop can still give wrong lanes (MSK-048).

| Other forms | GCC 7.94.0 |
|---|---|
| A complete C++ `if` or loop in a body | It is legal, but GCC refuses some of these programs (MSK-068) |
| Some jumps out of a condition | crash GCC in place of the error (MSK-067) |

7.76.0 and 7.67.0 accept every loop with `v_and`, and every `continue`, `break` and `goto` out of a condition, that we tried with them.

```cpp MSK-060 out=err
vInt a = dst_reg[0], r = 0;
v_if (a == 0) { r = 1; return; } v_endif;
dst_reg[1] = r;
```
```text
sfpi_funcs.h: error: unexpectedly terminated 'v_if' sequence
```
```cpp MSK-060/if out=err
extern bool c;
void f() {
  vInt a = dst_reg[0], r = 0;
  v_if (a == 0) { if (c) { v_and (a > 1); r = 2; } } v_endif;
  dst_reg[1] = r;
}
```
```text
sfpi_funcs.h: error: unexpected 'v_if' sequence ordering
```

```cpp MSK-060/loop_may_be_empty out=err
extern int n;
void f() {
  vInt a = dst_reg[0], b = dst_reg[1];
  v_if (a < 0) { for (int i = 0; i < n; i++) { v_and (b < i); } dst_reg[2] = a; } v_endif;
}
```
```text
sfpi_funcs.h: error: unexpected 'v_if' sequence ordering
```
```cpp MSK-060/loop
void f() {
  vInt a = dst_reg[0], b = dst_reg[1];
  v_if (a < 0) { for (int i = 0; i < 20; i++) { v_and (b < 0); } dst_reg[2] = a; } v_endif;
}
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L0, 2, 4, 7
SFPSETCC L1, 0, 0
li a5,20
.L1:
SFPSETCC L0, 0, 0
addi a5,a5,-1
bne a5,zero,.L1
SFPSTORE L1, 4, 4, 7
SFPENCC 3, 10
```

*Source:* GCC file `gimple-rvtt-pred.cc`; the examples. *Confidence:* measured.

### MSK-061 The stack holds 8 entries, and GCC does not check

After MSK-050 the outermost level costs no entry. Each `v_if` inside another, each `v_elseif` and each fence (MSK-033) costs one while
it is active.

| Form | Works | Does not |
|---|---|---|
| nested `v_if` | 9 | 10 |
| one `v_if` with `v_elseif` | 8 of them | 9 |
| with `-mno-tt-tensix-optimize-cc` | one fewer in both | |

GCC compiles the larger ones without a word. On the simulator they stop with a stack overflow. The programs over the limit are in `checks/S2/sim/overflow/`.

*Source:* instruction documents, `SFPPUSHC.md`; simulator runs `nest9` and `chain8` in `checks/S2/sim/`, `nest10` and `chain9` in its folder `overflow/`. *Confidence:* measured.
Example: none here, they are in the simulator run.

### MSK-062 Calls inside a condition

A function that is not inlined starts under the caller's mask, and does not know it.

| The function | What goes wrong |
|---|---|
| loads something itself | The loads work only in those lanes |
| uses conditions itself | Its `SFPENCC` turns all lanes on, and the rest of the caller's branch runs in all lanes |
| uses the caller's vector registers | GCC counts L0 to L7 as preserved by every call, but no function saves them |

In the example `f` keeps `a` in L0 across the call, `g` overwrites L0, and the store in `f` then writes all lanes.

```cpp MSK-062
[[gnu::noinline]] void g() { vInt b = dst_reg[4]; v_if (b < 0) { dst_reg[5] = b; } v_endif; }
void f() {
  vInt a = dst_reg[0];
  v_if (a < 0) { g(); dst_reg[1] = a; } v_endif;
}
```
```asm
_Z1gv:
SFPLOAD L0, 8, 4, 7
SFPSETCC L0, 0, 0
SFPSTORE L0, 10, 4, 7
SFPENCC 3, 10
_Z1fv:
addi sp,sp,-16
sw ra,12(sp)
SFPLOAD L0, 0, 4, 7
SFPSETCC L0, 0, 0
call _Z1gv
SFPSTORE L0, 2, 4, 7
SFPENCC 3, 10
lw ra,12(sp)
addi sp,sp,16
jr ra
```

*Source:* GCC file `../riscv.h` (register classes); the example; simulator run `checks/S2/sim/call_in_if.cc`. *Confidence:* measured. This is a fault of
GCC that produces wrong results without a message.

LLVM does not copy it: it reports an error, with function and line, for a call inside a condition that is not inlined and can change the lanes that are on (ADR-013).

### MSK-063 GCC crashes on `x && (y || z)`

GCC 7.94.0 builds no condition that needs a fence (MSK-033), at any optimisation level from `-O1` on. 7.67.0 builds all examples.

| The condition | GCC 7.94.0 |
|---|---|
| `x && (y \|\| z)`, `x \|\| (y && z)`, `(w \|\| x) && (y \|\| z)` | stops with an internal error, in PAS-cc |
| the same with `-mno-tt-tensix-optimize-cc`, so without that pass | an error about an invalid argument to a builtin |
| `is_nan`, `is_inf` or `is_normal` on the right of an `\|\|`, or with a `!` on the right of an `&&` | errors about a compare outside of a condition, though the program is right |
| the same three alone, on the left, or without a `!` on the right of an `&&` | builds: no fence is needed |

Generated programs that must build with GCC have to avoid such conditions: put the complemented part on the left, or nest the conditions.

```cpp MSK-063
vInt a = dst_reg[0], b = dst_reg[1], r = 0;
v_if (a < 0 && (b < 0 || b == 5)) { r = 1; } v_endif;
dst_reg[2] = r;
```
```asm
(refused)
1: internal compiler error: in process_block_stmts, at config/riscv/tt/gimple-rvtt-cc.cc:145
```

```cpp MSK-063/no_cc out=err -mno-tt-tensix-optimize-cc
vInt a = dst_reg[0], b = dst_reg[1], r = 0;
v_if (a < 0 && (b < 0 || b == 5)) { r = 1; } v_endif;
dst_reg[2] = r;
```
```text
sfpi_funcs.h: error: invalid argument to built-in function
```

```cpp MSK-063/is_inf out=err
vFloat v = dst_reg[0], w = dst_reg[1];
v_if (w < 0.0f || is_inf(v)) { dst_reg[2] = v; } v_endif;
```
```text
sfpi_funcs.h: error: malformed program, sfpsetcc outside of pushc/popc
sfpi_funcs.h: error: malformed program, sfpcompc outside of pushc/popc
sfpi_funcs.h: error: malformed program, popc without matching pushc
```

*Source:* GCC files `gimple-rvtt-pred.cc`, `gimple-rvtt-cc.cc`; the example. *Confidence:* measured.

### MSK-064 GCC crashes on long `v_elseif` chains

The loop of MSK-013 is unrolled only while it is short.

| Level | GCC stops with an internal error |
|---|---|
| `-O2` | from 4 `v_elseif` on |
| `-Os` and `-O1` | from 5 on |
| `-O3`, which tt-metal uses for compute kernels unless a kernel asks for another level | not with any tested length (15). MSK-061 then sets the limit |

The failed test is that every way into a block brings the same number of saved masks, as in MSK-067.

```cpp MSK-064
vInt a = dst_reg[0], r = 0;
v_if (a == 0) { r = 1; } v_elseif (a == 1) { r = 2; } v_elseif (a == 2) { r = 3; } v_elseif (a == 3) { r = 4; }
v_elseif (a == 4) { r = 5; } v_endif;
dst_reg[1] = r;
```
```asm
(refused)
1: internal compiler error: in process_block, at config/riscv/tt/gimple-rvtt-live.cc:213
```

*Source:* GCC file `gimple-rvtt-live.cc`; the example. *Confidence:* measured.

### MSK-065 GCC crashes on a run-time 32-bit value assigned in a condition

`r = x`, with `x` a 32-bit integer or `float` known only at run time, as the first use of `x` inside a condition, stops GCC with a
segmentation fault.

The reason is the merge of MSK-045, which does not expect scalar instructions between the two halves of the load.
Loading `x` into a vector before the condition works.

```cpp MSK-065
void f(int x) {
  vInt a = dst_reg[0], r = 0;
  v_if (a < 0) { r = x; } v_endif;
  dst_reg[1] = r;
}
```
```asm
(refused)
1: internal compiler error: Segmentation fault
```
```cpp MSK-065/works
void f(int x) {
  vInt a = dst_reg[0], r = 0, y = x;
  v_if (a < 0) { r = y; } v_endif;
  dst_reg[1] = r;
}
```
```asm
SFPLOAD L1, 0, 4, 7
zext.h a4,a0
li a5, 1895956480 # 1:71020000
add a4,a4,a5
lui a5,%hi(__instrn_buffer)
addi a5,a5,%lo(__instrn_buffer)
sw a4, 0(a5) # 1:SFPLOADI L0, -, 2
srli a0,a0,16
li a4, 1896349696 # 2:71080000
add a0,a0,a4
sw a0, 0(a5) # 2:SFPLOADI L0, -, 8 # LV:L0
SFPSETCC L1, 0, 0
SFPMOV L1, L9, 2
SFPMOV L1, L0, 0 # LV:L1
SFPENCC 3, 10
SFPSTORE L1, 2, 4, 7
```

*Source:* GCC file `gimple-rvtt-live.cc`; the examples. *Confidence:* measured.

### MSK-066 GCC crashes when a value is used again after a kept assignment

If MSK-045 lets the instruction that made `v` write x, GCC deletes `v`, also when `v` is needed later. It then stops with an internal error; which one
depends on the later use.

| Topic | Fact |
|---|---|
| `r = s = a + 2` with two old values | fails for the same reason |
| 7.76.0 and 7.67.0 | also stop on the first example |
| How programs avoid it | by using x in place of `v`, or by putting another instruction between |

LLVM should compile it: x takes the lanes that are on and keeps the others, and `v` stays usable.

```cpp MSK-066 out=err
vInt a = dst_reg[0], r = 3;
v_if (a < 5) { vInt t = a + 2; r = t; dst_reg[2] = t; } v_endif;
dst_reg[1] = r;
```
```text
sfpi_classes.h: internal compiler error: in emit_move_insn, at expr.cc:4636
```
```cpp MSK-066/twice out=err
vInt a = dst_reg[0], r = 3, s = 4;
v_if (a < 5) { r = s = a + 2; } v_endif;
dst_reg[1] = r;
dst_reg[2] = s;
```
```text
1: internal compiler error: in fold_live_assign, at config/riscv/tt/gimple-rvtt-live.cc:521
```

*Source:* GCC file `gimple-rvtt-live.cc`; the examples. *Confidence:* measured.

### MSK-067 GCC crashes on a jump from a condition back to before it

The check of MSK-060 follows the control flow from each part of a `v_if`. It reports an error if the end of the function can be reached without passing
the next part.

A `continue` or `goto` that leads straight back to the start of the same `v_if` never gets there, so it is not seen. The mask is
then still pushed at the start of the loop, and `rvtt_live` stops with an internal error, at every level.

| Program | GCC |
|---|---|
| An endless loop, or a loop where the optimiser knows that it goes round again, as with `i == 7` below | crashes. These are the plain cases |
| The loop may also end there | The error is right |
| A `goto` | may be reported at one level and crash at another, because the optimisers change the control flow first |

The program is wrong, so only the message is at fault. LLVM should report "control flow out of `v_if`".

```cpp MSK-067 out=err
void f(unsigned i) {
  vFloat a = dst_reg[0];
  while (i--) {
    v_if (a < 0.0f) { dst_reg[1] = a; } v_else { if (i == 7) continue; } v_endif;
  }
}
```
```text
1: internal compiler error: in process_block, at config/riscv/tt/gimple-rvtt-live.cc:213
```
```cpp MSK-067/goto out=err -Os
void f(unsigned i) {
  vFloat a = dst_reg[0];
again:;
  v_if (a < 0.0f) { if (i) goto again; dst_reg[1] = a; } v_endif;
}
```
```text
1: internal compiler error: in process_block, at config/riscv/tt/gimple-rvtt-live.cc:213
```
```cpp MSK-067/goto_O2 out=err
void f(unsigned i) {
  vFloat a = dst_reg[0];
again:;
  v_if (a < 0.0f) { if (i) goto again; dst_reg[1] = a; } v_endif;
}
```
```text
sfpi_funcs.h: error: unexpectedly terminated 'v_if' sequence
```
```cpp MSK-067/may_end out=err
extern volatile bool c;
void f(unsigned i) {
  vFloat a = dst_reg[0];
  while (i--) {
    v_if (a < 0.0f) { if (c) continue; dst_reg[1] = a; } v_endif;
  }
}
```
```text
sfpi_funcs.h: error: control flow out of 'v_if' sequence
sfpi_funcs.h: note: next 'v_if' element here
```

*Source:* GCC files `gimple-rvtt-pred.cc`, `gimple-rvtt-live.cc`; the examples. *Confidence:* measured.

### MSK-068 GCC refuses legal programs with a C++ `if` in a condition

The general optimisers run before `rvtt_vif` and may copy part of a `v_if`.

| Step | What happens |
|---|---|
| 1 | A C++ `if` in the body tests something that is tested again later, also by the loop around it. Neither a loop nor `-O3` is needed |
| 2 | The optimisers copy the code between the two tests, and with it the `v_endif` |
| 3 | `rvtt_vif` finds two ends for one `v_if` and reports an error about the order of `v_if`, though the program is right |

| Compiler | Fact |
|---|---|
| `-O1` and `-O2` | This is jump threading: `-fno-thread-jumps` avoids it |
| `-O3` | can also do it by splitting paths |
| `-Os` | did not in our programs |
| 7.76.0 and 7.67.0 | build both programs below, and what they make of the first is right |

The copied code would run correctly: each path still has every step once. Only a pass that looks for the one end of each `v_if` is disturbed.

LLVM has jump threading too. Its mask instructions are not marked against copying, and its passes accept such copies: they follow the control flow, and a push may have a pop on each path (`interfaces.md`, section 6).

```cpp MSK-068 out=err
void f(unsigned i) {
  vFloat a = dst_reg[0];
  v_if (a < 0.0f) { if (i == 7) dst_reg[1] = a; } v_endif;
  if (i == 7) dst_reg[2] = a;
}
```
```text
sfpi_funcs.h: error: multiple 'v_if' fragments follow
sfpi_funcs.h: note: first follower
sfpi_funcs.h: note: second follower
```
```cpp MSK-068/loop out=err -O3
void f(unsigned i) {
  vFloat a = dst_reg[0];
  while (i--) {
    v_if (a < 0.0f) { if (i == 7) dst_reg[1] = a; } v_endif;
  }
}
```
```text
sfpi_funcs.h: error: unexpected 'v_if' sequence ordering
```
```cpp MSK-068/no_threading -fno-thread-jumps
void f(unsigned i) {
  vFloat a = dst_reg[0];
  v_if (a < 0.0f) { if (i == 7) dst_reg[1] = a; } v_endif;
  if (i == 7) dst_reg[2] = a;
}
```
```asm
SFPLOAD L0, 0, 0, 7
SFPGT L9, L0, 0, 1
li a5,7
bne a0,a5,.L1
SFPSTORE L0, 2, 0, 7
.L1:
SFPENCC 3, 10
li a5,7
beq a0,a5,.L2
ret
.L2:
SFPSTORE L0, 4, 0, 7
```
```cpp MSK-068/old sfpi=7.67
void f(unsigned i) {
  vFloat a = dst_reg[0];
  v_if (a < 0.0f) { if (i == 7) dst_reg[1] = a; } v_endif;
  if (i == 7) dst_reg[2] = a;
}
```
```asm
SFPLOAD L0, 0, 0, 7
SFPSETCC L0, 0, 0
li a5,7
beq a0,a5,.L1
SFPENCC 3, 10
ret
.L1:
SFPSTORE L0, 2, 0, 7
SFPENCC 3, 10
SFPSTORE L0, 4, 0, 7
```

*Source:* GCC file `gimple-rvtt-pred.cc`; the examples. *Confidence:* measured.

### MSK-069 GCC crashes when a variable may be read without a value

GCC stops in `gen_reg_rtx` when both of these hold:

1. a variable is declared without a value, and some C++ path leads from there to a read of it without setting it;
2. after the declaration and before the next C++ branch, while the register of the empty variable is still unused, stands an instruction that overwrites
   one of two vector operands. It need not have anything to do with the variable.

| Condition 1: the variable is | Holds |
|---|---|
| never set, or set only in a C++ `if` or in a loop that may run zero times | yes |
| first assigned by `x = x + a` | yes |
| set on every path, set only in a `v_if`, or never read | no, no crash |

| Condition 2: the instruction, in our programs | GCC, if condition 1 holds |
|---|---|
| `a + b`, `a - b`, `-a` and `a ^ b` of whole numbers, shifts by a vector, `setexp` and `setman` with a vector, `a < b` of whole numbers, `f != 1.0f` | crashed |
| one with constants in the instruction, `a & b`, float arithmetic | did not crash |

The optimiser can move the start of the empty variable, so a program may crash at one level only.

| Why | |
|---|---|
| In register allocation | The empty variable gets a register |
| After it, RTL pass `postreload` | sees that this register holds "no value", and writes it where the other instruction says that it has no old value |
| So | That now looks like an old value to keep, for which GCC wants one more register, too late |
| With `-fdisable-rtl-postreload` | all these programs build |

| Topic | Fact |
|---|---|
| How to avoid it | Declare the variable later, or with a value |
| LLVM | may give the variable any value on such a path, but must accept the program |
| 7.67.0 and 7.76.0 | crash on `MSK-069` and `set_on_one_path` too |

```cpp MSK-069
vInt a = dst_reg[0], x;
dst_reg[1] = a + x;
```
```asm
(refused)
4: internal compiler error: in gen_reg_rtx, at emit-rtl.cc:1177
```
```cpp MSK-069/set_in_some_lanes
vInt a = dst_reg[0], x;
v_if (a < 0) { x = 1; } v_endif;
dst_reg[1] = a + x;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPSETCC L0, 0, 0
SFPENCC 3, 10
SFPIADD L0, L0, 1, 5
SFPSTORE L0, 2, 4, 7
```

```cpp MSK-069/set_on_one_path
void f(int n) {
  vInt a = dst_reg[0], b = dst_reg[1], x;
  dst_reg[2] = a + b;
  if (n) x = b;
  dst_reg[3] = x;
}
```
```asm
(refused)
6: internal compiler error: in gen_reg_rtx, at emit-rtl.cc:1177
```
```cpp MSK-069/set_in_loop -Os
void f(int n) {
  vInt a = dst_reg[0], b = dst_reg[1], x;
  dst_reg[2] = a + b;
  for (int i = 0; i < n; i++) x = b;
  dst_reg[3] = x;
}
```
```asm
(refused)
6: internal compiler error: in gen_reg_rtx, at emit-rtl.cc:1177
```
```cpp MSK-069/declared_later
void f(int n) {
  vInt a = dst_reg[0], b = dst_reg[1];
  dst_reg[2] = a + b;
  vInt x;
  if (n) x = b;
  dst_reg[3] = x;
}
```
```asm
SFPLOAD L0, 0, 4, 7
SFPLOAD L1, 2, 4, 7
SFPIADD L0, L1, 0, 4
SFPSTORE L0, 4, 4, 7
beq a0,zero,.L1
SFPMOV L0, L1, 2
.L1:
SFPSTORE L0, 6, 4, 7
```
```cpp MSK-069/no_postreload -fdisable-rtl-postreload
void f(int n) {
  vInt a = dst_reg[0], b = dst_reg[1], x;
  dst_reg[2] = a + b;
  if (n) x = b;
  dst_reg[3] = x;
}
```
```asm
SFPLOAD L0, 0, 4, 7
SFPLOAD L2, 2, 4, 7
SFPIADD L0, L2, 0, 4
SFPSTORE L0, 4, 4, 7
beq a0,zero,.L1
SFPMOV L1, L2, 2
.L1:
SFPSTORE L1, 6, 4, 7
```

*Source:* GCC files `rvtt.md`, `rvtt.cc`; the examples, and variants of them. *Confidence:* measured; the reason is inferred from GCC's dumps and that switch.

### MSK-070 GCC crashes on `x = x` before and in a C++ branch or loop, or overwrites `x` without a message

An assignment of a variable to itself, once before a C++ `if` or loop and once in it. `rvtt_live` drops the old value and leaves two names for one value,
which meet again where the paths join, and later passes of GCC cannot handle that.

| Topic | Fact |
|---|---|
| Place of the crash | It depends on the program and the level: in `insert_value_copy_on_edge`, in `convert_move`, or a segmentation fault |
| The last example | stops in the first at `-O1` and `-O3` and in the second at `-O2` |
| Hidden forms | `swap(x, x)` is one, and with `x = a` in the loop, `a = a` in front is the first |
| Not every such program crashes | Small changes elsewhere can avoid it. Some then give wrong code without a message |
| Not every build | For some the same file crashes in one build and not in the next (FND-048, `checks/v3/gen/found.py`, case `loop_self_copy`) |
| With tree pass `rvtt_live` off | all examples build |
| 7.67.0 and 7.76.0 | crash on the first two, and build the last |

```cpp MSK-070
extern int n;
void f() {
  vInt x = 5;
  x = x;
  if (n) x = x;
  dst_reg[1] = x;
}
```
```asm
(refused)
2: internal compiler error: in insert_value_copy_on_edge, at tree-outof-ssa.cc:339
```
```cpp MSK-070/loop
void f() {
  vInt a = dst_reg[0];
  a = a;
  vInt x = a;
  for (int i = 0; i < 3; i++) { x = a; x = x; }
  dst_reg[1] = x;
}
```
```asm
(refused)
1: internal compiler error: Segmentation fault
```
```cpp MSK-070/swap
void f(int n) {
  vInt x = 1;
  vFloat y = 0.0f;
  x = x;
  if (n) { for (int i = 0; i < 2; i++) { swap(x, x); } }
  else { int m = 4; asm("" : "+r"(m)); for (int i = 0; i < m; i++) y = 0.0f; }
  dst_reg[1] = x;
}
```
```asm
(refused)
1: internal compiler error: in convert_move, at expr.cc:301
```
```cpp MSK-070/no_live -fdisable-tree-rvtt_live
extern int n;
void f() {
  vInt x = 5;
  x = x;
  if (n) x = x;
  dst_reg[1] = x;
}
```
```asm
SFPLOADI L0, 5, 2
SFPSTORE L0, 2, 4, 7
```

*Source:* GCC file `gimple-rvtt-live.cc`; the examples. *Confidence:* measured for the programs and the pass, inferred for the reason.

### MSK-071 GCC gives a use before a C++ `if` the constant from inside it

| Step | What happens |
|---|---|
| 1 | A variable holds 0.0, 1.0 or -1.0 and is used |
| 2 | In a C++ `if` it gets another of these three, and after the `if` it is used again |
| 3 | The first use then has the second constant, whether or not the `if` runs. No message |

`rvtt_live` leaves one register with two definitions, and RTL pass `rvtt_unspec_prop` replaces the use by the
wrong one of the two constants.

Right with either pass off, and with any other constant, because only these three stand in registers of the chip.

`dst_reg[1]` must be -1.0 on every path. In the first example GCC stores `L10`, 1.0. In the second, without `rvtt_live`, it stores -1.0.

```cpp MSK-071
vFloat x = -1.0f;
int n = 0;
asm("" : "+r"(n));
dst_reg[1] = x;
if (n) { x = 1.0f; }
dst_reg[0] = x;
```
```asm
li a5,0
SFPMOV L0, L11, 2
SFPSTORE L10, 2, 0, 7
beq a5,zero,.L1
SFPMOV L0, L10, 2
.L1:
SFPSTORE L0, 0, 0, 7
```

```cpp MSK-071/no_live -fdisable-tree-rvtt_live
vFloat x = -1.0f;
int n = 0;
asm("" : "+r"(n));
dst_reg[1] = x;
if (n) { x = 1.0f; }
dst_reg[0] = x;
```
```asm
li a5,0
SFPMOV L0, L11, 2
SFPSTORE L0, 2, 0, 7
beq a5,zero,.L1
SFPMOV L0, L10, 0 # LV:L0
.L1:
SFPSTORE L0, 0, 0, 7
```

LLVM must keep the value that the variable has at each use (ADR-012).

*Source:* `checks/v3/gen/found.py`, case `constant_from_if` (FND-050), and GCC's dumps before and after the pass. *Confidence:* measured on the simulator for the program, the passes from the dumps.
