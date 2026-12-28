# SFPI 7.67.0, where it differs from 7.94.0

The other documents describe SFPI 7.94.0. Inkling's kernels are built with SFPI 7.67.0.

| About this page | |
|---|---|
| The compiler | Its GCC has the same version number (15.1.0) and the same design. So everything in `masks.md`, `merging.md` and the other pages also holds here, except what this page lists |
| Rules marked *bug* | are wrong results in 7.67.0. LLVM must not copy them |
| Sources | There is no source for this version here. All entries come from SFPI 7.67.0's headers and from running its compiler |
| Examples marked `sfpi=7.67` | are built by it |
| Check V3 | can use it: `checks/S2/gxx-7.67` |

Of the 38 programs in `checks/v3/programs` and `checks/S2/sim/merge` (seed 1):

| Programs | Result |
|---|---|
| one | does not build (`subvec_transp` with 8 operands does not exist) |
| three | give other bits: those with `x * 1.0` and `x * -1.0` |

## Overview

| What | 7.67.0 | 7.94.0 | Rule |
|---|---|---|---|
| Float compares | subtract, then test the difference | `SFPGT`, `SFPLE` | PAS-sfpi767 |
| Integer `==`, `>`, `<=` | subtract, then one or two tests | `SFPLE` twice; `SFPIADD` with operands exchanged | PAS-sfpi767_2 |
| `vSMag` with `<`, `>`, `<=`, `>=` | does not compile | `SFPGT`, `SFPLE` | PAS-sfpi767_2 |
| `x && (y \|\| z)` and the like | works | GCC fails (MSK-063) | PAS-sfpi767_3 |
| `vInt m = a < b;` | works, 1 or 0 | does not compile | BLT-sfpxcondi |
| Merging | fewer rules, constants before multiply-add | | PAS-sfpi767_4 |
| Run-time exponent and sign | wrong register written, *bug* | right | PAS-sfpi767_5 |
| `-a * -b + c` | wrong sign, *bug* | right | PAS-sfpi767_6 |
| Four-operand transpose | damages other values, *bug* | eight operands | PAS-sfpi767_7 |
| `lz(x, LZMode::IgnoreSign)` outside `v_if` | refused, *bug* | refused, *bug* | BLT-sfplz |
| `sfpencc`, `sfpsetcc_i` with mode 8 | do not assemble, *bug* | right; does not exist | BLT-sfpencc_767, BLT-sfpsetcc_i |
| Result of `sfpgt`, `sfple` | only with bit 3 of the mode | bit 3 added by GCC | PAS-sfpi767_8 |
| Reuse of a stored value (PAS-schedule) | no such pass | tree pass `rvtt_schedule` | PAS-sfpi767_9 |

## Builtins

`__builtin_rvtt_` is left out. The type of the pointer is `volatile void *` everywhere, not `volatile unsigned long *`.

| 7.67.0 | 7.94.0 |
|---|---|
| `sfpxvif`, `sfpxbool`, `sfpxcondb`, `sfpxcondi`, `sfpxicmps`, `sfpxicmpv`, `sfpxfcmps`, `sfpxfcmpv`: conditions | `sfpxpred`, `sfpxlogic`, `sfpxcond`, `sfpxcmp` |
| `sfpxiadd_v`, `sfpxiadd_i`, `sfpxiadd_i_lv`: integer sums | `sfpiadd_v`, `sfpiadd_i` directly |
| `sfpsetcc_v(v, mode)`, `sfpsetcc_i(i, mode)` | `sfpsetcc(v, mode)`, none |
| `sfpencc(i, mode)` | `sfpencc(mode, i)`: order exchanged |
| `sfptransp(4 vectors)` gives `vector4` | `sfptransp(8 vectors)` gives `vector8`, with `sfpselect8` |
| `sfpstochrnd_v`, `sfpstochrnd_i` and their `_lv` | `sfpstochrnd_descale_v`, `_descale_i`; without a shift `sfpstochrnd` |
| `sfpwriteconfig_v(v, n)` | `sfpwriteconfig_v(v, mode, n)`, `sfpwriteconfig_i` |
| `sfploadi_lv` modes 0, 1, 2, 4, 9 (high half), 11 (low half) | the halves are modes 8 and 10 |
| `sfplutfp32_6r` modes 2, 3 | 0, 2, 3, 4, 6, 7 |
| `sfplutfp32_3r` any mode | 10, 14 |
| `sfpshft_i`: the distance is `int` | `unsigned` |
| none | `lreg_pressure`, `ttinsn`, `sfpassign`, `sfpconcat2`, `sfpselect8` |

