# rvtt_noval_elide: assign to a variable without a value

| | |
|---|---|
| Place | Tree pass 7 |
| Does nothing when | no variable was declared without a value |
| With the pass off | Same results. More `LV` marks, copies and registers |
| GCC file | `gimple-rvtt-noval.cc` |

See MSK-042 for what this means for undefined lanes.

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-noval_elide Nothing to keep

`x = sfpassign_lv(old, v)` becomes `x = v` if `old` comes directly from `sfpnovalue()`. If `old` comes from a join of two paths that both have no value, it does not.

```cpp PAS-noval_elide out=tree:rvtt_immload_shorten-rvtt_noval_elide
vInt a = dst_reg[0], r;
v_if (a < 0) { r = 1; } v_endif;
dst_reg[1] = r;
```
```text
- _3 = sfpassign_lv (_12, _4);
- sfpstore (0B, _3, 2, 0, 0, 4, 7);
+ sfpstore (0B, _4, 2, 0, 0, 4, 7);
```

*Source:* GCC file `gimple-rvtt-noval.cc`; the example. *Confidence:* measured.
