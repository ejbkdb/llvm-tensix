# rvtt_rmext: fewer sign and zero extensions

| | |
|---|---|
| Place | RTL pass 3. After the first late-combine pass |
| Does nothing when | `-mno-tt-optimize-extend`, or `-O0` |
| With the pass off | Same results. At `-O1` a few instructions more |
| GCC file | `rtl-rvtt-rmext.cc` |

About scalar code only. It does little: at `-O2` other passes of GCC 15 have done the first two jobs before it.

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-rmext Extension of 16 bits, then left shift by n

Becomes a left shift by 16 and a right shift by 16 - n. With the bit instructions of Blackhole this is no shorter. n is not checked to be below 16.

```cpp PAS-rmext
int f(int x) { return (short)x << 3; }
```
```asm
slli a0,a0,16
srai a0,a0,13
```

The same with the pass off:

```cpp PAS-rmext/off -mno-tt-optimize-extend
int f(int x) { return (short)x << 3; }
```
```asm
sext.h a0,a0
slli a0,a0,3
```

*Source:* GCC file `rtl-rvtt-rmext.cc`; the example. *Confidence:* measured. That n is not checked is inferred.

## PAS-rmext_2 Extension, then stores

An extension whose results only go to stores of the same narrow width in the block: the stores take the value before the extension.

```cpp PAS-rmext_2 -O1
void f(volatile unsigned short *p, volatile unsigned short *q) { p[0] = q[0]; }
```
```asm
lhu a5,0(a1)
sh a5,0(a0)
```
```cpp PAS-rmext_2/off -O1 -mno-tt-optimize-extend
void f(volatile unsigned short *p, volatile unsigned short *q) { p[0] = q[0]; }
```
```asm
lhu a5,0(a1)
zext.h a5,a5
sh a5,0(a0)
```

*Source:* GCC file `rtl-rvtt-rmext.cc`; the example. *Confidence:* measured.

## PAS-rmext_3 Load, then extension

A load of 8 or 16 bits whose only user is an extension: one load that extends. Example: none. In 20 small functions with volatile loads, at four optimisation levels, it never applied.


*Source:* GCC file `rtl-rvtt-rmext.cc`; no example. *Confidence:* inferred.
