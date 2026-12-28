# rvtt_cc: fewer pushes and pops of the mask

| | |
|---|---|
| Place | Tree pass 14 |
| Does nothing when | `-mno-tt-tensix-optimize-cc`, or the two cases of PAS-live |
| With the pass off | Same results, and one level less of nesting before the stack overflows (MSK-061) |
| GCC file | `gimple-rvtt-cc.cc` |

The rules are in [`masks.md`](../masks.md): MSK-050 (the outermost push) and MSK-051 (an inner condition at the end of the outer one).

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-cc Outermost and trailing levels

It runs for the same functions as PAS-live, if its switch is on.

```cpp PAS-cc
vInt a = dst_reg[0], b = dst_reg[1], r = 0;
v_if (a < 0) { r = 1; v_if (b < 0) { r = 2; } v_endif; } v_endif;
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

The same with the pass off:

```cpp PAS-cc/off -mno-tt-tensix-optimize-cc
vInt a = dst_reg[0], b = dst_reg[1], r = 0;
v_if (a < 0) { r = 1; v_if (b < 0) { r = 2; } v_endif; } v_endif;
dst_reg[2] = r;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPLOAD L1, 2, 4, 7
SFPPUSHC 0
SFPSETCC L0, 0, 0
SFPMOV L0, L9, 2
SFPLOADI L0, 1, 2 # LV:L0
SFPPUSHC 0
SFPSETCC L1, 0, 0
SFPLOADI L0, 2, 2 # LV:L0
SFPPOPC 0
SFPPOPC 0
SFPSTORE L0, 4, 4, 7
```

*Source:* GCC file `gimple-rvtt-cc.cc`; the example. *Confidence:* measured.
