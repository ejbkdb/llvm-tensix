# rvtt_live: decide which writes keep old lanes

| | |
|---|---|
| Place | Tree pass 13 |
| Does nothing when | PAS-vif reported an error, or the function is `always_inline` |
| With the pass off | Same results. Every assignment to an existing variable stays a masked move and keeps its old value alive, so programs run out of registers: two of our 43 do |
| GCC file | `gimple-rvtt-live.cc` |

The rules are in [`masks.md`](../masks.md): MSK-041 (when the old value is dropped) and MSK-045 (the instruction itself becomes masked).

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-live Depth of the write against depth of the variable



```cpp PAS-live
vInt a = dst_reg[0], r = 0, s = 1;
s = a + 2;
v_if (a < 0) { r = a + 1; r = r + 3; } v_endif;
dst_reg[1] = r;
dst_reg[2] = s;
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOADI L0, 1, 2
SFPIADD L2, L1, 2, 5
SFPSETCC L1, 0, 0
SFPMOV L0, L9, 2
SFPIADD L0, L1, 1, 5 # LV:L0
SFPIADD L0, L0, 3, 5 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 2, 4, 7
SFPSTORE L2, 4, 4, 7
```

The same with the pass off:

```cpp PAS-live/off -fdisable-tree-rvtt_live
vInt a = dst_reg[0], r = 0, s = 1;
s = a + 2;
v_if (a < 0) { r = a + 1; r = r + 3; } v_endif;
dst_reg[1] = r;
dst_reg[2] = s;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPLOADI L2, 1, 2
SFPIADD L1, L0, 2, 5
SFPMOV L2, L1, 0 # LV:L2
SFPSETCC L0, 0, 0
SFPIADD L0, L0, 1, 5
SFPMOV L1, L9, 2
SFPMOV L1, L0, 0 # LV:L1
SFPIADD L0, L1, 3, 5
SFPMOV L1, L0, 0 # LV:L1
SFPENCC 3, 10
SFPSTORE L1, 2, 4, 7
SFPSTORE L2, 4, 4, 7
```

*Source:* GCC file `gimple-rvtt-live.cc`; the example. *Confidence:* measured.

## PAS-live_2 What turns it on

The pass works on every function in which PAS-vif found no error, *also without any condition*, except one that is `always_inline`. The second example shows it: the plain assignment is not a masked move. There is no switch other than `-fdisable-tree-rvtt_live`.

`-fdump-passes` lists `rvtt_live` and `rvtt_cc` as off for every program. That is only because it prints the list before the first function is compiled, when PAS-vif has not run yet.

PAS-dce runs earlier, so the dead first value of s stays: `SFPLOADI L1, 1, 2` below.

```cpp PAS-live_2
vInt a = dst_reg[0], s = 1;
s = a + 2;
dst_reg[2] = s;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPLOADI L1, 1, 2
SFPIADD L0, L0, 2, 5
SFPSTORE L0, 4, 4, 7
```

An `always_inline` function that is also compiled by itself, because another file can call it, is skipped. Its assignments stay masked moves, and PAS-cc leaves both pushes in it. Where it is inlined, the caller is treated as usual.

```cpp PAS-live_2/always_inline
[[gnu::always_inline]] void f() {
  vInt a = dst_reg[0], b = dst_reg[1], s = 1;
  s = a + 2;
  v_if (a < 0) { v_if (b < 0) { s = 3; } v_endif; } v_endif;
  dst_reg[2] = s;
}
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L2, 2, 4, 7
SFPLOADI L0, 1, 2
SFPIADD L3, L1, 2, 5
SFPMOV L0, L3, 0 # LV:L0
SFPPUSHC 0
SFPSETCC L1, 0, 0
SFPPUSHC 0
SFPSETCC L2, 0, 0
SFPLOADI L1, 3, 2
SFPMOV L0, L1, 0 # LV:L0
SFPPOPC 0
SFPPOPC 0
SFPSTORE L0, 4, 4, 7
```

The same function without the attribute:

```cpp PAS-live_2/not_always_inline
void f() {
  vInt a = dst_reg[0], b = dst_reg[1], s = 1;
  s = a + 2;
  v_if (a < 0) { v_if (b < 0) { s = 3; } v_endif; } v_endif;
  dst_reg[2] = s;
}
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L2, 2, 4, 7
SFPLOADI L0, 1, 2
SFPIADD L0, L1, 2, 5
SFPSETCC L1, 0, 0
SFPSETCC L2, 0, 0
SFPLOADI L0, 3, 2 # LV:L0
SFPENCC 3, 10
SFPSTORE L0, 4, 4, 7
```

*Source:* GCC file `gimple-rvtt-live.cc`; the example. *Confidence:* measured.
