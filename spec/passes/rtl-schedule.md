# rvtt_schedule (RTL): `SFPNOP` where the chip does not wait

| Topic | Fact |
|---|---|
| Place | RTL pass 5. Registers are allocated |
| Does nothing when | no such pair |
| With the pass off | Wrong results on the chip in the cases below. The simulator does not show it: it has no late results |
| Right? | No. It leaves out waits that the chip needs: PAS-rtl_schedule_3 and _4. LLVM follows [`../hazards.md`](../hazards.md), not this page (ADR-012) |
| GCC file | `rtl-rvtt-schedule.cc` |

Blackhole waits by itself when an instruction needs a result that is not ready, with exceptions. This pass covers some of the exceptions. The tree pass of the same name is something else ([`schedule.md`](schedule.md)). `-fdisable-rtl-rvtt_schedule` means this one.

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-rtl_schedule Results that take two cycles

`SFPMUL`, `SFPADD`, `SFPMAD`, `SFPMULI`, `SFPADDI`, `SFPMUL24` and the three `SFPLUT` forms. If the next Tensix instruction reads the result and is on GCC's list, `SFPNOP` goes in between. The list:

- `SFPAND` and `SFPOR`;
- `SFPIADD` with two registers;
- `SFPSHFT` by a register;
- `SFPCONFIG`, both forms;
- `SFPSWAP`;
- `SFPSHFT2`, all forms.

The list is not the chip's. Some instructions on it get a wait although the chip would wait by itself, for example `SFPSWAP` mode 0. That costs a cycle
and is right. Others are missing (PAS-rtl_schedule_3).

"Next" is followed along every path out of the block, loops included, and one path is enough. Instructions that produce no code, calls and `ttinsn` are skipped, so a `ttinsn` in between does not count as the wait.

```cpp PAS-rtl_schedule
vFloat a = dst_reg[0], b = a * a, c = a + b;
dst_reg[1] = as<vInt>(b) & as<vInt>(a);
vInt i = as<vInt>(a + c) & 7;
vInt j = as<vInt>(a * c) + i;
vInt k = as<vInt>(b * c) ^ j;
dst_reg[2] = i;
dst_reg[3] = j;
dst_reg[4] = k;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPMUL L1, L0, L0, 0
SFPADD L3, L0, L1, 0
SFPAND L2, L1, L0, 1
SFPSTORE L2, 2, 4, 7
SFPADD L2, L0, L3, 0
SFPLOADI L4, 7, 2
SFPAND L2, L2, L4, 1
SFPMUL L0, L0, L3, 0
SFPNOP
SFPIADD L0, L2, 0, 4
SFPMUL L1, L1, L3, 0
SFPXOR L1, L0
SFPSTORE L2, 4, 4, 7
SFPSTORE L0, 6, 4, 7
SFPSTORE L1, 8, 4, 7
```
```cpp PAS-rtl_schedule/path
extern bool c;
void f() {
  vFloat a = dst_reg[0], b = dst_reg[1];
  vInt r = as<vInt>(b);
  vFloat p = a * b;
  if (c) r = as<vInt>(p) & r;
  dst_reg[2] = r;
  dst_reg[3] = p;
}
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPMUL L0, L0, L1, 0
SFPNOP
lui a5,%hi(c)
lbu a5,%lo(c)(a5)
beq a5,zero,.L1
SFPAND L1, L0, L1, 1
.L1:
SFPSTORE L1, 4, 4, 7
SFPSTORE L0, 6, 0, 7
```
```cpp PAS-rtl_schedule/ttinsn
vFloat a = dst_reg[0], b = dst_reg[1];
vFloat p = a * b;
__builtin_rvtt_ttinsn(ckernel::instrn_buffer, 0x02000000, 0, 0, 0);
dst_reg[2] = as<vInt>(p) & as<vInt>(b);
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPMUL L0, L0, L1, 0
SFPNOP
.ttinsn 33554432
SFPAND L0, L0, L1, 1
SFPSTORE L0, 4, 4, 7
```

*Source:* GCC file `rtl-rvtt-schedule.cc`; the example. *Confidence:* measured.

## PAS-rtl_schedule_2 Shifts across lanes

After `SFPSHFT2` mode 2 (rotate and copy four), 3 and 4 there is always an `SFPNOP`, whatever comes next, unless the next one is `SFPNOP` already or no Tensix instruction follows.

