# rvtt_fix_ebreak: 8 `nop` after `ebreak`

| | |
|---|---|
| Place | RTL pass 2. After the first common subexpression pass |
| Does nothing when | `-mno-tt-fix-whbhebreak`, or no such `asm` |
| With the pass off | No `nop`. tt-metal turns it off for the code of its assertions |
| GCC file | `rtl-rvtt-fix-ebreak.cc` |

Works around a chip bug. It is about scalar code and runs for `-mcpu=tt-bh` too.

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-fix_ebreak Exact text

Every `asm` statement whose whole text is `ebreak` is followed by 8 `nop`. Text with a space, a second line or another case is not recognised. `__builtin_trap()` is not an `asm` and gets none.

```cpp PAS-fix_ebreak
void f() { asm volatile ("ebreak"); }
```
```asm
ebreak
nop
nop
nop
nop
nop
nop
nop
nop
```
```cpp PAS-fix_ebreak/off -mno-tt-fix-whbhebreak
void f() { asm volatile ("ebreak"); asm volatile (" ebreak"); }
```
```asm
ebreak
ebreak
```
```cpp PAS-fix_ebreak/space
void f() { asm volatile ("ebreak "); }
```
```asm
ebreak
```

*Source:* GCC file `rtl-rvtt-fix-ebreak.cc`; the example. *Confidence:* measured.
