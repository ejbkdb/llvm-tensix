# rvtt_iptr_anull: forget the run-time parts of immediates that became constants

| | |
|---|---|
| Place | Tree pass 4. In the middle of the general optimisers: after loop unrolling and value propagation, before the second dead store pass |
| Does nothing when | no immediate became constant |
| With the pass off | The result is the same. PAS-immload_shorten does the same work again |
| GCC file | `gimple-rvtt-immvar.cc` |

It keeps nothing from the later passes. It only lets the general optimisers remove the scalar calculations earlier.

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-iptr_anull Constant now

A builtin with an instruction pointer and a constant immediate gets pointer 0, sum 0 and id 0. Its calculation is then dead.

```cpp PAS-iptr_anull -O3 out=tree:cunrolli-rvtt_iptr_anull
vInt a = dst_reg[0];
for (int i = 1; i < 3; i++) a = a << i;
dst_reg[1] = a;
```
```text
- _21 = sfpshft_i (ib, _7, i.0_16, sum_20, 1, 2);
- li_29 = synth_opcode (1, 0);
- _31 = sfpshft_i (ib, _22, i.0_26, sum_30, 1, 2);
+ _21 = sfpshft_i (0B, _7, 1, 0, 0, 2);
+ _31 = sfpshft_i (0B, _22, 2, 0, 0, 2);
```

*Source:* GCC file `gimple-rvtt-immvar.cc`; the example. *Confidence:* measured.