```cpp PAS-rtl_schedule_2
vInt a = dst_reg[0];
a = subvec_shflror1(a);
dst_reg[1] = a;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPSHFT2 L0, L0, 0, 3
SFPNOP
SFPSTORE L0, 2, 4, 7
```

*Source:* GCC file `rtl-rvtt-schedule.cc`; the example. *Confidence:* measured.

## PAS-rtl_schedule_3 Instructions that GCC forgets

**A fault of GCC (FND-038).** These read a late result, the chip does not hold them back, and they are not on GCC's list. GCC puts them directly behind the
multiplication or addition, and they work on the old value of the register.

| Row | Instruction | How a program gets it | 7.94.0 | 7.76.0 | 7.67.0 |
|---|---|---|---|---|---|
| HAZ-007 | `SFPSETEXP` that overwrites the late result | `copyexp(x, late)`, `setexp(x, late)` | fault | fault | fault |
| HAZ-008 | `SFPSETMAN`, the same | `copyman(x, late)`, `setman(x, late)` | fault | fault | fault |
| HAZ-009 | `SFPSETSGN`, the same | `copysgn(x, late)` | fault | fault | fault |
| HAZ-003 | `SFPARECIP` mode 1, late result in L0 | `approx_recip(x, RecipMode::IfNegative)` after `l_reg[LRegs::LReg0] = late` | fault | fault | fault |
| HAZ-006 | `SFPCONFIG` of registers 0 to 3 with a number: the number is not used, L0 is | `sfpwriteconfig_i` | fault | fault | no such builtin |
| HAZ-014 | `SFPLOADI` modes 8 and 10, which keep half of the late result | `sfploadi_lv` | fault | fault | refuses the modes |
| HAZ-015 | `SFPLOAD` modes 14 and 15, the same | `sfpload_lv` | fault | fault | fault |

The first three need nothing unusual.

| Late result is the operand that | HAZ-007 to 009 |
|---|---|
| *gives* the exponent, mantissa or sign | fault, because GCC keeps that one in the register that is overwritten |
| *receives* them, or if they come from a number | the chip waits by itself |

