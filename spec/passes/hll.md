# rvtt_hll: move slow scalar loads away from their users

| Topic | Fact |
|---|---|
| Place | RTL pass 7. Just before the end |
| Does nothing when | always, unless `-mtt-optimize-hll` is given |
| With the pass off | This is the default on Blackhole |
| GCC file | `rtl-rvtt-hll.cc` |

About scalar code only. The type attributes `rvtt_l1_ptr` and `rvtt_reg_ptr` tell the pass which kind a load is.

How long a load from L1 takes has four numbers, each for another purpose:

| Cycles, L1 | Cycles, device register | What it is |
|---|---|---|
| 6 | 4 | the distance that this pass of GCC aims at between a load and its first user |
| 12 | 4 | what GCC's own schedulers assume (PAS-cpu) |
| 8 | 3 to 7, by address | what LLVM takes (PAS-cpu_2) |
| at least 8, or 2 from the cache in front of it | at least 3 to 7, by address | what the instruction documents say (PAS-cpu_2) |

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-hll Order only

With `-mtt-optimize-hll`, loads through marked pointers move up in their block, as far as dependences allow, so that more instructions stand between a load and its first user.

| Topic | Fact |
|---|---|
| The set of instructions | stays the same, except that dead ones go |
| GCC's own schedulers | do the same with their latencies (PAS-cpu), so in 20 small functions the switch changed nothing while they were on. The examples turn them off |
| tt-metal | does not use the switch, so LLVM needs only to accept it |

```cpp PAS-hll -mtt-optimize-hll -fno-schedule-insns -fno-schedule-insns2
int f(int __attribute__((rvtt_l1_ptr)) *p, int a, int b) {
  a = a * 3 + b;
  b = b ^ a;
  int x = p[0];
  return x + a + b;
}
```
```asm
lw a0,0(a0)
sh1add a1,a1,a1
add a1,a1,a2
xor a2,a2,a1
add a0,a1,a0
add a0,a0,a2
```
```cpp PAS-hll/default -fno-schedule-insns -fno-schedule-insns2
int f(int __attribute__((rvtt_l1_ptr)) *p, int a, int b) {
  a = a * 3 + b;
  b = b ^ a;
  int x = p[0];
  return x + a + b;
}
```
```asm
sh1add a1,a1,a1
add a1,a1,a2
lw a0,0(a0)
add a0,a1,a0
xor a2,a2,a1
add a0,a0,a2
```

*Source:* GCC file `rtl-rvtt-hll.cc`; the example. *Confidence:* measured.
