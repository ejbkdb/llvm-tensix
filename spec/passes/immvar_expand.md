# rvtt_immvar_expand: make every immediate one that an instruction has

| Topic | Fact |
|---|---|
| Place | Tree pass 2 |
| Does nothing when | no `sfpxloadi`, and all immediates fit |
| With the pass off | SFPI code does not build: `sfpxloadi` has no instruction of its own |
| GCC file | `gimple-rvtt-immvar.cc` |

After this pass each builtin with an immediate is one instruction, or two for a 32-bit constant.

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-immvar_expand Loading a value

`sfpxloadi(ptr, value, 0, 0, bits)` is what SFPI uses for every constant and scalar. `bits` says what the value may be: positive or 0 is the position of its sign bit, negative is the number of bits without a sign. It becomes the *first* that fits:

| Case | Result |
|---|---|
| bits 0 to 15 | `SFPLOADI v, 4` (sign-extended 16 bits) |
| bits -16 to -1 | `SFPLOADI v, 2` (zero-extended) |
| 32 bits needed, constant, low half 0 | `SFPLOADI high, 0` (high half) |
| constant, high half 0 | `SFPLOADI low, 2` |
| constant equals its sign-extended low half | `SFPLOADI low, 4` |
| otherwise, also every run-time value | `SFPLOADI low, 2`, then `SFPLOADI high, 8` keeping the first result |

```cpp PAS-immvar_expand out=tree:rvtt_check_early-rvtt_immvar_expand
dst_reg[0] = vInt(0x12345678);
dst_reg[1] = 1.5f;
dst_reg[2] = vInt(77);
dst_reg[3] = vInt(-5);
dst_reg[4] = vInt(-40000);
```
```text
- _6 = sfpxloadi (ib, 305419896, 0, 0, 31);
- _5 = sfpxloadi (ib, 1069547520, 0, 0, -32);
- _4 = sfpxloadi (ib, 77, 0, 0, 31);
- _3 = sfpxloadi (ib, 4294967291, 0, 0, 31);
- _2 = sfpxloadi (ib, 4294927296, 0, 0, 31);
+ _7 = sfploadi (ib, 22136, 0, 0, 2);
+ _6 = sfploadi_lv (ib, _7, 4660, 0, 0, 8);
+ _5 = sfploadi (ib, 16320, 0, 0, 0);
+ _4 = sfploadi (ib, 77, 0, 0, 2);
+ _3 = sfploadi (ib, 65531, 0, 0, 4);
+ _8 = sfploadi (ib, 25536, 0, 0, 2);
+ _2 = sfploadi_lv (ib, _8, 65535, 0, 0, 8);
```
```cpp PAS-immvar_expand/run-time
void f(int x, int16_t y) { dst_reg[0] = vInt(x); dst_reg[1] = vInt(y); }
```
```asm
li a5, 1895956480 # 1:71020000
zext.h a4,a0
add a4,a4,a5
lui a5,%hi(__instrn_buffer)
addi a5,a5,%lo(__instrn_buffer)
sw a4, 0(a5) # 1:SFPLOADI L0, -, 2
srli a0,a0,16
li a4, 1896349696 # 2:71080000
add a0,a0,a4
sw a0, 0(a5) # 2:SFPLOADI L0, -, 8 # LV:L0
SFPSTORE L0, 0, 4, 7
zext.h a1,a1
li a4, 1896087552 # 3:71040000
add a1,a1,a4
sw a1, 0(a5) # 3:SFPLOADI L0, -, 4
SFPSTORE L0, 2, 4, 7
```

*Source:* GCC file `gimple-rvtt-immvar.cc`; the example. *Confidence:* measured.

## PAS-immvar_expand_2 Immediates that do not fit

| Builtin | A value that is not a constant in the range of the instruction |
|---|---|
| `sfpiadd_i`, `sfpsetman_i`, `sfpwriteconfig_i`. They accept any 32-bit value, constant or not | The value is loaded as in the first rule and the vector form of the builtin is used |
| the others with an immediate, out of range | PAS-check_late |
| the others with an immediate, a run-time value | builds the instruction at run time (PAS-synth_split) |

```cpp PAS-immvar_expand_2
void f(int x) {
  vInt a = dst_reg[0];
  dst_reg[1] = a + 2047;
  dst_reg[2] = a + 2048;
  dst_reg[3] = a + x;
}
```
```asm
SFPLOAD L0, 0, 4, 7
SFPIADD L1, L0, 2047, 5
SFPSTORE L1, 2, 4, 7
SFPLOADI L2, 2048, 2
SFPMOV L1, L0, 2
SFPIADD L1, L2, 0, 4
SFPSTORE L1, 4, 4, 7
zext.h a4,a0
li a5, 1897005056 # 1:71120000
add a4,a4,a5
lui a5,%hi(__instrn_buffer)
addi a5,a5,%lo(__instrn_buffer)
sw a4, 0(a5) # 1:SFPLOADI L1, -, 2
srli a0,a0,16
li a4, 1897398272 # 2:71180000
add a0,a0,a4
sw a0, 0(a5) # 2:SFPLOADI L1, -, 8 # LV:L1
SFPIADD L0, L1, 0, 4
SFPSTORE L0, 6, 4, 7
```

*Source:* GCC file `gimple-rvtt-immvar.cc`; the example. *Confidence:* measured.

## PAS-immvar_expand_3 A pair taken apart again

`sfpselect2(sfpconcat2(a, b), n)` is a or b. SFPI builds such pairs around `min_max` and `swap`.

```cpp PAS-immvar_expand_3 out=tree:rvtt_check_early-rvtt_immvar_expand
vFloat a = dst_reg[0], b = dst_reg[1];
auto p = __builtin_rvtt_sfpconcat2(a.get(), b.get());
vFloat c = __builtin_rvtt_sfpselect2(p, 1);
dst_reg[2] = c;
```
```text
- p_3 = sfpconcat2 (_5, _4);
- _1 = sfpselect2 (p_3, 1);
- sfpstore (ib, _1, 4, 0, 0, 0, 7);
+ sfpstore (ib, _4, 4, 0, 0, 0, 7);
```

*Source:* GCC file `gimple-rvtt-immvar.cc`; the example. *Confidence:* measured.
