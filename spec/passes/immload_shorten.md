# rvtt_immload_shorten: load constants with fewer instructions

| Topic | Fact |
|---|---|
| Place | Tree pass 6 |
| Does nothing when | no constant loads |
| With the pass off | Constants take two instructions, constant registers are not used, and rules MRG-006 and -007 find nothing, so bits can change with them |
| GCC file | `gimple-rvtt-immvar.cc` |

Two jobs. It repeats PAS-iptr_anull, now with an error. And it replaces loads of constants.

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-immload_shorten No pointer

A builtin with a run-time immediate and instruction pointer 0 is an error. SFPI passes the pointer always.

```cpp PAS-immload_shorten out=err
void f(int x) {
  vInt a = dst_reg[0];
  vInt b = (__builtin_rvtt_sfpshft_i)(0, a.get(), x, 0, 0, 0);
  dst_reg[1] = b;
}
```
```text
3: error: '__builtin_rvtt_sfpshft_i' immediate operand is not known at compile time
```

*Source:* GCC file `gimple-rvtt-immvar.cc`; the example. *Confidence:* measured.

## PAS-immload_shorten_2 One load of a well-known value

| A single `SFPLOADI` of | Becomes | Recognised in |
|---|---|---|
| 0 | `L9` | every mode |
| 1.0 | `L10` | mode 0 (high half) and mode 1 (short float) |
| -1.0 | `L11` | the same |

Not if the value is written to configuration register 11, which is where -1.0 comes from.

```cpp PAS-immload_shorten_2
dst_reg[0] = 0.0f;
dst_reg[1] = 1.0f;
dst_reg[2] = -1.0f;
dst_reg[3] = vInt(0);
dst_reg[4] = vInt(1);
```
```asm
SFPSTORE L9, 0, 0, 7
SFPSTORE L10, 2, 0, 7
SFPSTORE L11, 4, 0, 7
SFPSTORE L9, 6, 4, 7
SFPLOADI L0, 1, 2
SFPSTORE L0, 8, 4, 7
```

*Source:* GCC file `gimple-rvtt-immvar.cc`; the example. *Confidence:* measured.

## PAS-immload_shorten_3 A pair of loads

A constant loaded in two halves is replaced by the first that fits, where v is the whole 32-bit value:

| v | Result |
|---|---|
| 0 | `L9` |
| 1.0, -1.0 | `L10`, `L11` |
| low half 0 | `SFPLOADI high, 0` |
| high half 0 | `SFPLOADI low, 2` |
| sign-extended 16 bits | `SFPLOADI low, 4` |
| low 13 bits 0, and exponent field from 113 to 142 | `SFPLOADI short, 1`, the same float in 16 bits |
| 1.0, -1.0 or 0x3f56594b (`L8`) plus a whole number from -2048 to 2047, as integers | `SFPIADD` of the constant register, mode 5 |
| one of those three shifted right or left, no set bits lost at the end that matters | `SFPSHFT` of the constant register |
| anything else | the pair stays |

The first half stays if it has other users, and is then treated by the rule above.

```cpp PAS-immload_shorten_3
dst_reg[1] = 1.0009765625f;
dst_reg[2] = 1.00001f;
dst_reg[3] = vInt(0x3f565900);
dst_reg[4] = vInt(0x001fc000);
dst_reg[5] = vInt(0x7eacb296);
dst_reg[6] = 3.14159265f;
dst_reg[7] = 65504.0f;
dst_reg[8] = 65535.0f;
```
```asm
SFPLOADI L0, 15361, 1
SFPSTORE L0, 2, 0, 7
SFPIADD L0, L10, 84, 5
SFPSTORE L0, 4, 0, 7
SFPIADD L0, L8, -75, 5
SFPSTORE L0, 6, 4, 7
SFPSHFT L0, L10, -9, 5
SFPSTORE L0, 8, 4, 7
SFPSHFT L0, L8, 1, 5
SFPSTORE L0, 10, 4, 7
SFPLOADI L0, 4059, 2
SFPLOADI L0, 16457, 8 # LV:L0
SFPSTORE L0, 12, 0, 7
SFPLOADI L0, 31743, 1
SFPSTORE L0, 14, 0, 7
SFPLOADI L0, 65280, 2
SFPLOADI L0, 18303, 8 # LV:L0
SFPSTORE L0, 16, 0, 7
```
```cpp PAS-immload_shorten_3/off -fdisable-tree-rvtt_immload_shorten
dst_reg[1] = 1.0009765625f;
dst_reg[2] = 1.00001f;
dst_reg[3] = 1.5f;
```
```asm
SFPLOADI L0, 8192, 2
SFPLOADI L0, 16256, 8 # LV:L0
SFPSTORE L0, 2, 0, 7
SFPLOADI L0, 84, 2
SFPLOADI L0, 16256, 8 # LV:L0
SFPSTORE L0, 4, 0, 7
SFPLOADI L0, 16320, 0
SFPSTORE L0, 6, 0, 7
```

*Source:* GCC file `gimple-rvtt-immvar.cc`; the example. *Confidence:* measured.