All others have the same operands, modes, checks and instructions as in `builtins.yaml`. `-mcpu=tt-bh-tensix` does not define
`__riscv_xttzbkb` here, and there is no switch for the Quasar `rocc` fix. The passes `iptr_anull`, `vif` and `schedule` do not exist; `expand`
does the work of `vif`, before `immload_combine`.

## PAS-sfpi767 Float compares subtract

Every float compare except those with 0.0 computes the difference with `SFPMAD x, y, -1.0`, then tests it with `SFPSETCC`. Compares with 0.0 test the value itself.

| Compare | Test of the difference |
|---|---|
| `<` | "difference < 0" |
| `>=` | "not" |
| `==`, `!=` | for zero |
| `>` | "not < 0" and then "not zero" |
| `<=` | `>` followed by `SFPCOMPC` inside its own push |

The results differ from 7.94.0 in special cases:

| Operands | Result |
|---|---|
| Their difference is a denormal | It counts as 0, so very small numbers that are not equal can compare equal |
| Either is a NaN, or both are the same infinity | `>` and `>=` hold and `<`, `<=` and `==` do not. So infinity is not equal to itself |

```cpp PAS-sfpi767 sfpi=7.67
vFloat a = dst_reg[0], b = dst_reg[1];
v_if (a < b) { dst_reg[2] = a; } v_endif;
```

```asm
SFPLOAD L1, 0, 0, 7
SFPLOAD L0, 2, 0, 7
SFPMAD L0, L0, L11, L1, 0
SFPSETCC L0, 0, 0
SFPSTORE L1, 4, 0, 7
SFPENCC 3, 10
```

```cpp PAS-sfpi767/greater sfpi=7.67
vFloat a = dst_reg[0], b = dst_reg[1];
v_if (a > 3.5f) { dst_reg[2] = a; } v_endif;
```

```asm
SFPLOAD L1, 0, 0, 7
SFPLOAD L0, 2, 0, 7
SFPLOADI L0, 16480, 0
SFPMAD L0, L0, L11, L1, 0
SFPSETCC L0, 0, 4
SFPSETCC L0, 0, 2
SFPSTORE L1, 4, 0, 7
SFPENCC 3, 10
```

```cpp PAS-sfpi767/less-equal sfpi=7.67
vFloat a = dst_reg[0], b = dst_reg[1];
v_if (a <= b) { dst_reg[2] = a; } v_endif;
```

```asm
SFPLOAD L1, 0, 0, 7
SFPLOAD L0, 2, 0, 7
SFPMAD L0, L0, L11, L1, 0
SFPSETCC L0, 0, 4
SFPSETCC L0, 0, 2
SFPCOMPC
SFPSTORE L1, 4, 0, 7
SFPENCC 3, 10
```

```cpp PAS-sfpi767/equal sfpi=7.67
vFloat a = dst_reg[0], b = dst_reg[1];
v_if (a == b) { dst_reg[2] = a; } v_endif;
```

```asm
SFPLOAD L1, 0, 0, 7
SFPLOAD L0, 2, 0, 7
SFPMAD L0, L0, L11, L1, 0
SFPSETCC L0, 0, 6
SFPSTORE L1, 4, 0, 7
SFPENCC 3, 10
```

```cpp PAS-sfpi767/zero sfpi=7.67
vFloat a = dst_reg[0], b = dst_reg[1];
v_if (a > 0.0f) { dst_reg[2] = a; } v_endif;
```

```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPSETCC L0, 0, 4
SFPSETCC L0, 0, 2
SFPSTORE L0, 4, 0, 7
SFPENCC 3, 10
```

*Source:* the examples; simulator run `checks/S2/sim/sfpi-7.67/float_special.cc`. *Confidence:* measured.

## PAS-sfpi767_2 Integer compares

| Compare | 7.67.0 |
|---|---|
| `<`, `>=`, `!=` | as in 7.94.0 |
| `==` | subtracts and tests for zero |
| `>` | "difference >= 0" and then "not zero" |
| `<=` | the same with `SFPCOMPC` in its own push |
| with a constant of 12 bits | It goes into `SFPIADD` as its negative, so no register is loaded |
| `vSMag` | has only `==` and `!=` |

