# rvtt_check_early: refuse wrong arguments, first part

| Topic | Fact |
|---|---|
| Place | Tree pass 1 of the Tensix passes. After inlining, before GCC's general optimisers |
| Does nothing when | the program is legal |
| With the pass off | Legal programs do not change. Illegal ones get worse messages later or crash GCC |
| GCC file | `gimple-rvtt-check.cc` |

Reports errors. After an error it puts a legal value in place, so that later passes do not crash and more errors can be found in one run.

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-check_early Mode operands

Every mode operand must be a constant after inlining, from 0 to 15, and one the builtin allows.

| Topic | Fact |
|---|---|
| Allowed set | `modes` in `builtins.yaml`. The message prints it as a bit mask |
| When it looks | after inlining, so a mode that is a function parameter is fine if the function is inlined with a constant |

```cpp PAS-check_early out=err
vFloat a = dst_reg[0];
vFloat b = __builtin_rvtt_sfpmad(a.get(), a.get(), a.get(), 7);
dst_reg[1] = b;
```
```text
3: error: argument 4 '7' is invalid mod1 value (mask is 0xf)
```
```cpp PAS-check_early/run-time out=err
void f(unsigned m) {
  vFloat a = dst_reg[0];
  vFloat b = __builtin_rvtt_sfpmov(a.get(), m);
  dst_reg[1] = b;
}
```
```text
3: error: argument 2 is not a constant
```

*Source:* GCC file `gimple-rvtt-check.cc`; the example. *Confidence:* measured.

## PAS-check_early_2 Values that were never set

A vector argument that has no value at all is an error, and so is a copy of such a value. `vFloat x;` in SFPI does have a value, "no value", and is not caught (MSK-042).

```cpp PAS-check_early_2 out=err
__xtt_vector v;
vFloat a = __builtin_rvtt_sfpmov(v, 1);
dst_reg[0] = a;
```
```text
3: error: argument 1 of '__builtin_rvtt_sfpmov' is not initialized
```

*Source:* GCC file `gimple-rvtt-check.cc`; the example. *Confidence:* measured.

## PAS-check_early_3 Vectors do not cross calls

A function that is not inlined may not take or return a vector. Both the definition and each call are reported. `sfpi_inline` forces inlining. SFPI's own types, such as `vFloat`, are classes and go through memory, so they fail with the messages of PAS-check_late_3 instead.

```cpp PAS-check_early_3 out=err
__attribute__((noinline)) __xtt_vector g(__xtt_vector a) { return a; }
void f() { vFloat a = dst_reg[0]; vFloat b = g(a.get()); dst_reg[1] = b; }
```
```text
1: error: cannot return sfpu type
1: error: cannot pass sfpu type
2: error: cannot return sfpu type (missing 'sfpi_inline'?)
2: error: cannot pass sfpu type (missing 'sfpi_inline'?)
```
```cpp PAS-check_early_3/class out=err
__attribute__((noinline)) vFloat g(vFloat a) { return a; }
void f() { vFloat a = dst_reg[0]; dst_reg[1] = g(a); }
```
```text
1: error: cannot transfer sfpu register to/from memory
1: note: instruction is '   4: L0:XTT32SI=[a1:SI]       REG_DEAD a1:SI       REG_EQUIV [a0:SI]'
1: error: cannot transfer sfpu register to/from memory
1: note: instruction is '   8: [a0:SI]=L0:XTT32SI'
sfpi_classes.h: error: cannot write SFPU object to memory
cc1plus: error: cannot read SFPU object from memory
```

*Source:* GCC file `gimple-rvtt-check.cc`; the example. *Confidence:* measured.
