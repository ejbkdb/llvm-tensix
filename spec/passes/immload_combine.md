# rvtt_immload_combine: put a loaded constant into the instruction

| Topic | Fact |
|---|---|
| Place | Tree pass 12. After PAS-vif, because the subtractions of compares are new |
| Does nothing when | no vector-form builtin with a constant operand |
| With the pass off | Same results, one more instruction and register for each case |
| GCC file | `gimple-rvtt-immvar.cc` |

The opposite of PAS-immvar_expand, for constants that turned out small.

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-immload_combine Last operand

| Topic | Rule |
|---|---|
| Builtins | `sfpiadd_v`, `sfpsetman_v` and `sfpwriteconfig_v`, plain or keeping old lanes |
| The immediate form is used | if the last operand is a constant that fits it, and the mode exists there |
| A constant is | one `SFPLOADI` in mode 0, 2 or 4, or `L9` |
| The load | is removed if nobody else uses it |

**GCC fault with `sfpsetman_v`** (FND-035): the constant goes into the immediate as it is, but the chip shifts that immediate left by 11. So the
9 below becomes the mantissa 0x4800. With the pass off it is 9, which is right. The rule for LLVM is in `BLT-sfpsetman_i`.

```cpp PAS-immload_combine
vInt a = dst_reg[0], k = 5, r = 0;
v_if (a < k) { r = 1; } v_endif;
dst_reg[1] = r;
dst_reg[2] = k;
vFloat m = dst_reg[1];
dst_reg[3] = setman(m, vUInt(9));
```
```asm
SFPLOAD L0, 0, 4, 7
SFPLOADI L1, 5, 2
SFPIADD L0, L0, -5, 1
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 2, 4, 7
SFPSTORE L1, 4, 4, 7
SFPLOAD L0, 2, 0, 7
SFPSETMAN L0, L0, 9, 1
SFPSTORE L0, 6, 0, 7
```

The same with the pass off:

```cpp PAS-immload_combine/off -fdisable-tree-rvtt_immload_combine
vInt a = dst_reg[0], k = 5, r = 0;
v_if (a < k) { r = 1; } v_endif;
dst_reg[1] = r;
dst_reg[2] = k;
vFloat m = dst_reg[1];
dst_reg[3] = setman(m, vUInt(9));
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOADI L0, 5, 2
SFPMOV L2, L0, 2
SFPIADD L2, L1, 0, 2
SFPMOV L1, L9, 2
SFPLOADI L1, 1, 2 # LV:L1
SFPENCC 3, 10
SFPSTORE L1, 2, 4, 7
SFPSTORE L0, 4, 4, 7
SFPLOAD L1, 2, 0, 7
SFPLOADI L0, 9, 2
SFPSETMAN L0, L1, 0, 0
SFPSTORE L0, 6, 0, 7
```

*Source:* GCC file `gimple-rvtt-immvar.cc`; the example. *Confidence:* measured.

## PAS-immload_combine_2 First operand of an addition

For `sfpiadd_v` the first operand is tried first. In a subtraction (mode bit 1: second minus first) the constant is negated. So x - k becomes the addition of -k. k - x does not fit and stays.

```cpp PAS-immload_combine_2
vInt a = dst_reg[0], k = 5;
dst_reg[1] = a - k;
dst_reg[2] = k - a;
dst_reg[3] = k + a;
dst_reg[4] = a - vInt(-2048);
```
```asm
SFPLOAD L0, 0, 4, 7
SFPLOADI L2, 5, 2
SFPIADD L1, L0, -5, 5
SFPSTORE L1, 2, 4, 7
SFPMOV L1, L0, 2
SFPIADD L1, L2, 0, 6
SFPSTORE L1, 4, 4, 7
SFPIADD L1, L0, 5, 5
SFPSTORE L1, 6, 4, 7
SFPLOADI L1, 63488, 4
SFPIADD L1, L0, 0, 6
SFPSTORE L1, 8, 4, 7
```

*Source:* GCC file `gimple-rvtt-immvar.cc`; the example. *Confidence:* measured.

## PAS-immload_combine_3 Configuration

`sfpwriteconfig_v` of a constant below 65536 uses `SFPCONFIG` with an immediate, except for registers 11 to 14, where the hardware would write a fixed number. Only -1.0 to register 11 is allowed there, with immediate 0.

```cpp PAS-immload_combine_3
vFloat a = -1.0f, b = 0.5f;
vInt c = 9;
__builtin_rvtt_sfpwriteconfig_v(a.get(), 0, 11);
__builtin_rvtt_sfpwriteconfig_v(b.get(), 0, 12);
__builtin_rvtt_sfpwriteconfig_v(c.get(), 0, 15);
```
```asm
SFPLOADI L0, 16128, 0
SFPCONFIG 11, 0, 1 # CFG:11
SFPCONFIG 12, 0, 0 # R:L0 CFG:12
SFPCONFIG 15, 9, 1 # CFG:15
```

*Source:* GCC file `gimple-rvtt-immvar.cc`; the example. *Confidence:* measured.