As a condition of its own, each compare gives the same lanes as in 7.94.0, with one exception: `a > b` can differ when the subtraction overflows, because 7.94.0 computes b - a and this one a - b.

Inside another condition, or behind an earlier arm, `a <= b` can also turn on lanes that were off: PAS-sfpi767_10.

```cpp PAS-sfpi767_2 sfpi=7.67
vInt a = dst_reg[0], b = dst_reg[1];
v_if (a > b) { dst_reg[2] = a; } v_endif;
```

```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L0, 2, 4, 7
SFPIADD L0, L1, 0, 10
SFPSETCC L0, 0, 2
SFPSTORE L1, 4, 4, 7
SFPENCC 3, 10
```

```cpp PAS-sfpi767_2/constant sfpi=7.67
vInt a = dst_reg[0], b = dst_reg[1];
v_if (a > 5) { dst_reg[2] = a; } v_endif;
```

```asm
SFPLOAD L0, 0, 4, 7
SFPLOAD L1, 2, 4, 7
SFPIADD L1, L0, -5, 9
SFPSETCC L1, 0, 2
SFPSTORE L0, 4, 4, 7
SFPENCC 3, 10
```

```cpp PAS-sfpi767_2/equal sfpi=7.67
vInt a = dst_reg[0], b = dst_reg[1];
v_if (a == b) { dst_reg[2] = a; } v_endif;
```

```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L0, 2, 4, 7
SFPIADD L0, L1, 0, 6
SFPSETCC L0, 0, 6
SFPSTORE L1, 4, 4, 7
SFPENCC 3, 10
```

```cpp PAS-sfpi767_2/sum sfpi=7.67
vInt a = dst_reg[0], b = dst_reg[1];
v_if (a + 5 < 0) { dst_reg[2] = a; } v_endif;
```

```asm
SFPLOAD L0, 0, 4, 7
SFPLOAD L1, 2, 4, 7
SFPIADD L1, L0, 5, 5
SFPSETCC L1, 0, 0
SFPSTORE L0, 4, 4, 7
SFPENCC 3, 10
```

*Source:* the example. *Confidence:* measured.

## PAS-sfpi767_3 Conditions that 7.94.0 cannot compile

When an "or" is inside an "and", the inner condition is computed as a number in a register: 1, set to 0 inside a push in the lanes where it holds. After the pop `SFPSETCC` tests it for 0.

It needs one more register. 7.94.0 fails on these (MSK-063). LLVM can use this form.

```cpp PAS-sfpi767_3 sfpi=7.67
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
v_if (a < 0.0f && (b < 0.0f || c < 0.0f)) { dst_reg[3] = a; } v_endif;
```

```asm
SFPLOAD L1, 0, 0, 7
SFPLOAD L3, 2, 0, 7
SFPLOAD L2, 4, 0, 7
SFPSETCC L1, 0, 0
SFPLOADI L0, 1, 4
SFPPUSHC 0
SFPSETCC L3, 0, 4
SFPSETCC L2, 0, 4
SFPCOMPC
SFPLOADI L0, 0, 4 # LV:L0
SFPPOPC 0
SFPSETCC L0, 0, 6
SFPSTORE L1, 6, 0, 7
SFPENCC 3, 10
```

*Source:* the example. *Confidence:* measured.

## PAS-sfpi767_4 Merging

Compared with `merging.md`:

| Rules | 7.67.0 |
|---|---|
| MRG-001 to MRG-010 | do not exist: `x + 0`, `x * 1.0`, `-(-x)` and the like stay |
| MRG-011 and MRG-013 | do not exist: `x - 0.5` loads 0.5 and subtracts. A constant that is negative itself (`x * -0.5`) is merged |
| MRG-012 and MRG-014 | come first, against MRG-108: a product with a short constant becomes `SFPMULI` and a sum with one `SFPADDI`, even if the other half could have made an `SFPMAD`. The result is rounded twice |
| MRG-015 and MRG-016 | exist. For two negated factors see PAS-sfpi767_6 |
| MRG-017 to MRG-023 and MRG-026 | exist |
| MRG-025 | does not exist for sums written in the program: compare after `SFPIADD` is a separate `SFPSETCC` |
| MRG-107 | Only the first operand is tried: in `p + b * d`, where p is a product that is used again, nothing is merged |
| MRG-109 | There is no pressure count, as `lreg_pressure` does not exist |

