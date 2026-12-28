# rvtt_schedule (tree): use a stored value instead of loading it again

| Topic | Fact |
|---|---|
| Place | Tree pass 16 |
| Does nothing when | no load follows a store to the same place closely |
| With the pass off | Same results, except in programs that hit the bug in PAS-schedule_3 or the one in FND-041 |
| GCC file | `gimple-rvtt-schedule.cc` |

Not to be mistaken for the RTL pass of the same name ([`rtl-schedule.md`](rtl-schedule.md)). `-fdisable-tree-rvtt_schedule` means this one.

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-schedule Conditions

An `sfpload` is replaced by the value of an earlier `sfpstore` if all of these hold:

| Topic | Condition |
|---|---|
| Address | the same constant address (or the same run-time value), and both have address mode 7 |
| Format | both are mode 3 or 4 |
| Distance | going back from the load, at most two other Tensix instructions come before the store is met. Builtins that become no instruction do not count |
| In between | none of those is another load, a different store, `ttincrwc` or an instruction that changes the mask |
| Blocks | are crossed only where a block has a single predecessor |

GCC takes both formats for exact copies, but a store with mode 3 (`F32`) turns denormals into zero (FND-041). LLVM reuses a value only after a store with mode 4.

If the load keeps old lanes, the result is `SFPMOV` in the lanes that are on.

```cpp PAS-schedule
vInt a = dst_reg[0];
dst_reg[1] = a + 1;
vInt b = dst_reg[1];
dst_reg[2] = b + 2;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPIADD L0, L0, 1, 5
SFPSTORE L0, 2, 4, 7
SFPIADD L0, L0, 2, 5
SFPSTORE L0, 4, 4, 7
```

The same with the pass off:

```cpp PAS-schedule/off -fdisable-tree-rvtt_schedule
vInt a = dst_reg[0];
dst_reg[1] = a + 1;
vInt b = dst_reg[1];
dst_reg[2] = b + 2;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPIADD L0, L0, 1, 5
SFPSTORE L0, 2, 4, 7
SFPLOAD L0, 2, 4, 7
SFPIADD L0, L0, 2, 5
SFPSTORE L0, 4, 4, 7
```

*Source:* GCC file `gimple-rvtt-schedule.cc`; the example. *Confidence:* measured.

## PAS-schedule_2 When it does not fit

In order: a format that may change bits, three instructions in between, a counter that moves, a mask change.

```cpp PAS-schedule_2/format
vFloat a = dst_reg[0];
dst_reg[1] = a;
vFloat b = dst_reg[1];
dst_reg[2] = b + 2.0f;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPSTORE L0, 2, 0, 7
SFPLOAD L0, 2, 0, 7
SFPADDI L0, 16384, 0
SFPSTORE L0, 4, 0, 7
```
```cpp PAS-schedule_2/far
vInt a = dst_reg[0];
dst_reg[1] = a;
vInt c = a + 1;
vInt d = (c ^ a) + 3;
vInt b = dst_reg[1];
dst_reg[2] = b + d;
```
```asm
SFPLOAD L1, 0, 4, 7
SFPSTORE L1, 2, 4, 7
SFPIADD L0, L1, 1, 5
SFPXOR L0, L1
SFPIADD L0, L0, 3, 5
SFPLOAD L1, 2, 4, 7
SFPIADD L1, L0, 0, 4
SFPSTORE L1, 4, 4, 7
```
```cpp PAS-schedule_2/counter
vInt a = dst_reg[0];
dst_reg[1] = a;
dst_reg++;
vInt b = dst_reg[1];
dst_reg[2] = b;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPSTORE L0, 2, 4, 7
TTINCRWC 0, 2, 0, 0
SFPLOAD L0, 2, 4, 7
SFPSTORE L0, 4, 4, 7
```
```cpp PAS-schedule_2
vInt a = dst_reg[0], r = 0;
v_if (a < 0) { dst_reg[1] = a; } v_endif;
r = dst_reg[1];
dst_reg[2] = r;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPSETCC L0, 0, 0
SFPSTORE L0, 2, 4, 7
SFPENCC 3, 10
SFPLOAD L0, 2, 4, 7
SFPSTORE L0, 4, 4, 7
```

*Source:* GCC file `gimple-rvtt-schedule.cc`; the example. *Confidence:* measured.

## PAS-schedule_3 GCC bug: instructions written as numbers

`ttinsn` counts as an ordinary instruction and an `asm` statement is not seen at all, although either can move the counter of `Dst`, change the mask or write `Dst`. The load then gives the wrong value.

`checks/S2/sim/bugs/stale_load.cc` shows it on the simulator: with `INCRWC` in between, 32 lanes are wrong.

**LLVM should not copy this.** Between a store and a load, treat `ttinsn` and `asm` as a barrier.

```cpp PAS-schedule_3
vInt a = dst_reg[0];
dst_reg[1] = a;
__builtin_rvtt_ttinsn(ckernel::instrn_buffer, 0x38008000u, 0, 0, 0);
vInt b = dst_reg[1];
dst_reg[2] = b;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPSTORE L0, 2, 4, 7
.ttinsn 939556864
SFPSTORE L0, 4, 4, 7
```

*Source:* GCC file `gimple-rvtt-schedule.cc`; the example. *Confidence:* measured, also on the simulator.
