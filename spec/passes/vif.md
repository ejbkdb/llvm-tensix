# rvtt_vif: turn conditions into mask instructions

| | |
|---|---|
| Place | Tree pass 11 |
| Does nothing when | no `sfpxcmp` |
| With the pass off | Programs with conditions do not build. There is no way to turn it off |
| GCC file | `gimple-rvtt-pred.cc` |

SFPI writes `v_if (a < b)` as `sfpxcmp`, `sfpxlogic`, `sfpxpred` and `sfpxcond`, which build a tree. This pass replaces the tree by instructions that change the mask. The rules are in [`masks.md`](../masks.md): MSK-020 to -033 for compares and logic, MSK-063 for the crash.

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-vif Tree to instructions

It also sets the flag that lets PAS-live and PAS-cc run: "all conditions of this function were lowered without an error", which is also true if there are none.

```cpp PAS-vif out=tree:rvtt_synth_renumber-rvtt_vif
vInt a = dst_reg[0], b = dst_reg[1], r = 0;
v_if (a < b && b != 3) { r = 1; } v_endif;
dst_reg[2] = r;
```
```text
- _14 = sfpxcmp (_19, _18, 16);
- _9 = sfpxcmp (_18, _11, 19);
- _6 = sfpxlogic (0, _14, _9);
- _5 = sfpxcond (0, _16, _6);
+ sfpiadd_v (_18, _19, 2);
+ _2 = sfpiadd_v (_11, _18, 6);
+ sfpsetcc (_2, 2);
+ _5 = sfpxcond (0, _16, 0);
```

*Source:* GCC file `gimple-rvtt-pred.cc`; the example. *Confidence:* measured.

## PAS-vif_2 Only orders that exist

`<` and the like on vectors of mixed types do not compile in SFPI. The pass itself reports a comparison that has no instructions.


*Source:* GCC file `gimple-rvtt-pred.cc`; no example. *Confidence:* inferred. Example: none, SFPI 7.94.0 offers no such comparison on Blackhole.