The fault is the same after every late writer that GCC can make. In 10,572 random programs (T1's generator, `-O2`, `-O3` and `-Os`) S1's checker found these
three rows and no other.

```cpp PAS-rtl_schedule_3
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
dst_reg[3] = copysgn(c, a * b);
dst_reg[4] = copyexp(c, a + b);
dst_reg[5] = copyman(c, a * b + c);
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L2, 2, 0, 7
SFPLOAD L1, 4, 0, 7
SFPMUL L3, L0, L2, 0
SFPSETSGN L3, L1, 0, 0
SFPSTORE L3, 6, 0, 7
SFPADD L3, L0, L2, 0
SFPSETEXP L3, L1, 0, 2
SFPSTORE L3, 8, 0, 7
SFPMAD L0, L0, L2, L1, 0
SFPSETMAN L0, L1, 0, 0
SFPSTORE L0, 10, 0, 7
```
```cpp PAS-rtl_schedule_3/7.67.0 sfpi=7.67
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
dst_reg[3] = copysgn(c, a * b);
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L2, 2, 0, 7
SFPLOAD L1, 4, 0, 7
SFPMUL L0, L0, L2, 0
SFPSETSGN L0, L1, 0, 0
SFPSTORE L0, 6, 0, 7
```
```cpp PAS-rtl_schedule_3/chip_waits
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
dst_reg[3] = copysgn(a * b, c);
```
```asm
SFPLOAD L1, 0, 0, 7
SFPLOAD L2, 2, 0, 7
SFPLOAD L0, 4, 0, 7
SFPMUL L1, L1, L2, 0
SFPSETSGN L0, L1, 0, 0
SFPSTORE L0, 6, 0, 7
```
```cpp PAS-rtl_schedule_3/L0
vFloat a = dst_reg[0], b = dst_reg[1], c = dst_reg[2];
l_reg[LRegs::LReg0] = a * b;
dst_reg[3] = approx_recip(c, RecipMode::IfNegative);
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L2, 2, 0, 7
SFPLOAD L1, 4, 0, 7
SFPMUL L0, L0, L2, 0
SFPARECIP L1, L1, 1
SFPSTORE L1, 6, 0, 7
```

All rows of `hazards.md` about late results, against GCC:

| Row | Second instruction | GCC |
|---|---|---|
| HAZ-001, 002 | `SFPAND`, `SFPOR` | waits |
| HAZ-003 | `SFPARECIP` mode 1 | **forgets** |
| HAZ-004 | `SFPIADD` of two registers | waits |
| HAZ-005 | `SFPSHFT` by a register | waits |
| HAZ-006 | `SFPCONFIG` from a vector | waits |
| HAZ-006 | `SFPCONFIG` from a number, registers 0 to 3 | **forgets** |
| HAZ-007, 008, 009 | `SFPSETEXP`, `SFPSETMAN`, `SFPSETSGN` | **forgets** |
| HAZ-010 | `SFPSWAP` modes 1 to 8, either operand | waits |
| HAZ-011 | `SFPSHFT2` modes 2, 3, 4 | waits |
| HAZ-012, 013 | `SFPSHFT2` modes 5 to 15 | no builtin. Only as `ttinsn` (PAS-rtl_schedule_4) |
| HAZ-014 | `SFPLOADI` modes 8, 10 | **forgets** |
| HAZ-015 | `SFPLOAD` modes 14, 15 | **forgets** |
| HAZ-016, 017 | `SFPLUTFP32` with the register number in L7 | cannot happen: GCC loads L7 itself, with `SFPLOADI`, and with the number of the register in the instruction |

A late result used as a condition is right:

| Condition | Why |
|---|---|
| An integer or unsigned comparison with the late result on the right, `c < late` | It is an `SFPIADD` that overwrites it (HAZ-004), and GCC inserts the wait |
| The late result on the left, comparisons of floats, "is it zero", "is it negative", the exponent and a masked value | The chip waits by itself |

*Source:* GCC file `rtl-rvtt-schedule.cc`; `checks/S2/waits.py`, which judges GCC's output with S1's checker for all three versions; for HAZ-007 to 009 also the card,
records `gcc_late-20261227T223507Z-card-8e053e1` and `gcc_late-20261227T223510Z-card-8e053e1`. *Confidence:* measured, that the wait is missing. That the
chip needs it is measured for HAZ-007 to 009 and documented for the others.

## PAS-rtl_schedule_4 Places that GCC does not see

**A fault of GCC** for the first three. The wait is also missing for instructions on GCC's list, if the pair is not two of GCC's own instructions in one function:

| Pair | GCC |
|---|---|
| `ttinsn` or `asm` reads GCC's late result | no wait |
| `ttinsn` or `asm` makes the late result, GCC's instruction reads it | no wait |
| both are `ttinsn` or `asm` | no wait |
| a replay written by hand ends with the late result, or starts with the reader | no wait. GCC sees the recorded instructions where they are written, not where they are played |
| a called function ends with the late result, or starts with the reader | no wait |
| across a branch, a join or the back edge of a loop | waits, if on the list |
| inside a replay that GCC made itself | waits, if on the list: the wait is recorded with the rest |

7.94.0, 7.76.0 and 7.67.0 are the same. Only 7.94.0 has the `ttinsn` builtin; `asm` with `.ttinsn` was used for the others.

A compiler can look into a `ttinsn` whose word is known, into a replay and into the functions it compiles. Which of these LLVM covers is for B6 to
say. S1's checker sees them all in the finished program.

```cpp PAS-rtl_schedule_4
vFloat a = dst_reg[0], b = dst_reg[1];
l_reg[LRegs::LReg0] = a * b;
asm volatile(".ttinsn %0" :: "i"(0x79000104));  // SFPIADD L0, L1, 0, 4
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPMUL L0, L0, L1, 0
.ttinsn 2030043396
```
```cpp PAS-rtl_schedule_4/call
[[gnu::noinline]] void product() {
  vFloat a = dst_reg[0], b = dst_reg[1];
  l_reg[LRegs::LReg0] = a * b;
}
void f() {
  l_reg[LRegs::LReg3] = vFloat(dst_reg[2]);
  product();
  dst_reg[5] = as<vInt>(vFloat(l_reg[LRegs::LReg0])) + as<vInt>(vFloat(l_reg[LRegs::LReg3]));
}
```
```asm
_Z7productv:
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPMUL L0, L0, L1, 0
_Z1fv:
addi sp,sp,-16
sw ra,12(sp)
SFPLOAD L3, 4, 0, 7
call _Z7productv
SFPIADD L0, L3, 0, 4
SFPSTORE L0, 10, 4, 7
lw ra,12(sp)
addi sp,sp,16
jr ra
```

*Source:* GCC file `rtl-rvtt-schedule.cc`; the examples; `checks/S2/waits.py`. *Confidence:* measured, that the wait is missing. That it is needed is documented.