```cpp PAS-sfpi767_4/mul-add sfpi=7.67
vFloat a = dst_reg[0], b = dst_reg[1];
dst_reg[2] = a * 0.5f + b;
dst_reg[3] = a * b + 0.5f;
dst_reg[4] = a * b - a;
```

```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPMOV L2, L0, 2
SFPMULI L2, 16128, 0
SFPADD L2, L2, L1, 0
SFPSTORE L2, 4, 0, 7
SFPMUL L2, L0, L1, 0
SFPADDI L2, 16128, 0
SFPSTORE L2, 6, 0, 7
SFPMAD L0, L0, L1, L0, 2
SFPSTORE L0, 8, 0, 7
```

```cpp PAS-sfpi767_4/constants sfpi=7.67
vFloat a = dst_reg[0], b = dst_reg[1];
dst_reg[2] = a - 0.5f;
dst_reg[3] = a * -0.5f;
```

```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPLOADI L1, 16128, 0
SFPADD L1, L1, L0, 1
SFPSTORE L1, 4, 0, 7
SFPMULI L0, 48896, 0
SFPSTORE L0, 6, 0, 7
```

```cpp PAS-sfpi767_4 sfpi=7.67
vFloat a = dst_reg[0], b = dst_reg[1];
dst_reg[2] = a * 1.0f;
dst_reg[3] = -(-b);
```

```asm
SFPLOAD L1, 0, 0, 7
SFPLOAD L0, 2, 0, 7
SFPMUL L1, L1, L10, 0
SFPSTORE L1, 4, 0, 7
SFPMOV L0, L0, 1
SFPMOV L0, L0, 1
SFPSTORE L0, 6, 0, 7
```

*Source:* every example of `merging.md` built with this compiler; the examples here. *Confidence:* measured.

## PAS-sfpi767_5 Bug: run-time exponent and sign write the wrong register

| Topic | Fact |
|---|---|
| Builtins | `sfpsetexp_i`, `sfpsetsgn_i`, `sfpdivp2` and their `_lv` forms with a value known only at run time. SFPI's `setexp(v, n)` and `setsgn(v, n)` with a variable n are hit |
| Fault | The registers of source and result have changed places in the word. So the source is overwritten and the result is not written |
| Right | only if both are the same register |
| The assembly comment | shows what was meant |
| In the example | the comment says `SFPSETEXP L2, L0`, whose word is `0x82000021`, but `0x82000201` is issued, which is `SFPSETEXP L0, L2` |

```cpp PAS-sfpi767_5 sfpi=7.67
extern unsigned n;
void f() {
  vFloat a = dst_reg[0], b = dst_reg[1];
  dst_reg[2] = setexp(a, n);
  dst_reg[3] = a;
  dst_reg[4] = b;
}
```

```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
lui a5,%hi(n)
lw a5,%lo(n)(a5)
li a4, 2181038593 # 2:82000201
andi a5,a5,255
slli a5,a5,12
add a5,a5,a4
lui a4,%hi(__instrn_buffer)
sw a5, %lo(__instrn_buffer)(a4) # 2:SFPSETEXP L2, L0, a5, 1 # LV:L2
SFPSTORE L2, 4, 0, 7
SFPSTORE L0, 6, 0, 7
SFPSTORE L1, 8, 0, 7
```

*Source:* the example; `checks/S2/sim/sfpi-7.67/run_time_exp.cc`, 64 lanes wrong on the simulator. *Confidence:* measured.

## PAS-sfpi767_6 Bug: two negated factors

For `-a * -b` both minus signs go into the mode, which becomes 3. Bit 0 negates the product, but bit 1 negates what is added.

| Source | 7.67.0 |
|---|---|
| `-a * -b + c` | is computed as -(a * b) - c |
| `-a * -b` alone | gets the wrong sign too |

7.94.0 lets the signs cancel (MRG-015).

```cpp PAS-sfpi767_6 sfpi=7.67
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
dst_reg[3] = -a * -b + c;
dst_reg[4] = -a * -b;
```

```asm
SFPLOAD L2, 0, 0, 7
SFPLOAD L0, 2, 0, 7
SFPLOAD L1, 4, 0, 7
SFPMAD L1, L0, L2, L1, 3
SFPSTORE L1, 6, 0, 7
SFPMUL L0, L0, L2, 3
SFPSTORE L0, 8, 0, 7
```

