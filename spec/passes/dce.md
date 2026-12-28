# rvtt_dce: remove vector code nobody needs

| Topic | Fact |
|---|---|
| Place | Tree pass 9. GCC's own dead code pass follows directly |
| Does nothing when | `-mno-tt-tensix-optimize-dce`, or nothing is dead |
| With the pass off | Same results. Dead instructions stay and need registers, so a program can run out of them |
| GCC file | `gimple-rvtt-dce.cc` |

GCC's own dead code pass does not remove these builtins, because it does not know that they have no side effects.

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-dce What is needed

| Step | What |
|---|---|
| 1 | Start with every builtin that has side effects (`side_effects` in `builtins.yaml`): stores, configuration, `ttinsn`, `ttreplay`, `ttincrwc`, all that change the mask, and every `sfpload` |
| 2 | Add everything their operands come from, through joins too |
| 3 | Remove all other Tensix builtins. A value that only feeds itself round a loop is removed |

```cpp PAS-dce
extern int n;
void f() {
  vFloat a = dst_reg[0], s = 0.0f, t = a * a;
  for (int i = 0; i < n; i++) { s = s + t; dst_reg[1] = a; }
}
```
```asm
SFPLOAD L0, 0, 0, 7
lui a5,%hi(n)
lw a4,%lo(n)(a5)
ble a4,zero,.L1
li a5,0
.L2:
SFPSTORE L0, 2, 0, 7
addi a5,a5,1
bne a5,a4,.L2
.L1:
```

The same with the pass off:

```cpp PAS-dce/off -mno-tt-tensix-optimize-dce
extern int n;
void f() {
  vFloat a = dst_reg[0], s = 0.0f, t = a * a;
  for (int i = 0; i < n; i++) { s = s + t; dst_reg[1] = a; }
}
```
```asm
SFPLOAD L1, 0, 0, 7
SFPLOADI L0, 0, 0
SFPMUL L2, L1, L1, 0
lui a5,%hi(n)
lw a4,%lo(n)(a5)
ble a4,zero,.L1
li a5,0
.L2:
SFPADD L0, L0, L2, 0
SFPSTORE L1, 2, 0, 7
addi a5,a5,1
bne a5,a4,.L2
.L1:
```

*Source:* GCC file `gimple-rvtt-dce.cc`; the example. *Confidence:* measured.

## PAS-dce_2 Loads stay

`sfpload` is never removed, even if nobody reads the value and the address mode is 7, which leaves the counters alone.

```cpp PAS-dce_2
auto a = (__builtin_rvtt_sfpload)(0, 0, 0, 0, 0, 7);
auto b = (__builtin_rvtt_sfpload)(0, 0, 0, 0, 0, 3);
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L0, 0, 0, 3
```

*Source:* GCC file `gimple-rvtt-dce.cc`; the example. *Confidence:* measured.

## PAS-dce_3 Compares stay

A mask-setting instruction is never removed, so a condition with an empty or dead body leaves its compare and what computes its operands.

```cpp PAS-dce_3
vFloat a = dst_reg[0], r = 0.0f;
v_if (a * 2.0f < 1.5f) { r = 1.0f; } v_endif;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPMULI L0, 16384, 0
SFPLOADI L1, 16320, 0
SFPGT L1, L0, 0, 1
SFPENCC 3, 10
```

*Source:* GCC file `gimple-rvtt-dce.cc`; the example. *Confidence:* measured.

## PAS-dce_4 What dies later stays

| Step | What happens |
|---|---|
| `rvtt_dce` | runs before `rvtt_vif` and `rvtt_live`. At that time `b = v` still needs the old value of b (MSK-040) |
| `rvtt_live` | If it later drops that old value, the instruction that made it has no use any more, but nothing removes it |
| Result | The code is right and one instruction too long. For `SFPSHFT2` it does not even assemble: see the fault in BLT-sfpshft2_subvec_shfl1 |

LLVM should remove it.

```cpp PAS-dce_4
vFloat a = dst_reg[0], b = a * a;
b = a + a;
dst_reg[1] = b;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPMUL L1, L0, L0, 0
SFPADD L0, L0, L0, 0
SFPSTORE L0, 2, 0, 7
```

*Source:* GCC files `gimple-rvtt-dce.cc`, `rvtt-passes.def`; the example. *Confidence:* measured.
