# rvtt_unspec_prop (RTL): use constant registers as operands

| Topic | Fact |
|---|---|
| Place | RTL pass 1. Before the first subregister pass |
| Does nothing when | no constant registers or groups |
| With the pass off | Programs with groups of vectors do not build. In others the general optimisers do most of the work |
| GCC file | `rtl-rvtt-unspec.cc` |

After expansion each constant register and each part of a group is first copied to a register of its own.

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-rtl_unspec_prop Constant registers and "no value"

In each block, an operand that is a copy of a constant register becomes that register, if the instruction allows it. All places in one instruction that read the same copy change together, or none does.

Instructions that overwrite an operand cannot take a constant register there. They keep a copy (`SFPMOV x, L10, 2`).

```cpp PAS-rtl_unspec_prop
vFloat a = dst_reg[0], one = 1.0f;
vInt i = dst_reg[1];
dst_reg[2] = a + one;
dst_reg[3] = one;
dst_reg[4] = as<vInt>(one) + i;
dst_reg[5] = as<vInt>(one) ^ i;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 4, 7
SFPADD L0, L0, L10, 0
SFPSTORE L0, 4, 0, 7
SFPSTORE L10, 6, 0, 7
SFPMOV L0, L10, 2
SFPIADD L0, L1, 0, 4
SFPSTORE L0, 8, 4, 7
SFPMOV L0, L10, 2
SFPXOR L0, L1
SFPSTORE L0, 10, 4, 7
```

*Source:* GCC file `rtl-rvtt-unspec.cc`; the example. *Confidence:* measured.

## PAS-rtl_unspec_prop_2 Parts of a group

A selection from a group becomes the part itself. So `SFPSWAP` and the others need no moves for their results.

```cpp PAS-rtl_unspec_prop_2
vFloat a = dst_reg[0], b = dst_reg[1];
auto [lo, hi] = min_max(a, b);
dst_reg[2] = lo;
dst_reg[3] = hi;
```
```asm
SFPLOAD L1, 0, 0, 7
SFPLOAD L0, 2, 0, 7
SFPSWAP L1, L0, 1
SFPSTORE L1, 4, 0, 7
SFPSTORE L0, 6, 0, 7
```

*Source:* GCC file `rtl-rvtt-unspec.cc`; the example. *Confidence:* measured.
