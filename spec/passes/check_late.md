# rvtt_check_late: refuse wrong arguments, second part

| | |
|---|---|
| Place | Tree pass 5. The first pass after the general optimisers |
| Does nothing when | the program is legal |
| With the pass off | Legal programs do not change |
| GCC file | `gimple-rvtt-check.cc` |

The checks that need constant propagation to be finished: range of immediates, and vectors in memory.

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-check_late Range of immediates

An immediate that is "checked" in `builtins.yaml` and out of range is an error. The others are cut to their width without a message. If the immediate may be a run-time value (`var` in `builtins.yaml`), only constants are checked.

```cpp PAS-check_late out=err
vFloat a = dst_reg[0];
(__builtin_rvtt_sfpstore)(0, a.get(), 9000, 0, 0, 0, 7);
```
```text
3: error: argument 3 '9000' is out of range [-4096, 8191]
```
```cpp PAS-check_late/cut
vFloat a = dst_reg[0];
vFloat b = (__builtin_rvtt_sfpsetexp_i)(0, a.get(), 0x17f, 0, 0, 0);
dst_reg[1] = b;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPSETEXP L0, L0, 127, 1
SFPSTORE L0, 2, 0, 7
```

*Source:* GCC file `gimple-rvtt-check.cc`; the example. *Confidence:* measured.

## PAS-check_late_2 Operands that must be constant

An operand that has no run-time form must be constant by now. Loop unrolling and inlining have run, so a loop counter can qualify.

```cpp PAS-check_late_2 out=err
void f(unsigned m) {
  vFloat a = dst_reg[0];
  (__builtin_rvtt_sfpstore)(0, a.get(), 0, 0, 0, 0, m);
}
```
```text
3: error: argument 7 is not a constant
```
```cpp PAS-check_late_2/unrolled -O3
vFloat a = dst_reg[0];
for (unsigned m = 6; m < 8; m++) (__builtin_rvtt_sfpstore)(0, a.get(), 0, 0, 0, 0, m);
```
```asm
SFPLOAD L0, 0, 0, 7
SFPSTORE L0, 0, 0, 6
SFPSTORE L0, 0, 0, 7
```

*Source:* GCC file `gimple-rvtt-check.cc`; the example. *Confidence:* measured.

## PAS-check_late_3 No vectors in memory

Storing a vector object to memory or reading it from there is an error. This includes arrays and structures that the optimisers could not split into registers.

```cpp PAS-check_late_3 out=err
vFloat *p;
void f() { vFloat a = dst_reg[0]; *p = a; }
```
```text
sfpi_classes.h: error: cannot read SFPU object from memory
sfpi_classes.h: error: cannot write SFPU object to memory
```
```cpp PAS-check_late_3/read out=err
vFloat *p;
void f() { vFloat a = *p; dst_reg[0] = a; }
```
```text
2: error: cannot read SFPU object from memory
```

*Source:* GCC file `gimple-rvtt-check.cc`; the example. *Confidence:* measured.