*Source:* the example; `checks/S2/sim/sfpi-7.67/neg_neg_mad.cc`, wrong on the simulator. *Confidence:* measured.

## PAS-sfpi767_7 Bug: transpose damages L4 to L7

`sfptransp` has four operands in L0 to L3 and four results in the same. The instruction also transposes L4 to L7. GCC does not know it: values that are live across the call and sit there come back transposed, as `e` in the example.

With 7.67.0's header, LLVM must treat L4 to L7 as overwritten.

```cpp PAS-sfpi767_7 sfpi=7.67
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2], d = dst_reg[3], e = dst_reg[4];
subvec_transp(a, b, c, d);
dst_reg[5] = a; dst_reg[6] = b; dst_reg[7] = c; dst_reg[8] = d;
dst_reg[9] = e;
```

```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPLOAD L2, 4, 0, 7
SFPLOAD L3, 6, 0, 7
SFPLOAD L4, 8, 0, 7
SFPTRANSP
SFPSTORE L0, 10, 0, 7
SFPSTORE L1, 12, 0, 7
SFPSTORE L2, 14, 0, 7
SFPSTORE L3, 16, 0, 7
SFPSTORE L4, 18, 0, 7
```

*Source:* the example; `checks/S2/sim/sfpi-7.67/transpose.cc`, 72 lanes wrong on the simulator. *Confidence:* measured.

## PAS-sfpi767_8 sfpgt and sfple give a value only with bit 3

The mode goes into the instruction as it is. Without bit 3 the register is not written, and the "result" is the first operand unchanged.

```cpp PAS-sfpi767_8 sfpi=7.67
vFloat a = dst_reg[0], b = dst_reg[1];
dst_reg[2] = vInt(__builtin_rvtt_sfpgt(a.get(), b.get(), 8));
dst_reg[3] = vInt(__builtin_rvtt_sfpgt(a.get(), b.get(), 0));
```

```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPMOV L2, L0, 2
SFPGT L2, L1, 0, 8
SFPSTORE L2, 4, 4, 7
SFPGT L0, L1, 0, 0
SFPSTORE L0, 6, 4, 7
```

*Source:* the example; instruction document of `SFPGT`. *Confidence:* measured.

## PAS-sfpi767_9 No reuse of stored values

A load after a store to the same place is always done.

```cpp PAS-sfpi767_9 sfpi=7.67
vFloat a = dst_reg[0];
dst_reg[1] = a;
vFloat b = dst_reg[1];
dst_reg[2] = b * b;
```

```asm
SFPLOAD L0, 0, 0, 7
SFPSTORE L0, 2, 0, 7
SFPLOAD L0, 2, 0, 7
SFPMUL L0, L0, L0, 0
SFPSTORE L0, 4, 0, 7
```

*Source:* the example. *Confidence:* measured.

## PAS-sfpi767_10 Bug: an integer `a <= b` inside another condition

This is about the lanes that were off before the compare. In the lanes that were on, the compare is right (PAS-sfpi767_2).

The condition `a <= b` on integers ends in an `SFPCOMPC`, which turns the lanes over within the level that the last `SFPPUSHC` opened.

If a `v_if (a <= b)` is the last thing in another condition, or a `v_elseif (a <= b)` has no `v_else`, no `SFPPUSHC` stands in
front of it. Then lanes that the outer condition, or an earlier arm, had taken come on again.

A statement after the inner `v_endif`, or a `v_else`, avoids it. 7.94.0 is right (FND-060).

```cpp PAS-sfpi767_10 sfpi=7.67
vInt a = dst_reg[0], b = dst_reg[1], r = 3;
v_if (b < 0) { v_if (a <= 0) { r = 1; } v_endif; } v_endif;
dst_reg[2] = r;
```

```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L2, 2, 4, 7
SFPLOADI L0, 3, 2
SFPSETCC L2, 0, 0
SFPSETCC L1, 0, 4
SFPSETCC L1, 0, 2
SFPCOMPC
SFPLOADI L0, 1, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```

*Source:* the example; `docs/repro/gcc-faults/767-nested-le`, wrong on the simulator. *Confidence:* measured.

## The builtins that only 7.67.0 has

They are in `builtins.yaml`, marked `sfpi: 7.67.0`. The names that end in `_767` are builtins that both versions have, with other operands here.
