# rvtt_unspec_prop (tree): bring constant registers next to their users

| | |
|---|---|
| Place | Tree pass 17 |
| Does nothing when | all users are in the block of the read |
| With the pass off | Same results. A constant register used in another block costs a copy and a register |
| GCC file | `gimple-rvtt-unspec.cc` |

It prepares the RTL pass of the same name ([`rtl-unspec_prop.md`](rtl-unspec_prop.md)), which works inside one basic block only.

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-unspec_prop Copy the read

A read of a constant register (number 8 and up) or a "no value" that is used in another block is repeated in front of that use. Uses in a join stay.

```cpp PAS-unspec_prop out=tree:rvtt_schedule-rvtt_unspec_prop
extern int n;
void f() {
  vFloat a = dst_reg[0], one = 1.0f;
  for (int i = 0; i < n; i++) dst_reg[1] = a + one;
}
```
```text
- _7 = sfpadd (_6, _5, 0);
+ __xtt_vector sfpreadlreg_1;
+ sfpreadlreg_1 = sfpreadlreg (10);
+ _7 = sfpadd (_6, sfpreadlreg_1, 0);
```

*Source:* GCC file `gimple-rvtt-unspec.cc`; the example. *Confidence:* measured.

## PAS-unspec_prop_2 Move the selection

`sfpselect2` and `sfpselect4` move to directly behind the instruction that made the group. Example: none. SFPI always writes them there.


*Source:* GCC file `gimple-rvtt-unspec.cc`; no example. *Confidence:* inferred.
